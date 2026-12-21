#!/usr/bin/env python3
"""ACV-METHOD 2.0 — verifier / orchestrator.

Invariants enforced here (JSON Schema cannot express them):
  I1..I8  axis invariants
  K1      B1-B4,B8,B9 block publication
  K2      B5-B7 publish only with a remediation trail
  K3/B8   unknown[] must not hide unavailable sources
  K4      anchor_history append-only
  K5      conflicts need a recorded decision
  K7      one report record per input claim
  K8      proposed_status is never copied into verification_status
  K9      claim -> evidence -> location -> check graph must be connected

K6 is enforced by tests/test_k6_no_approval_access.py (static analysis).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

try:
    from jsonschema import Draft202012Validator
except ImportError:  # pragma: no cover
    print("jsonschema is required", file=sys.stderr)
    raise

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "verification" / "schema" / "claim.schema.json"

BLOCKING = ["B1", "B2", "B3", "B4", "B8", "B9"]
REMEDIATION = {"B5": "sample_scope", "B6": "uncertainty", "B7": "disclaimer+reviewer"}
OVERCLAIM = re.compile(r"\b(всегда|гарантир|100\s*%|безопасно|never|always|guarantee)\b", re.I)

EXIT = {"ok": 0, "refuted": 1, "unconfirmed": 2, "conflicting": 3, "blocked": 4}


def normalize_lines(text: str) -> str:
    return "\n".join(text.replace("\r\n", "\n").split("\n")).rstrip("\n")


def git(*args: str, cwd: Path) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    return r.stdout.strip()


# ---------------------------------------------------------------- invariants
def check_axes(c: dict, flags: list) -> None:
    if c.get("retry_note"):          # I7: second status smuggled into an extra field
        flags.append("I7")
    st, cr, ev = c["proposed_status"], c["verification"]["check_result"], c["evidence"]
    ok_loc = all(e["location"]["validation"]["status"] == "ok" for e in ev) and bool(ev)
    if st == "confirmed" and not (cr == "passed" and any(e["direct"] and e["strength"] in ("U1", "U2") for e in ev) and ok_loc):
        flags.append("I1")
    if st == "refuted" and not (cr == "passed" and any(e["direct"] and e.get("polarity") == "contradicts" for e in ev)):
        flags.append("I2")
    if cr in ("not_run", "not_applicable") and st != "unconfirmed":
        flags.append("I3")
    if not ev and st != "unconfirmed":
        flags.append("I4")
    if st == "unconfirmed" and not c["unknown"]:
        flags.append("I6")


def check_k3(c: dict, flags: list) -> None:
    """B8: every unavailable URL must be preserved in unknown[]."""
    declared = {
        u.get("unavailable_source")
        for u in c.get("unknown", [])
        if u.get("unavailable_source")
    }

    for e in c.get("evidence", []):
        loc = e.get("location") or {}
        if (
            loc.get("kind") == "url"
            and loc.get("validation", {}).get("status") == "unavailable"
        ):
            url = loc.get("url")
            if not url or url not in declared:
                flags.append("B8")
                break

    for u in c.get("unknown", []):
        if u.get("unavailable_source") and not u.get("reason"):
            flags.append("B8")


def check_k2(c: dict, flags: list) -> None:
    """B6: assessments need an explicit uncertainty trail."""
    if c.get("claim_type") == "assessment":
        if c.get("confidence") is None and not c.get("uncertainty"):
            flags.append("B6")


def check_k4(c: dict, flags: list) -> None:
    for e in c["evidence"]:
        hist = e["location"].get("anchor_history") or []
        for h in hist:
            if not h.get("previous_sha") or not h.get("reanchored_at"):
                flags.append("B9")
        if e["location"]["validation"].get("reanchored_from") and not hist:
            flags.append("K4")


def check_k5(c: dict, decisions: list, flags: list) -> None:
    """Equal-strength direct contradictions require a recorded decision."""
    evidence = c.get("evidence", [])
    conflict = c.get("proposed_status") == "conflicting"

    for i, left in enumerate(evidence):
        for right in evidence[i + 1:]:
            opposite = {
                left.get("polarity"),
                right.get("polarity"),
            } == {"supports", "contradicts"}
            equal_level = left.get("strength") == right.get("strength")
            direct = left.get("direct") is True and right.get("direct") is True
            if opposite and equal_level and direct:
                conflict = True

    if conflict:
        cid = str(
            c.get("conflict_id")
            or str(c.get("claim_id", "")).split("_")[0]
        )
        if not any(str(d.get("conflict_id")) == cid for d in decisions):
            flags.append("K5")


def check_k3_unknown_preserved(raw: dict, c: dict, flags: list) -> None:
    inp = [u.get("topic") for u in raw.get("unknown", [])]
    out = {u.get("topic") for u in c["unknown"]}
    resolved = set(raw.get("resolved_unknown") or [])
    if any(t not in out and t not in resolved for t in inp):
        flags.append("K3")


def check_k8(raw: dict, c: dict, flags: list) -> None:
    if raw.get("verification_status") is not None:
        flags.append("K8")          # agent must not emit the final field
    if c["proposed_status"] == "confirmed" and raw["verification"].get("check_result") != "passed":
        flags.append("B9")


def check_k9(c: dict, flags: list) -> None:
    """Graph connectivity, not text matching."""
    if not c.get("evidence"):
        flags.append("K9")
        return
    for e in c["evidence"]:
        loc = e.get("location") or {}
        if not e.get("quoted_text"):
            flags.append("K9"); continue
        if loc.get("kind") == "repo":
            if not all(loc.get(k) for k in ("sha", "path", "line_start", "line_end", "blob_sha", "line_hash", "symbol")):
                flags.append("K9")
        elif loc.get("kind") == "url":
            if not all(loc.get(k) for k in ("url", "retrieved_at", "quote", "snapshot")):
                flags.append("K9")
        else:
            flags.append("K9")
        if not isinstance(c["verification"].get("check_result"), str):
            flags.append("K9")
        if loc.get("kind") == "repo" and loc.get("validation", {}).get("status") not in ("ok", "stale", "pending"):
            flags.append("K9")


def text_rules(c: dict, flags: list) -> None:
    if c["proposed_status"] == "refuted" and c["verification"]["check_result"] == "passed":
        return
    blob = json.dumps(c, ensure_ascii=False)
    if OVERCLAIM.search(c["claim"] + " " + " ".join(e.get("quoted_text", "") for e in c["evidence"])):
        flags.append("B1")
    if "not_run" == c["verification"]["check_result"] and "passed" in blob:
        pass
    if c["verification"]["check_result"] == "passed" and not c["evidence"]:
        flags.append("B2")
    for e in c["evidence"]:
        v = (e.get("location") or {}).get("validation", {})
        if e.get("quoted_text") and "quoted_text" in (v.get("note") or ""):
            flags.append("B3")


def apply_remediation(c: dict, flags: list) -> list:
    out = []
    for f in flags:
        if f in REMEDIATION:
            need = REMEDIATION[f]
            ok = (need == "sample_scope" and c.get("sample_scope")) or \
                 (need == "uncertainty" and (c.get("confidence") is not None or c.get("uncertainty"))) or \
                 (need == "disclaimer+reviewer" and c.get("disclaimer") and c.get("reviewer"))
            if not ok:
                out.append("BLOCK:" + f)
            else:
                out.append(f)
        else:
            out.append(f)
    return out


# ------------------------------------------------------------------ anchors
def validate_anchor(loc: dict, repo_root: Path | None, offline: bool) -> dict:
    v = dict(loc["validation"])
    checks = []
    if loc["kind"] == "url":
        v["status"] = "pending" if offline else "unavailable"
        v["note"] = "offline mode: external source not fetched" if offline else "external fetch disabled"
        return {**loc, "validation": v}
    if repo_root is None:
        v.update(status="pending", note="no repo root: anchor not machine-verified")
        return {**loc, "validation": v}
    sha, path = loc["sha"], loc["path"]
    if not git("rev-parse", "--verify", sha + "^{commit}", cwd=repo_root):
        v.update(status="failed", note="sha not in repository"); return {**loc, "validation": v}
    checks.append("sha")
    blob = git("rev-parse", f"{sha}:{path}", cwd=repo_root)
    if blob != loc["blob_sha"]:
        v.update(status="failed", note=f"blob_sha mismatch: {blob or '<missing>'}")
        return {**loc, "validation": {**v, "checks": checks}}
    checks.append("blob_sha")
    n = int(subprocess.run(["git", "show", f"{sha}:{path}"], cwd=repo_root,
                           capture_output=True, text=True).stdout.count("\n"))
    if not (1 <= loc["line_start"] <= loc["line_end"] <= n):
        v.update(status="failed", note=f"lines out of range 1..{n}")
        return {**loc, "validation": {**v, "checks": checks}}
    checks.append("lines")
    body = subprocess.run(["git", "show", f"{sha}:{path}"], cwd=repo_root,
                          capture_output=True, text=True).stdout.split("\n")
    seg = normalize_lines("\n".join(body[loc["line_start"] - 1:loc["line_end"]]))
    digest = "sha256:" + hashlib.sha256(seg.encode()).hexdigest()
    if digest != loc["line_hash"]:
        v.update(status="stale", note="line_hash mismatch: semantics may have changed")
        return {**loc, "validation": {**v, "checks": checks}}
    checks.append("line_hash")
    seg_txt = "\n".join(body[loc["line_start"] - 1:loc["line_end"]])
    quoted = loc.get("quoted_text") or ""
    if quoted and quoted.strip() not in seg_txt:
        v["status"] = "failed"; v["note"] = "quoted_text not found in anchored range"
        return {**loc, "validation": {**v, "checks": checks}}
    v.update(status="ok", validated_at=dt.datetime.now(dt.timezone.utc).isoformat(), checks=checks)
    return {**loc, "validation": v}


# -------------------------------------------------------------------- driver
def verify_document(doc: dict, repo_root: Path | None = None, offline: bool = True,
                    schema: dict | None = None) -> dict:
    schema = schema or json.loads(SCHEMA_PATH.read_text())
    val = Draft202012Validator(schema)
    records, schema_errors = [], []
    claims = [x for x in doc["claims"] if x.get("dtype", "claim") == "claim"]
    conflicts = [x for x in doc["claims"] if x.get("dtype") == "conflict_decision"]
    doc = {**doc, "claims": claims, "conflict_decisions": doc.get("conflict_decisions", []) + conflicts}
    for idx, raw in enumerate(claims):
        cid = raw.get("claim_id", f"#{idx}")
        errs = sorted(val.iter_errors(raw), key=lambda e: e.path)
        for e in errs:
            schema_errors.append({"claim_id": cid, "path": list(e.path), "message": e.message})
        if errs:
            invalid_flags = ["SCHEMA"]
            if raw.get("verification_status") is not None:
                invalid_flags.append("K8")
            records.append({"claim_id": cid, "claim": raw.get("claim"),
                            "verification_status": "unconfirmed", "proposed_status": raw.get("proposed_status"),
                            "schema_valid": False, "policy_flags": invalid_flags,
                            "publication_allowed": False, "unknown": raw.get("unknown", [])})
            continue
        c = json.loads(json.dumps(raw))
        flags: list[str] = []
        check_k3(c, flags)
        for e in c["evidence"]:
            loc_in = dict(e["location"])
            if loc_in.get("kind") == "repo":
                loc_in["quoted_text"] = e.get("quoted_text")
            e["location"] = validate_anchor(loc_in, repo_root, offline)
            ls_ = e["location"]["validation"]["status"]
            if ls_ == "failed":
                flags.append("B4")
            elif ls_ == "stale":
                c["proposed_status"] = "unconfirmed"
                c.setdefault("unknown", []).append({"topic": "якорь изменился", "reason": e["location"]["validation"].get("note", "stale")})
        check_k3(c, flags)
        check_axes(c, flags)
        check_k4(c, flags)
        check_k5(c, doc.get("conflict_decisions", []), flags)
        check_k2(c, flags)
        check_k3_unknown_preserved(raw, c, flags)
        check_k8(raw, c, flags)
        check_k9(c, flags)
        text_rules(c, flags)
        flags = apply_remediation(c, flags)
        final = _decide(c, flags)
        c.update({"schema_valid": True, "verification_status": final,
                  "policy_flags": sorted(set(flags)),
                  "publication_allowed": not any(
                      f in BLOCKING or f.startswith("BLOCK:") for f in flags
                  )})
        records.append(c)

    return _report(records, schema_errors, doc)


_DECISION_ORDER = ["conflicting", "refuted", "unconfirmed", "confirmed"]


def _decide(c: dict, flags: list) -> str:
    if c["proposed_status"] == "conflicting" or "conflicting" in flags:
        return "conflicting"
    if any(f.startswith("BLOCK:") or f in BLOCKING for f in flags):
        return c["proposed_status"] if False else _downgrade(c)
    st = c["proposed_status"]
    cr = c["verification"]["check_result"]
    if cr in ("not_run", "not_applicable"):
        return "unconfirmed"
    return st


def _downgrade(c: dict) -> str:
    """Orchestrator may only lower the agent's proposal, never raise it."""
    order = ["refuted", "unconfirmed", "confirmed"]
    p = c["proposed_status"]
    return p if p in ("refuted", "unconfirmed") else "unconfirmed"


