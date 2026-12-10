"""La extensión de Firefox por dentro (firefox/background.js y opened.js), corrida con node y un objeto browser
de prueba: las direcciones file:, las fichas de la página opened.html (solo ella, como pestaña, puede usarlas),
y el límite de PDF que una pestaña da a py-pdftools por minuto."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FIREFOX = ROOT / "firefox"

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="no node")

# Un browser de prueba: lo que background.js usa al cargarse, y la mensajería nativa, que responde «ok»
MOCK = """
const listeners = [];
const event = () => ({addListener: (f) => listeners.push(f), removeListener: () => {}});
const asked = [];
globalThis.browser = {
  runtime: {id: "me@test", getURL: (path) => "moz-extension://uuid/" + path, onInstalled: event(),
            onMessage: event(), reload: () => {},
            sendNativeMessage: async (host, message) => { asked.push(message); return {ok: true}; }},
  menus: {create: () => {}, onClicked: event()},
  action: {onClicked: event()},
  notifications: {create: () => {}},
  i18n: {getMessage: (key, args) => key + (args && args.length ? ":" + args.join(",") : "")},
  storage: {local: {get: async () => ({wait: WAIT, leftToFirefox: ""})}, onChanged: event()},
  permissions: {onAdded: event(), onRemoved: event(), contains: async () => false},
  downloads: {},
};
"""


def run(tmp_path, body: str, wait: int = 0):
    """BODY run after background.js, in its scope (it may print a JSON with out(...)); its output, read."""
    harness = tmp_path / "run.js"
    harness.write_text(MOCK.replace("WAIT", str(wait)) + """
const fs = require("fs");
const out = (value) => console.log(JSON.stringify(value));
eval(fs.readFileSync(process.argv[2], "utf8") + "\\n(async () => {\\n" + fs.readFileSync(process.argv[3], "utf8")
     + "\\n})().catch((e) => { console.error(e); process.exit(1); });");
""")
    (tmp_path / "body.js").write_text(body)
    done = subprocess.run(["node", str(harness), str(FIREFOX / "background.js"), str(tmp_path / "body.js")],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_local_paths(tmp_path):
    """file: addresses: a path of this computer (as Windows writes it, too); one with a host is refused."""
    found = run(tmp_path, """
const path = (url) => { try { return localPath(new URL(url)); } catch (e) { return "refused " + e.message; } };
out(["file:///home/ana/a%20b.pdf", "file://localhost/tmp/x.pdf", "file:///C:/Users/x.pdf",
     "file://server/share/x.pdf", "file://evil.example/x.pdf"].map(path));
""")
    assert found == ["/home/ana/a b.pdf", "/tmp/x.pdf", "C:/Users/x.pdf", "refused notLocal:server",
                     "refused notLocal:evil.example"]


PDF = """
const details = (tabId, url = "https://a.org/x.pdf") => ({method: "GET", statusCode: 200, incognito: false, tabId,
    url, responseHeaders: [{name: "Content-Type", value: "application/pdf"}]});
const token = (answer) => new URL(answer.redirectUrl).searchParams.get("token");
const page = browser.runtime.getURL("opened.html");
const sender = (tabId, extra = {}) => ({id: "me@test", frameId: 0, tab: {id: tabId, incognito: false},
                                        url: page + "?token=x", ...extra});
const opened = [];
openUrl = async (url, incognito) => { opened.push([url, incognito]); return "window"; };
"""


def test_tokens(tmp_path):
    """opened.html gets a token, not the address; only that page, as its own tab, can use it, once."""
    found = run(tmp_path, PDF + """
const answer = await watch(details(7));
const t = token(answer);
const result = {query: [...new URL(answer.redirectUrl).searchParams.keys()],
                leaked: answer.redirectUrl.includes("a.org")};
// (others: a web page, a frame inside a page, another tab, another extension, a made-up token)
result.others = [
  answerMessage({shown: t}, sender(7, {url: "https://evil.example/"})),
  answerMessage({shown: t}, sender(7, {frameId: 3})),
  await answerMessage({shown: t}, sender(8)),
  answerMessage({shown: t}, sender(7, {id: "other@test"})),
  await answerMessage({openNow: "made-up"}, sender(7)),
  await answerMessage({showInFirefox: "made-up"}, sender(7)),
].map((v) => v === undefined ? "ignored" : v);
result.shown = await answerMessage({shown: t}, sender(7));
result.open = [await answerMessage({openNow: t}, sender(7)), await answerMessage({openNow: t}, sender(7))];
result.firefox = [await answerMessage({showInFirefox: t}, sender(7)),
                  await answerMessage({showInFirefox: t}, sender(7))];
result.letThrough = shownInFirefox.has("https://a.org/x.pdf");
result.opened = opened;
result.asked = asked;
out(result);
""", wait=5)
    assert found["query"] == ["token"] and not found["leaked"]
    assert found["others"] == ["ignored", "ignored", None, "ignored", None, None]
    assert found["shown"] == {"url": "https://a.org/x.pdf", "by": "wait", "seconds": 5}
    assert found["open"] == ["window", None]  # (once only)
    assert found["firefox"] == ["https://a.org/x.pdf", None] and found["letThrough"]
    assert found["opened"] == [["https://a.org/x.pdf", False]] and found["asked"] == []


def test_private_tab_stays_private(tmp_path):
    """A token made for a private tab opens its PDF as a private one (Firefox downloads it, in that window)."""
    found = run(tmp_path, PDF + """
const t = new URL(openedPage("https://a.org/x.pdf", "wait", 3, 4, true)).searchParams.get("token");
out(await answerMessage({openNow: t}, sender(4)) && opened);
""")
    assert found == [["https://a.org/x.pdf", True]]


def test_hand_offs_per_tab_and_minute(tmp_path):
    """With "Open every PDF", a tab hands off three PDFs a minute at most; the rest Firefox shows."""
    found = run(tmp_path, PDF + """
const answers = [];
for (let i = 0; i < 5; i++) {
  answers.push(Boolean((await watch(details(9, `https://a.org/${i}.pdf`))).redirectUrl));
}
answers.push(Boolean((await watch(details(10))).redirectUrl));  // (another tab has its own count)
// A minute later the tab may again
const now = Date.now;
Date.now = () => now() + 61000;
answers.push(Boolean((await watch(details(9, "https://a.org/later.pdf"))).redirectUrl));
out({answers, asked: asked.length});
""")
    assert found["answers"] == [True, True, True, False, False, True, True]
    assert found["asked"] == 5


def test_opened_page_does_nothing_framed():
    """opened.js stops at once inside a frame, and asks the background by token, never with an address."""
    script = (FIREFOX / "opened.js").read_text()
    assert "window.top !== window" in script and 'get("url")' not in script
    assert "{openNow: token}" in script and "{showInFirefox: token}" in script
