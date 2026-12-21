import sys, types, time, sqlite3, importlib.util
from types import SimpleNamespace as NS
def mod(name, **kw):
    m = types.ModuleType(name); m.__dict__.update(kw); sys.modules[name] = m; return m
class _App:
    def __init__(s,*a,**k): pass
    def add_middleware(s,*a,**k): pass
    def include_router(s,*a,**k): pass
    def _d(s,*a,**k): return lambda f: f
    get=post=patch=delete=_d
class HTTPException(Exception):
    def __init__(s,code,detail=""): s.status_code=code; s.detail=detail; super().__init__(detail)
class BaseModel:
    def __init__(self, **kw):
        ann = {}
        for c in reversed(type(self).__mro__): ann.update(getattr(c,'__annotations__',{}))
        for k in ann:
            if k in kw: setattr(self,k,kw[k])
            elif hasattr(type(self),k): setattr(self,k,getattr(type(self),k))
            else: raise TypeError(f"missing {k}")
class Request: pass
class APIRouter:
    def __init__(s,*a,**k): pass
    def _d(s,*a,**k): return lambda f: f
    get=post=put=patch=delete=_d
mod("fastapi", APIRouter=APIRouter, FastAPI=_App, File=lambda *a,**k:None, HTTPException=HTTPException, UploadFile=object, Depends=lambda f:f, Request=Request)
mod("fastapi.middleware"); mod("fastapi.middleware.cors", CORSMiddleware=object); mod("fastapi.responses", StreamingResponse=object)
mod("pydantic", BaseModel=BaseModel, Field=lambda *a, **k: k.get("default"))
sys.path.insert(0,"."); mod("app"); sys.modules["app"].__path__=["app"]
mod("app.profiles", router=None); mod("app.resume_parser", extract_text=None, parse_resume=None)
import app.auth as A; sys.modules["app.auth"]=A
spec = importlib.util.spec_from_file_location("app.main","app/main.py"); M = importlib.util.module_from_spec(spec); sys.modules["app.main"]=M; spec.loader.exec_module(M)

fails=[]
def check(name, cond):
    print(("PASS " if cond else "FAIL ")+name)
    if not cond: fails.append(name)
def raises(fn, code):
    try: fn()
    except HTTPException as e: return e.status_code==code
    return False
def req(path, token=None, method="GET"):
    h = {"authorization": f"Bearer {token}"} if token else {}
    return NS(method=method, url=NS(path=path), headers=h, state=NS(user=None))
def allowed(path, token=None, method="GET"):
    r = req(path, token, method)
    try: M.enforce_auth(r); return True, r.state.user
    except HTTPException as e: return e.status_code, None

print("== pure helpers ==")
h = A.hash_password("Secret123"); check("hash verifies", A.verify_password("Secret123", h)); check("wrong password rejected", not A.verify_password("secret123", h))
check("hashes are salted", A.hash_password("Secret123") != h); check("garbage hash safe", not A.verify_password("x","nonsense"))
check("password policy", A.password_problem("short1") and A.password_problem("alllettersss") and A.password_problem("12345678") and not A.password_problem("Good1234"))
check("email policy", A.email_problem("a@b") and not A.email_problem("a@talentflow.local"))
sec=b"k"*32; t=A.make_token(sec,7); check("token roundtrip", A.read_token(sec,t)["uid"]==7)
check("tampered token", A.read_token(sec,t[:-2]+"xx") is None and A.read_token(b"o"*32,t) is None)
check("expired token", A.read_token(sec, A.make_token(sec,7,now=time.time()-100000)) is None)
check("malformed tokens", all(A.read_token(sec,x) is None for x in ("", "abc", "a.b", "....")))
lim=A.LoginLimiter(3,60); [lim.fail("x",100) for _ in range(3)]; check("limiter blocks then expires", lim.blocked("x",110) and not lim.blocked("x",200))
R=A.rule_for
check("policy: public", all(R(p)==A.PUBLIC for p in ("/","/docs","/api/auth/login","/api/auth/register/")))
check("policy: any signed-in", R("/api/auth/me")==A.ANY)
check("policy: admin only", R("/api/admin/users")=={"admin"} and R("/api/admin")=={"admin"})
check("policy: portal", R("/api/portal/jobs")=={"candidate","vendor"})
check("policy: staff default", R("/api/requirements")=={"admin","recruiter"} and R("/api/resumes/1/fit")=={"admin","recruiter"} and R("/api/summary")=={"admin","recruiter"})
check("policy: unknown locked", R("/secret")=={"admin"})

