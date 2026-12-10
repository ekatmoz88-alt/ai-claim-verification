"""K6 — static gate: the Python tool must never touch approval/review APIs."""
from pathlib import Path
import pytest

SRC = (Path(__file__).parent.parent / "src/verify.py").read_text()
BANNED = ["reviews", "approvals", "/pulls/", "CODEOWNERS", "GITHUB_TOKEN",
          "required_approving_review_count"]


@pytest.mark.parametrize("token", BANNED)
def test_k6_no_approval_access(token):
    assert token not in SRC, f"verify.py must not reference {token}"
