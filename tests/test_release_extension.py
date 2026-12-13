"""tools/release.py y la extensión de Firefox: sale solo cuando cambió (su versión es entonces la de la entrega), y
un cambio sin versión nueva se nota antes de empezar."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parent.parent / "tools" / "release.py"

pytestmark = pytest.mark.skipif(shutil.which("git") is None or sys.platform == "win32", reason="needs git")


def release(monkeypatch, root):
    spec = importlib.util.spec_from_file_location("release_tool", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", root)
    return module


def git(root, *args):
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false",
                    *args], cwd=root, check=True, capture_output=True)


def write_manifest(root, version):
    (root / "firefox" / "manifest.json").write_text(json.dumps({"version": version}, indent=2) + "\n")


def test_the_extension_goes_out_only_when_it_changed(tmp_path, monkeypatch):
    root = tmp_path
    (root / "firefox").mkdir()
    git(root, "init", "-q")
    write_manifest(root, "1.0.0")
    (root / "firefox" / "background.js").write_text("// one\n")
    (root / "README.md").write_text("x\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")
    tool = release(monkeypatch, root)
    assert tool.extension_version() == "1.0.0" and tool.extension_news() == ""
    # (the program changes, the extension doesn't: nothing to send)
    (root / "README.md").write_text("y\n")
    git(root, "commit", "-q", "-am", "program")
    assert tool.extension_news() == ""
    # Its code changes: it needs a new version, and the change is named
    (root / "firefox" / "background.js").write_text("// two\n")
    git(root, "commit", "-q", "-am", "extension")
    assert tool.extension_news() == "firefox/background.js"
    # (its version raised: up to date again)
    write_manifest(root, "1.1.0")
    git(root, "commit", "-q", "-am", "version")
    assert tool.extension_version() == "1.1.0" and tool.extension_news() == ""
