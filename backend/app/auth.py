"""Authentication helpers: password hashing, signed tokens, login throttling and the role policy.
Standard library only, so it can be unit tested without FastAPI."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from pathlib import Path

ROLES = ("admin", "recruiter", "candidate", "vendor")
TOKEN_TTL_SECONDS = 12 * 3600
PUBLIC, ANY = "public", "any"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------- passwords ----------
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${key.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, key_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(key, bytes.fromhex(key_hex))
    except Exception:
        return False


DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")  # checked when the email is unknown


def password_problem(password: str) -> str | None:
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if len(password) > 128:
        return "Password is too long (maximum 128 characters)."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must contain at least one letter and one number."
    return None


def email_problem(email: str) -> str | None:
    return None if EMAIL_RE.match(email) and len(email) <= 254 else "Enter a valid email address."


# ---------- signed tokens (HMAC-SHA256) ----------
def load_secret(path: Path) -> bytes:
    env = os.environ.get("TALENTFLOW_SECRET")
    if env:
        return env.encode()
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip().encode()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def make_token(secret: bytes, user_id: int, now: float | None = None, ttl: int = TOKEN_TTL_SECONDS) -> str:
    body = _b64(json.dumps({"uid": user_id, "exp": int((now or time.time()) + ttl)}).encode())
    sig = _b64(hmac.new(secret, body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def read_token(secret: bytes, token: str, now: float | None = None) -> dict | None:
    """Returns the payload, or None when the token is malformed, tampered with or expired."""
    try:
        body, sig = token.split(".")
        good = _b64(hmac.new(secret, body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, good):
            return None
        payload = json.loads(_unb64(body))
        if payload["exp"] < (now or time.time()):
            return None
        return payload
    except Exception:
        return None


# ---------- login throttling (in memory) ----------
class LoginLimiter:
    def __init__(self, max_attempts: int = 5, window: int = 300):
        self.max, self.window, self.fails = max_attempts, window, {}

    def _recent(self, key: str, now: float):
        return [t for t in self.fails.get(key, []) if now - t < self.window]

    def blocked(self, key: str, now: float) -> bool:
        return len(self._recent(key, now)) >= self.max

    def fail(self, key: str, now: float):
        self.fails[key] = self._recent(key, now) + [now]

    def reset(self, key: str):
        self.fails.pop(key, None)


# ---------- who may call what ----------
def rule_for(path: str):
    """PUBLIC, ANY (any signed-in user) or the set of roles allowed for this URL path."""
    p = path.rstrip("/") or "/"
    if p in ("/", "/docs", "/redoc", "/openapi.json", "/api/auth/login", "/api/auth/register"):
        return PUBLIC
    if p.startswith("/api/auth/"):
        return ANY
    if p == "/api/admin" or p.startswith("/api/admin/"):
        return frozenset({"admin"})
    if p == "/api/portal" or p.startswith("/api/portal/"):
        return frozenset({"candidate", "vendor"})
    if p.startswith("/api/"):
        return frozenset({"admin", "recruiter"})  # all existing recruiter screens
    return frozenset({"admin"})  # anything unexpected: locked down