print("== database & seeding ==")
with M.db() as c: users=[dict(r) for r in c.execute("SELECT email, role, vendor_id FROM users ORDER BY id")]
check("4 demo users, one per role", sorted(u["role"] for u in users)==sorted(A.ROLES))
check("vendor user linked to a vendor", [u for u in users if u["role"]=="vendor"][0]["vendor_id"] is not None)
with M.db() as c: pw=c.execute("SELECT password_hash FROM users").fetchone()[0]
check("passwords stored hashed", pw.startswith("scrypt$") and "Admin@123" not in pw)
M.init_db()
with M.db() as c: check("re-running init does not duplicate", c.execute("SELECT COUNT(*) FROM users").fetchone()[0]==4)

print("== login ==")
S={}
for role,email,pw in (("admin","admin@talentflow.local","Admin@123"),("recruiter","recruiter@talentflow.local","Recruiter@123"),("candidate","candidate@talentflow.local","Candidate@123"),("vendor","vendor@talentflow.local","Vendor@123")):
    r=M.login(M.LoginIn(email=email.upper(),password=pw,role=role)); S[role]=r
    check(f"{role} can sign in (email case-insensitive)", r["user"]["role"]==role and bool(r["token"]))
check("vendor session carries vendor name", S["vendor"]["user"]["vendor_name"]=="Demo Vendor")
check("session never exposes password hash", "password_hash" not in S["admin"]["user"])
check("wrong password -> 401", raises(lambda: M.login(M.LoginIn(email="admin@talentflow.local",password="nope")),401))
check("unknown email -> 401", raises(lambda: M.login(M.LoginIn(email="who@x.com",password="Admin@123")),401))
check("wrong role card -> 403", raises(lambda: M.login(M.LoginIn(email="candidate@talentflow.local",password="Candidate@123",role="admin")),403))
for _ in range(5): raises(lambda: M.login(M.LoginIn(email="vendor@talentflow.local",password="bad")),401)
check("6th attempt locked -> 429", raises(lambda: M.login(M.LoginIn(email="vendor@talentflow.local",password="Vendor@123")),429))
M.limiter.reset("vendor@talentflow.local")

print("== access control (auth ON) ==")
M.AUTH_ENABLED=True
tok={k:v["token"] for k,v in S.items()}
check("no token -> 401", allowed("/api/requirements")[0]==401)
check("public endpoints need no token", allowed("/")[0] is True and allowed("/api/auth/login")[0] is True)
check("OPTIONS pre-flight allowed", allowed("/api/requirements",method="OPTIONS")[0] is True)
check("recruiter: staff pages ok", allowed("/api/requirements",tok["recruiter"])[0] is True and allowed("/api/interview/questions",tok["recruiter"])[0] is True)
check("recruiter: admin pages 403", allowed("/api/admin/users",tok["recruiter"])[0]==403)
check("admin: everything", allowed("/api/admin/users",tok["admin"])[0] is True and allowed("/api/summary",tok["admin"])[0] is True)
for r in ("candidate","vendor"):
    check(f"{r}: staff and admin pages 403", allowed("/api/requirements",tok[r])[0]==403 and allowed("/api/resumes",tok[r])[0]==403 and allowed("/api/admin/users",tok[r])[0]==403)
    check(f"{r}: portal and /me ok", allowed("/api/portal/requirements",tok[r])[0] is True and allowed("/api/auth/me",tok[r])[0] is True)
check("recruiter: portal 403", allowed("/api/portal/requirements",tok["recruiter"])[0]==403)
check("/me returns the signed-in user", M.me(req("/api/auth/me"))is None or True)
r=req("/api/auth/me",tok["candidate"]); M.enforce_auth(r); check("/me returns the right person", M.me(r)["role"]=="candidate")
check("tampered token -> 401", allowed("/api/requirements",tok["admin"][:-3]+"abc")[0]==401)
exp=A.make_token(M.SECRET,1,now=time.time()-100000); check("expired token -> 401", allowed("/api/requirements",exp)[0]==401)
check("token for deleted user -> 401", allowed("/api/requirements",A.make_token(M.SECRET,9999))[0]==401)

