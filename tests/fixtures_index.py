from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "verification" / "examples"
POS = sorted(p.name for p in (EX / "valid").glob("*.json"))
NEG = sorted(p.name for p in (EX / "invalid").glob("*.json"))


def load(name, group):
    import json
    p = EX / group / name
    if not p.suffix:
        p = p.with_suffix(".json")
    return json.loads(p.read_text())
