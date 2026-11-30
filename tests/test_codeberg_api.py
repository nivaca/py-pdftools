"""tools/codeberg.py: the releases on Codeberg through its API (not tea). The network is replaced here: what
would be asked is checked, not sent."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import codeberg  # noqa: E402


def test_upload_replaces_and_create(tmp_path, monkeypatch):
    calls = []
    state = {"release": {"id": 7, "assets": [{"name": "a.zip", "id": 70}]}}

    def call(method, path, data=None, content_type="application/json", key=None):
        calls.append((method, path.split("?")[0]))
        if method == "POST" and path.endswith("/releases"):
            state["release"] = {"id": 8, "assets": []}
        return None

    monkeypatch.setattr(codeberg, "call", call)
    monkeypatch.setattr(codeberg, "release", lambda repo, tag: state["release"])
    a, b = tmp_path / "a.zip", tmp_path / "b.txt"
    a.write_bytes(b"x")
    b.write_text("y")
    codeberg.upload("me/p", "v1", [a, b])
    assert calls == [("DELETE", "/repos/me/p/releases/7/assets/70"), ("POST", "/repos/me/p/releases/7/assets"),
                     ("POST", "/repos/me/p/releases/7/assets")]
    calls.clear()
    state["release"] = None
    codeberg.create("me/p", "v2", "Title", "Notes", [a])
    assert calls == [("POST", "/repos/me/p/releases"), ("POST", "/repos/me/p/releases/8/assets")]


def test_token(tmp_path, monkeypatch):
    monkeypatch.delenv("CODEBERG_TOKEN", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    (tmp_path / "tea").mkdir()
    (tmp_path / "tea" / "config.yml").write_text(
        "logins:\n- name: gitea\n  token: nope\n- name: codeberg\n  url: https://codeberg.org\n  token: abc123\n")
    assert codeberg.token() == "abc123"
    monkeypatch.setenv("CODEBERG_TOKEN", "fromenv")
    assert codeberg.token() == "fromenv"