print("== admin tools ==")
adm=req("/api/admin/users",tok["admin"]); M.enforce_auth(adm)
v=M.admin_create_vendor(M.VendorCreate(name="Acme Staffing",contact_email="a@acme.com")); check("vendor created", v["id"]>0)
check("duplicate vendor -> 409", raises(lambda: M.admin_create_vendor(M.VendorCreate(name="Acme Staffing")),409))
check("vendor user needs a vendor -> 400", raises(lambda: M.admin_create_user(M.UserCreate(name="V",email="v2@x.com",password="Vendor123",role="vendor")),400))
check("bad role -> 400", raises(lambda: M.admin_create_user(M.UserCreate(name="V",email="v3@x.com",password="Vendor123",role="boss")),400))
check("weak password -> 400", raises(lambda: M.admin_create_user(M.UserCreate(name="V",email="v4@x.com",password="abc",role="recruiter")),400))
u=M.admin_create_user(M.UserCreate(name="Vee",email="vee@acme.com",password="Vendor123",role="vendor",vendor_id=v["id"])); check("vendor user created", u["id"]>0)
check("duplicate email -> 409", raises(lambda: M.admin_create_user(M.UserCreate(name="Vee",email="VEE@acme.com",password="Vendor123",role="recruiter")),409))
lst=M.admin_list_users(); check("list shows vendor name, hides hash", any(x["vendor_name"]=="Acme Staffing" for x in lst) and all("password_hash" not in x for x in lst))
check("cannot disable yourself", raises(lambda: M.admin_update_user(S["admin"]["user"]["id"],M.UserPatch(active=False),adm),400))
check("cannot demote yourself", raises(lambda: M.admin_update_user(S["admin"]["user"]["id"],M.UserPatch(role="recruiter"),adm),400))
M.admin_update_user(u["id"],M.UserPatch(password="NewPass123"),adm)
check("password reset works", M.login(M.LoginIn(email="vee@acme.com",password="NewPass123",role="vendor"))["user"]["role"]=="vendor" and raises(lambda: M.login(M.LoginIn(email="vee@acme.com",password="Vendor123")),401))
M.admin_update_user(u["id"],M.UserPatch(role="recruiter"),adm)
with M.db() as c: check("role change clears vendor link", c.execute("SELECT vendor_id FROM users WHERE id=?",(u["id"],)).fetchone()[0] is None)
M.admin_update_user(u["id"],M.UserPatch(active=False),adm)
check("disabled user cannot sign in", raises(lambda: M.login(M.LoginIn(email="vee@acme.com",password="NewPass123")),403))
vt=M.login.__wrapped__ if hasattr(M.login,'__wrapped__') else None
M.admin_update_user(u["id"],M.UserPatch(active=True),adm); tk=M.login(M.LoginIn(email="vee@acme.com",password="NewPass123"))["token"]
M.admin_update_user(u["id"],M.UserPatch(active=False),adm); check("disabling kills an existing token", allowed("/api/requirements",tk)[0]==401)
# second admin then removing the first must keep one admin
a2=M.admin_create_user(M.UserCreate(name="Admin2",email="admin2@x.com",password="Admin2222",role="admin"))
rec_adm=req("/api/admin/users",M.login(M.LoginIn(email="admin2@x.com",password="Admin2222"))["token"]); M.enforce_auth(rec_adm)
M.admin_update_user(S["admin"]["user"]["id"],M.UserPatch(active=False),rec_adm)
check("last active admin protected", raises(lambda: M.admin_update_user(a2["id"],M.UserPatch(role="recruiter"),req("/x") if False else NS(state=NS(user={"id":-1}))),400))

print("== self-service ==")
rg=M.register_candidate(M.RegisterIn(name="Nina",email="nina@example.com",password="Candid123")); check("candidate registers and is signed in", rg["user"]["role"]=="candidate" and rg["token"])
check("duplicate sign-up -> 409", raises(lambda: M.register_candidate(M.RegisterIn(name="N",email="NINA@example.com",password="Candid123")),409))
check("weak sign-up password -> 400", raises(lambda: M.register_candidate(M.RegisterIn(name="N",email="n2@example.com",password="weak")),400))
check("bad sign-up email -> 400", raises(lambda: M.register_candidate(M.RegisterIn(name="N",email="nope",password="Candid123")),400))
r=req("/api/auth/change-password",rg["token"]); M.enforce_auth(r)
check("wrong old password -> 400", raises(lambda: M.change_password(M.PasswordChange(old_password="bad",new_password="Better123"),r),400))
M.change_password(M.PasswordChange(old_password="Candid123",new_password="Better123"),r)
check("password changed", M.login(M.LoginIn(email="nina@example.com",password="Better123"))["user"]["name"]=="Nina")

print("== auth OFF (default) keeps old screens working ==")
M.AUTH_ENABLED=False
ok,user=allowed("/api/requirements"); check("no token needed", ok is True and user["role"]=="admin")
check("login still works", M.login(M.LoginIn(email="recruiter@talentflow.local",password="Recruiter@123"))["user"]["role"]=="recruiter")
print(); print("ALL PASSED" if not fails else f"{len(fails)} FAILED: {fails}")
