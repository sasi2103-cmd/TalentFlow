from pathlib import Path

path = Path("app/local_ai.py")
source = path.read_text(encoding="utf-8")

changes = [
    (
        '"maxItems":18',
        '"maxItems":25'
    ),
    (
        '"category":{"type":"string"}',
        '"category":{"type":"string","enum":["Engineering","HDL","Architecture","Tools","Programming","Testing","Verification","Debugging","Validation","Firmware","Security","Protocol"]}'
    ),
    (
        'Extract at most 18 distinct technical skills.',
        'Extract at most 25 distinct technical skills.'
    ),
    (
        '"num_predict":520',
        '"num_predict":1600'
    )
]

for old, new in changes:
    count = source.count(old)
    if count != 1:
        raise SystemExit(
            f"STOP: Expected exactly one occurrence of {old!r}; found {count}. No changes saved."
        )
    source = source.replace(old, new, 1)

path.write_text(source, encoding="utf-8")
print("SUCCESS: Four targeted settings updated.")
