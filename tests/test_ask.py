"""Preguntar por la selección (core/ask.py, gui/asking.py), con un servidor de prueba que habla como Ollama."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pymupdf
import pytest

from py_pdftools.core import ask


class Fake(BaseHTTPRequestHandler):
    asked: list = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != "/v1/models":
            self.send_error(404)
            return
        body = json.dumps({"data": [{"id": "llama3"}, {"id": "mistral"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        request = json.loads(self.rfile.read(length))
        Fake.asked.append(request)
        if request["model"] == "missing":
            body = json.dumps({"error": {"message": "model 'missing' not found"}}).encode()
            self.send_response(404)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for piece in ("Arms ", "and the ", "man I sing."):
            chunk = {"choices": [{"delta": {"content": piece}}]}
            self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.flush()
        self.wfile.write(b"data: [DONE]\n\n")


@pytest.fixture
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    Fake.asked = []
    yield f"http://127.0.0.1:{httpd.server_address[1]}/v1"
    httpd.shutdown()
    httpd.server_close()


def test_the_client(server):
    assert ask.models(server) == ["llama3", "mistral"]
    messages = ask.messages_for("translate", "Arma virumque\ncano", "Aeneis", "English")
    assert "".join(ask.stream(server, "llama3", messages)) == "Arms and the man I sing."
    sent = Fake.asked[-1]
    assert sent["stream"] and sent["messages"][0]["role"] == "system" and "Aeneis" in sent["messages"][0]["content"]
    assert "Arma virumque cano" in sent["messages"][1]["content"]
    with pytest.raises(ask.AskError, match="not found"):
        list(ask.stream(server, "missing", messages))
    with pytest.raises(ask.AskError, match="No model server answers"):
        ask.models("http://127.0.0.1:9/v1")
    with pytest.raises(ask.AskError, match="No model is chosen"):
        list(ask.stream(server, "", messages))
    assert ask.is_local(server) and not ask.is_local("https://api.example.com/v1")


def test_in_the_window(server, tmp_path, monkeypatch):
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication, QMenu

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.core import config
    from py_pdftools.gui import asking
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "Arma virumque cano", fontsize=14)
    doc.save(tmp_path / "a.pdf")
    w = MainWindow()
    try:
        assert w.open_path(tmp_path / "a.pdf")
        assert asking.add_menu(QMenu(), w, "Arma") is None  # (off at first)
        config.set_many({"ask_enabled": True, "ask_address": server, "ask_model": "llama3"})
        menu = QMenu()
        sub = asking.add_menu(menu, w, "Arma")
        assert [a.text() for a in sub.actions() if a.text()][:2] == ["Explain it", "Translate it"]
        monkeypatch.setattr(w.canvas, "selection_rects", lambda: {0: [(72, 88, 200, 104)]})
        d = w.ask_about_selection("Arma virumque cano", "translate")

        def wait():
            loop = QEventLoop()
            d.worker.finished.connect(loop.quit)
            QTimer.singleShot(5000, loop.quit)
            if d.worker.isRunning():
                loop.exec()
            QApplication.processEvents()

        wait()
        assert d.last_answer() == "Arms and the man I sing." and "man I sing" in d.view.toPlainText()
        d.follow.setText("Who is the man?")
        d.ask_more()
        wait()
        sent = Fake.asked[-1]["messages"]
        assert [m["role"] for m in sent] == ["system", "user", "assistant", "user"]  # (the conversation)
        assert d.keep_as_note()
        note = w.annotations[-1]
        assert note.kind == "note" and note.contents == "Arms and the man I sing." and note.page == 0
        d.close()
    finally:
        w.maybe_discard = lambda: True
        w.drop_work()
        w.close()
        w.deleteLater()


def test_the_settings(server, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.core import config
    from py_pdftools.gui.prefs import SettingsDialog
    from py_pdftools.gui.window import MainWindow

    w = MainWindow()
    d = SettingsDialog(w.prefs, w)
    try:
        assert not d.ask_enabled.isChecked() and "doesn't leave it" in d.ask_where.text()
        d.ask_address.setEditText("https://api.example.com/v1")
        assert "will be sent to https://api.example.com/v1" in d.ask_where.text()
        d.ask_address.setEditText(server)
        assert d._find_models() == ["llama3", "mistral"]
        d.ask_enabled.setChecked(True)
        d.apply()
        assert config.get("ask_enabled") and config.get("ask_model") == "llama3" and config.get("ask_address") == server
    finally:
        d.deleteLater()
        w.close()
        w.deleteLater()
