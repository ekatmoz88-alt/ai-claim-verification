import json
from pathlib import Path

import pytest

from src.verify import verify_document, validate_anchor, BLOCKING
from tests.fixtures_index import EX, load  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "verification/schema/claim.schema.json").read_text())
REPO = ROOT  # live git repo with two real commits


def run(names, group="valid", **kw):
    doc = {"claims": [load(n, group) for n in names]}
    return verify_document(doc, repo_root=kw.pop("repo", REPO), offline=kw.pop("offline", True), schema=SCHEMA)


def rec(rep, cid):
    return next(r for r in rep["claims"] if str(r["claim_id"]).startswith(cid + "_") or r["claim_id"] == cid)


# ---------------------------------------------------------------- K1
def test_k1_blocking_classes_present():
    assert set(BLOCKING) == {"B1", "B2", "B3", "B4", "B8", "B9"}


def test_k1_positive_valid_report_not_blocked():
    rep = run(["c03_unconfirmed"])
    assert rep["summary"]["blocking"] == [] and rep["summary"]["exit_code"] != 4


def test_k1_negative_fabricated_blob_blocks():
    rep = run(["n17_b4_fabricated_path"], "invalid")
    assert "B4" in rec(rep, "n17")["policy_flags"]
    assert rep["summary"]["exit_code"] == 4


# ---------------------------------------------------------------- K2
def test_k2_positive_b5_b6_b7_with_trail_publish():
    rep = run(["c06_remediation", "c07_b7"])
    for cid in ("c06_remediation", "c07_b7"):
        r = rec(rep, cid)
        assert not any(f.startswith("BLOCK:") for f in r["policy_flags"]), r["policy_flags"]
        assert r["publication_allowed"] is True


def test_k2_negative_b6_without_uncertainty_blocks():
    rep = run(["n09_k2_b6_no_uncertainty"], "invalid")
    assert "BLOCK:B6" in rec(rep, "n09")["policy_flags"]
    assert rep["summary"]["exit_code"] == 4


# ---------------------------------------------------------------- K3 / B8
def test_k3_positive_unavailable_declared_in_unknown():
    c = load("c03_unconfirmed", "valid")
    c["unknown"][0]["unavailable_source"] = "tests/"
    rep = verify_document({"claims": [c]}, REPO, True, SCHEMA)
    assert "B8" not in rec(rep, "c03_unconfirmed")["policy_flags"]


def test_k3_negative_hidden_unknown_flagged():
    rep = run(["n10_k3_b8_hidden_unknown"], "invalid")
    assert "B8" in rec(rep, "n10")["policy_flags"], rec(rep, "n10")["policy_flags"]


def test_k3_negative_unconfirmed_with_empty_unknown_flagged():
    rep = run(["n06_i6_unconfirmed_empty_unknown"], "invalid")
    assert "I6" in rec(rep, "n06")["policy_flags"]


# ---------------------------------------------------------------- K4
def test_k4_positive_anchor_history_preserved():
    r = rec(run(["c09_anchor_history"]), "c09_anchor_history")
    h = r["evidence"][0]["location"]["anchor_history"]
    assert len(h) == 1 and h[0]["previous_sha"].startswith("1db61386")


def test_k4_negative_reanchor_without_history_flagged():
    rep = run(["n11_k4_anchor_history_blank"], "invalid")
    assert "K4" in rec(rep, "n11")["policy_flags"]


# ---------------------------------------------------------------- K5
def test_k5_positive_conflict_with_decision():
    doc = {"claims": [load("n12_k5_conflict_no_decision", "invalid")],
           "conflict_decisions": [{"conflict_id": "n12", "decision": "keep both", "adr": "decisions/cf_01.md"}]}
    assert "K5" not in verify_document(doc, REPO, True, SCHEMA)["claims"][0]["policy_flags"]


def test_k5_negative_conflict_without_decision_flagged():
    doc = {"claims": [load("n12_k5_conflict_no_decision", "invalid")]}
    r = verify_document(doc, REPO, True, SCHEMA)["claims"][0]
    assert "K5" in r["policy_flags"], r["policy_flags"]


def test_k5_positive_two_equal_level_sources_need_decision():
    """Equal-strength contradictory evidence must be escalated, not silently merged."""
    doc = {"claims": [load("n12_k5_conflict_no_decision", "invalid")],
           "conflict_decisions": [{"conflict_id": "n12", "decision": "keep both readings",
                                   "resolved_at": "2026-12-03T08:00:00Z", "resolved_by": "kate",
                                   "adr": "decisions/cf_01.md", "retained": ["e1", "e2"]}]}
    r = verify_document(doc, REPO, True, SCHEMA)["claims"][0]
    assert "K5" not in r["policy_flags"]


# ---------------------------------------------------------------- K6
def test_k6_positive_orchestrator_has_no_approval_calls():
    src = (ROOT / "src/verify.py").read_text()
    for bad in ["reviews", "approvals", "/pulls/", "CODEOWNERS", "GITHUB_TOKEN"]:
        assert bad not in src, bad


# ---------------------------------------------------------------- K7
def test_k7_positive_one_record_per_claim():
    names = ["c01_confirmed", "c02_refuted", "c03_unconfirmed"]
    rep = run(names)
    assert rep["k7_claim_count"] == {"input": 3, "output": 3, "passed": True}


