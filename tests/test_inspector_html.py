"""Test that the ACV inspector HTML report exists and is valid."""
import os
import re


def test_inspector_html_exists():
    """Verify docs/acv-inspector.html exists."""
    path = os.path.join(os.path.dirname(__file__), "..", "docs", "acv-inspector.html")
    assert os.path.exists(path), f"Inspector HTML file not found at {path}"


def test_inspector_html_utf8():
    """Verify docs/acv-inspector.html is valid UTF-8."""
    path = os.path.join(os.path.dirname(__file__), "..", "docs", "acv-inspector.html")
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    # Ensure we can read the full file as UTF-8 without errors
    assert len(content) > 0, "HTML file is empty"


def test_inspector_html_valid_html():
    """Verify docs/acv-inspector.html contains valid HTML structure."""
    path = os.path.join(os.path.dirname(__file__), "..", "docs", "acv-inspector.html")
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    # Check for essential HTML elements
    assert "<!doctype html>" in content.lower(), "Missing DOCTYPE declaration"
    assert "<html" in content.lower(), "Missing html tag"
    assert "</html>" in content, "Missing closing html tag"
    assert "<head>" in content, "Missing head tag"
    assert "<body>" in content, "Missing body tag"


def test_inspector_no_secrets():
    """Verify docs/acv-inspector.html has no hardcoded secrets or local paths."""
    path = os.path.join(os.path.dirname(__file__), "..", "docs", "acv-inspector.html")
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    # Check for common secret patterns
    secret_patterns = [
        r"api_key\s*=\s*['\"][^'\"]+['\"]",
        r"api_key\s*:\s*['\"][^'\"]+['\"]",
        r"secret\s*=\s*['\"][^'\"]+['\"]",
        r"password\s*=\s*['\"][^'\"]+['\"]",
        r"token\s*=\s*['\"][^'\"]+['\"]",
        r"/home/[^\s']+",  # local paths starting with /home
        r"/tmp/[^\s']+",   # local paths starting with /tmp
    ]
    for pattern in secret_patterns:
        matches = re.findall(pattern, content, re.IGNORECASE)
        assert len(matches) == 0, f"Found potential secret/path in HTML: {matches}"