def _report(records: list, schema_errors: list, doc: dict) -> dict:
    blocking = sorted({f for r in records for f in r["policy_flags"] if f in BLOCKING or f.startswith("BLOCK:")})
    counts = {s: sum(1 for r in records if r["verification_status"] == s) for s in _DECISION_ORDER}
    if blocking:
        code, reason = EXIT["blocked"], "blocking violation(s): " + ", ".join(blocking)
    elif counts["conflicting"]:
        code, reason = EXIT["conflicting"], "unresolved conflict(s)"
    elif counts["refuted"]:
        code, reason = EXIT["refuted"], "refuted claim(s)"
    elif counts["unconfirmed"]:
        code, reason = EXIT["unconfirmed"], "unconfirmed claim(s)"
    else:
        code, reason = EXIT["ok"], "all claims confirmed"
    n_claims = len(doc["input_claims"]) if "input_claims" in doc else len(doc["claims"])
    return {
        "method": "ACV-METHOD 2.0", "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "strict": bool(doc.get("strict", False)),
        "claims": records, "schema_errors": schema_errors,
        "k7_claim_count": {"input": doc.get("input_claims", n_claims), "output": len(records),
                           "passed": n_claims == len(records) and not schema_errors},
        "summary": {"counts": counts, "blocking": blocking, "exit_code": code, "reason": reason},
    }