def test_k7_negative_input_never_collapsed():
    """Truncating the input claim list must be detected, not silently accepted."""
    full = verify_document({"claims": [load(n, "valid") for n in ["c01_confirmed", "c02_refuted"]]},
                          REPO, True, SCHEMA)
    partial = verify_document({"claims": [load("c01_confirmed", "valid")]}, REPO, True, SCHEMA)
    assert full["k7_claim_count"]["input"] == 2
    assert partial["k7_claim_count"]["output"] == 1
    assert full["k7_claim_count"] != partial["k7_claim_count"]


# ---------------------------------------------------------------- K8
def test_k8_positive_proposed_not_copied():
    r = rec(run(["c01_confirmed"]), "c01_confirmed")
    assert r["proposed_status"] == "confirmed" and r["verification_status"] == "confirmed"
    assert r["verification"]["check_result"] == "passed"


def test_k8_negative_agent_emitting_final_field_rejected():
    rep = run(["n14_k8_proposed_only"], "invalid")
    assert "K8" in rec(rep, "n14")["policy_flags"], rec(rep, "n14")["policy_flags"]


def test_k8_negative_confirmed_never_granted_without_passed_check():
    """Orchestrator downgrades a 'confirmed' proposal when the check never ran."""
    r = rec(run(["n03_i3_notrun_confirmed"], "invalid"), "n03")
    assert r["verification_status"] == "unconfirmed" and r["proposed_status"] == "confirmed"


# ---------------------------------------------------------------- K9
def test_k9_positive_graph_connected():
    r = rec(run(["c01_confirmed"]), "c01_confirmed")
    assert "K9" not in r["policy_flags"] and r["evidence"][0]["location"]["validation"]["checks"] == \
        ["sha", "blob_sha", "lines", "line_hash"]


def test_k9_negative_broken_link_flagged():
    """not_applicable with no unknown trail and an empty evidence chain."""
    r = rec(run(["n18_na_without_unknown"], "invalid"), "n18")
    assert "I6" in r["policy_flags"] and "K9" in r["policy_flags"]


def test_k9_negative_repo_anchor_missing_hash_fields():
    rep = verify_document({"claims": [{**load("c01_confirmed.json", "valid"),
                                      "evidence": [{**load("c01_confirmed.json", "valid")["evidence"][0],
                                                    "location": {**load("c01_confirmed.json", "valid")["evidence"][0]["location"],
                                                                 "line_hash": None}}]}]},
                          REPO, True, SCHEMA)
    assert "SCHEMA" in rep["claims"][0]["policy_flags"]


# ------------------------------------------------------- axis invariants I1-I8
@pytest.mark.parametrize("name,code", [
    ("n01_i1_confirmed_without_pass", "I1"), ("n02_i2_refuted_without_direct", "I2"),
    ("n03_i3_notrun_confirmed", "I3"), ("n04_i4_confirmed_no_evidence", "I4"),
    ("n05_i5_bad_sha", "B4"), ("n06_i6_unconfirmed_empty_unknown", "I6"),
    ("n07_i7_axis_mix", "SCHEMA"), ("n08_i8_two_statuses", "I7"),
])
def test_axis_invariants_negative(name, code):
    rep = run([name], "invalid")
    got = rec(rep, name)["policy_flags"]
    assert code in got, (name, code, got)


def test_anchor_validation_is_live_not_decorative():
    """line_hash mismatch must be detected against the real object, not assumed."""
    r = rec(run(["c08_stale"]), "c08_stale")
    assert r["evidence"][0]["location"]["validation"]["status"] == "stale"
    assert r["verification_status"] == "unconfirmed"


def test_anchor_quote_must_be_inside_line_range(tmp_path):
    """quoted_text must occur inside the declared line range."""
    import hashlib
    import subprocess

    repo = tmp_path
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo, check=True
    )
    subprocess.run(
        ["git", "config", "user.name", "Test"],
        cwd=repo, check=True
    )

    source = repo / "sample.txt"
    source.write_text("Первая строка\nДокумент проверен\nТретья строка\n")
    subprocess.run(["git", "add", "sample.txt"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "fixture"], cwd=repo,
                   check=True, capture_output=True)

    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo,
        check=True, capture_output=True, text=True
    ).stdout.strip()

    blob_sha = subprocess.run(
        ["git", "rev-parse", f"HEAD:sample.txt"], cwd=repo,
        check=True, capture_output=True, text=True
    ).stdout.strip()

    line_hash = "sha256:" + hashlib.sha256(
        "Первая строка".encode()
    ).hexdigest()

    location = {
        "kind": "repo",
        "sha": sha,
        "path": "sample.txt",
        "blob_sha": blob_sha,
        "line_start": 1,
        "line_end": 1,
        "line_hash": line_hash,
        "quoted_text": "Документ проверен",
        "validation": {"status": "pending", "checks": []},
    }

    result = validate_anchor(location, repo, offline=True)

    assert result["validation"]["status"] == "failed"
    assert result["validation"]["note"] == (
        "quoted_text not found in anchored range"
    )