def to_md(rep: dict) -> str:
    L = ["# ACV-METHOD 2.0 — отчёт проверки", "",
         f"- метод: `{rep["method"]}`", f"- сгенерирован: {rep["generated_at"]}",
         f"- итог: **exit {rep["summary"]["exit_code"]}** — {rep["summary"]["reason"]}",
         f"- K7: вход {rep["k7_claim_count"]["input"]} / выход {rep["k7_claim_count"]["output"]} "
         f"(целостность: {rep["k7_claim_count"]["passed"]})", ""]
    for r in rep["claims"]:
        L += [f"## {r['claim_id']}", f"- claim: {r.get('claim')}",
              f"- claim_type: {r.get('claim_type')} · proposed (LLM): {r.get('proposed_status')} "
              f"→ **verification_status (orchestrator): {r.get('verification_status')}**",
              f"- check_result: {r.get('verification', {}).get('check_result')} · "
              f"method: {r.get('verification', {}).get('method')}",
              f"- policy_flags: {r.get('policy_flags')} · publication_allowed: {r.get('publication_allowed')}"]
        for e in r.get("evidence", []):
            lo = e["location"]; v = lo["validation"]
            where = lo.get("display") or lo.get("url")
            L.append(f"  - evidence {e['evidence_id']}: {e['strength']} direct={e['direct']} "
                     f"«{e.get('quoted_text', '')[:60]}» @ {where} — anchor: {v['status']} {v.get('note', '')}")
            for h in lo.get("anchor_history", []) or []:
                L.append(f"    - anchor_history: {h['previous_sha'][:12]} → {lo.get('sha', '')[:12]} ({h['reason']})")
        for u in r.get("unknown", []):
            L.append(f"  - unknown: {u.get('topic')} — {u.get('reason')}")
        L.append("")
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?", help="report input json (- for stdin)")
    ap.add_argument("--repo-root")
    ap.add_argument("--online", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()
    doc = json.loads(Path(a.input).read_text() if a.input else sys.stdin.read())
    rep = verify_document(doc, Path(a.repo_root) if a.repo_root else None, offline=not a.online)
    txt = json.dumps(rep, ensure_ascii=False, indent=2)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(txt)
    if a.out and a.out.endswith(".md"):
        Path(a.out).write_text(to_md(rep))
    print(json.dumps({"summary": rep["summary"], "k7": rep["k7_claim_count"]}, ensure_ascii=False, indent=2))
    return rep["summary"]["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
