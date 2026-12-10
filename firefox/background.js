// «Abrir en py-pdftools»: la dirección del PDF de un enlace, o del de la pestaña, va por la mensajería nativa al
// puente de py-pdftools (py_pdftools/core/bridge.py). Si el sitio da el PDF a cualquiera, lo baja la ventana de
// py-pdftools, con su avance; si no (pide iniciar sesión), lo baja Firefox, con las cookies del sitio, y la ruta
// del archivo va al puente, que lo comprueba y lo abre.
// Con la opción «Abrir todos los PDF en py-pdftools» (options.html, que pide los permisos opcionales), lo mismo
// para cada PDF que una pestaña va a mostrar: se ve por las cabeceras de la respuesta, antes de que llegue el PDF.
// Los sitios de su lista («*microsoft*», «example.org») quedan para Firefox. Con unos segundos de espera (la otra
// opción), la pestaña cuenta hacia atrás antes de dárselo a py-pdftools, y se puede dejar a Firefox.
"use strict";

const HOST = "py_pdftools";
const _ = (key, ...args) => browser.i18n.getMessage(key, args);

// The menu item is kept by Firefox; made again when the extension is installed or updated.
browser.runtime.onInstalled.addListener(() => {
  browser.menus.create({id: "open-link", title: _("openLink"), contexts: ["link"]});
});

browser.menus.onClicked.addListener((info, tab) => {
  if (info.menuItemId === "open-link") {
    openUrl(info.linkUrl, tab && tab.incognito);
  }
});

// El botón: el PDF que muestra la pestaña (el visor de Firefox la deja con la dirección del PDF)
browser.action.onClicked.addListener((tab) => openUrl(tab.url, tab.incognito));

function notify(text) {
  browser.notifications.create({type: "basic", iconUrl: "icons/py-pdftools-96.png", title: _("name"),
                                message: text});
}

// Un archivo local va tal cual; lo demás, bajado primero. ANSWER: lo que el puente ya respondió por esta dirección
// (el vigilante de los PDF ya preguntó), y entonces no se avisa: la página «Abierto» lo dice. Devuelve quién lo
// bajó ("window", "firefox"), o null si no se abrió (y se avisó por qué).
async function openUrl(url, incognito, answer) {
  try {
    if (!url) {
      return null;
    }
    const address = new URL(url);
    if (address.protocol === "file:") {
      await send(localPath(address));
      return "window";
    }
    if (address.protocol !== "http:" && address.protocol !== "https:") {
      return null;
    }
    // First py-pdftools itself (its window shows the download); Firefox only if the site needs the browser
    if (!incognito && !answer) {
      answer = await ask({url});
      if (answer.ok) {
        return "window";
      }
      if (!answer.fallback) {
        throw new Error(_("failed") + ": " + (answer.error || "?"));
      }
      // (Firefox la baja: se dice por qué, para que no parezca un fallo)
      notify(_(answer.reason === "unreachable" ? "byFirefoxUnreachable" : "byFirefoxLogin"));
    }
    const id = await browser.downloads.download({url, saveAs: false, conflictAction: "uniquify",
                                                 incognito: Boolean(incognito)});
    const item = await finished(id);
    try {
      await send(item.filename);
    } catch (error) {
      // (no era un PDF, o ClamAV no lo dejó: lo bajado no se queda en Descargas)
      if (error.fromBridge) {
        await browser.downloads.removeFile(id).catch(() => {});
        await browser.downloads.erase({id}).catch(() => {});
      }
      throw error;
    }
    return "firefox";
  } catch (error) {
    notify(error.message || String(error));
    return null;
  }
}

// La ruta de una dirección file:, solo si es de este equipo (file://servidor/... no se toma por un archivo local)
function localPath(address) {
  if (address.host && address.host.toLowerCase() !== "localhost") {
    throw new Error(_("notLocal", address.host));
  }
  const path = decodeURIComponent(address.pathname);
  // (on Windows the path comes as /C:/x.pdf: without the first slash)
  return /^\/[A-Za-z]:(\/|$)/.test(path) ? path.slice(1) : path;
}

// The download, once complete (or the reason it stopped)
function finished(id) {
  return new Promise((resolve, reject) => {
    async function check() {
      const [item] = await browser.downloads.search({id});
      if (!item) {
        stop();
        reject(new Error(_("downloadFailed", "?")));
      } else if (item.state === "complete") {
        stop();
        resolve(item);
      } else if (item.state === "interrupted") {
        stop();
        reject(new Error(_("downloadFailed", item.error || "?")));
      }
    }
    function changed(delta) {
      if (delta.id === id && delta.state) {
        check();
      }
    }
    function stop() {
      browser.downloads.onChanged.removeListener(changed);
    }
    browser.downloads.onChanged.addListener(changed);
    check();  // (it may have finished before the listener was there)
  });
}

// Un mensaje al puente, y su respuesta ({ok}, o {ok: false, error} o {ok: false, fallback})
async function ask(message) {
  try {
    return (await browser.runtime.sendNativeMessage(HOST, message)) || {ok: false, error: "?"};
  } catch (error) {
    throw new Error(_("noBridge"));
  }
}

// La ruta al puente; su respuesta dice si se abrió
async function send(path) {
  const answer = await ask({open: path});
  if (!answer.ok) {
    const error = new Error(_("failed") + ": " + ((answer && answer.error) || "?"));
    error.fromBridge = true;
    throw error;
  }
}

// --- Todos los PDF (la opción) ---

const NEEDED = {permissions: ["webRequest", "webRequestBlocking"], origins: ["<all_urls>"]};
// Addresses to show in Firefox once ("Show it in Firefox instead" on the page opened.html)
const shownInFirefox = new Set();
let watching = false;

// Content-Type, or a file named .pdf sent as anything binary
function isPdf(details) {
  const header = (name) => {
    const found = (details.responseHeaders || []).find((h) => h.name.toLowerCase() === name);
    return found ? (found.value || "") : "";
  };
  const kind = header("content-type").split(";")[0].trim().toLowerCase();
  if (kind === "application/pdf" || kind === "application/x-pdf") {
    return true;
  }
  if (!["", "application/octet-stream", "binary/octet-stream", "application/download",
        "application/force-download", "application/x-download"].includes(kind)) {
    return false;
  }
  // (el nombre: el de Content-Disposition, o el final de la dirección)
  const disposition = header("content-disposition").toLowerCase();
  const named = /filename\*?=[^;]*\.pdf["']?\s*(;|$)/.test(disposition);
  return named || new URL(details.url).pathname.toLowerCase().endsWith(".pdf");
}

// Los sitios que la opción deja a Firefox (options.html los guarda, uno por línea, en storage.local)
let leftToFirefox = "";

// One entry: a whole address is cut down to its host; * stands for any part of a name
function sitePattern(entry) {
  let text = entry.trim().toLowerCase();
  if (!text || text.startsWith("#")) {
    return null;
  }
  text = text.replace(/^[a-z][a-z0-9+.-]*:\/\//, "").split(/[\/?#]/)[0].replace(/:\d*$/, "");
  if (!text) {
    return null;
  }
  const escaped = text.replace(/[.+?^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*");
  // (sin comodines, el dominio y sus subdominios: «example.org» vale también para «www.example.org»)
  return new RegExp(text.includes("*") ? `^${escaped}$` : `^(.+\\.)?${escaped}$`);
}

// Is this address on one of the sites of the list (the text of the setting, as saved)?
function isLeftToFirefox(url, list) {
  let host;
  try {
    host = new URL(url).hostname.toLowerCase();
  } catch (error) {
    return false;
  }
  return String(list || "").split("\n").map(sitePattern).some((pattern) => pattern && pattern.test(host));
}

async function readList() {
  try {
    leftToFirefox = (await browser.storage.local.get({leftToFirefox: ""})).leftToFirefox || "";
  } catch (error) {
    leftToFirefox = "";  // (nothing saved can be read: no site is left out)
  }
}

// (la primera lectura: el vigilante la espera, que Firefox puede despertar este script por un PDF)
const listRead = readList();
browser.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && changes.leftToFirefox) {
    leftToFirefox = changes.leftToFirefox.newValue || "";
  }
});

// La página opened.html recibe solo una ficha al azar: la dirección y lo demás se quedan aquí, y un sitio que
// la abra con una consulta suya no consigue nada (es una página accesible desde la web).
const TOKEN_LIFE = 5 * 60 * 1000;  // (ms; then the page can no longer use it)
const tokens = new Map();

function newToken(record) {
  const now = Date.now();
  for (const [key, old] of tokens) {
    if (old.until < now) {
      tokens.delete(key);
    }
  }
  const token = crypto.randomUUID();
  tokens.set(token, {...record, until: now + TOKEN_LIFE});
  return token;
}

// The record of TOKEN, if it is still good and is asked for by its own tab; TAKE uses it up
function tokenRecord(token, tab, take) {
  const record = typeof token === "string" ? tokens.get(token) : undefined;
  if (!record || record.until < Date.now() || (record.tabId >= 0 && (!tab || tab.id !== record.tabId))) {
    return null;
  }
  if (take) {
    tokens.delete(token);
  }
  return record;
}

// TAB_ID: la pestaña que lo muestra (solo ella puede usar la ficha); INCOGNITO, si es de una ventana privada
function openedPage(url, by, seconds, tabId = -1, incognito = false) {
  const token = newToken({url, by, seconds: seconds || 0, tabId, incognito: Boolean(incognito)});
  return browser.runtime.getURL("opened.html") + "?" + new URLSearchParams({token}).toString();
}

// "Open every PDF": a page can't hand off more than HAND_OFFS PDFs a minute from one tab; the rest Firefox shows
const HAND_OFFS = 3;
const handedOff = new Map();

function mayHandOff(tabId) {
  const now = Date.now();
  for (const [key, times] of handedOff) {
    const recent = times.filter((t) => now - t < 60000);
    if (recent.length) {
      handedOff.set(key, recent);
    } else {
      handedOff.delete(key);
    }
  }
  const times = handedOff.get(tabId) || [];
  if (times.length >= HAND_OFFS) {
    return false;
  }
  handedOff.set(tabId, [...times, now]);
  return true;
}

// La espera antes de abrir (la otra opción): segundos enteros, de 0 (nada) a MAX_WAIT
const MAX_WAIT = 60;

function waitOf(value) {
  const seconds = Math.round(Number(value));
  return Number.isFinite(seconds) ? Math.min(Math.max(seconds, 0), MAX_WAIT) : 0;
}

let wait = 0;

async function readWait() {
  try {
    wait = waitOf((await browser.storage.local.get({wait: 0})).wait);
  } catch (error) {
    wait = 0;
  }
}

const waitRead = readWait();
browser.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && changes.wait) {
    wait = waitOf(changes.wait.newValue);
  }
});

// Una pestaña va a mostrar una respuesta: si es un PDF, se lo queda py-pdftools
async function watch(details) {
  if (details.method !== "GET" || details.incognito || details.statusCode !== 200 || !isPdf(details)) {
    return {};
  }
  if (shownInFirefox.delete(details.url)) {
    return {};
  }
  await listRead;
  // (un sitio de la lista, o una página suya que lo abrió, como las descargas de un espejo: lo muestra Firefox)
  if (isLeftToFirefox(details.url, leftToFirefox) || isLeftToFirefox(details.originUrl, leftToFirefox)) {
    return {};
  }
  // (demasiados seguidos en la pestaña: una página que abre PDF sin parar no llena la pantalla de ventanas)
  if (!mayHandOff(details.tabId)) {
    return {};
  }
  const page = (by, seconds) => ({redirectUrl: openedPage(details.url, by, seconds, details.tabId,
                                                          details.incognito)});
  // Con espera: la página cuenta hacia atrás y luego lo pide (openNow, abajo); aún no se pregunta al puente
  await waitRead;
  if (wait > 0) {
    return page("wait", wait);
  }
  let answer;
  try {
    answer = await ask({url: details.url});
  } catch (error) {
    return {};  // (py-pdftools not installed: Firefox shows it, as without the extension)
  }
  if (answer.ok) {
    return page("window");
  }
  if (!answer.fallback) {
    return {};
  }
  // (pide iniciar sesión: lo baja Firefox, con la sesión, y se lo da a py-pdftools)
  openUrl(details.url, false, answer);
  return page("firefox");
}

// El vigilante, si la opción da los permisos (sin ellos, browser.webRequest no existe)
function arm() {
  if (watching || !browser.webRequest) {
    return watching;
  }
  browser.webRequest.onHeadersReceived.addListener(watch, {urls: ["<all_urls>"], types: ["main_frame"]},
                                                   ["blocking", "responseHeaders"]);
  watching = true;
  return true;
}

arm();  // (at once: Firefox wakes the background script for it)

browser.permissions.onAdded.addListener(async () => {
  if (await browser.permissions.contains(NEEDED) && !arm()) {
    browser.runtime.reload();  // (the API not there yet in this page)
  }
});

browser.permissions.onRemoved.addListener(() => {
  if (watching && browser.webRequest) {
    browser.webRequest.onHeadersReceived.removeListener(watch);
  }
  watching = false;
});

// Solo la página opened.html de la extensión, como pestaña (no dentro de otra página), manda mensajes
function fromOpenedPage(sender) {
  return Boolean(sender && sender.id === browser.runtime.id && sender.frameId === 0 && sender.tab &&
                 typeof sender.url === "string" && sender.url.startsWith(browser.runtime.getURL("opened.html")));
}

// From opened.html, each with the token of its query: what to show (address, by, seconds); show the address in
// Firefox once (the answer is the address to go to); or, the wait over, open it in py-pdftools (the answer says
// who downloads it, or null)
function answerMessage(message, sender) {
  if (!message || !fromOpenedPage(sender)) {
    return undefined;
  }
  if (message.shown !== undefined) {
    const record = tokenRecord(message.shown, sender.tab, false);
    return Promise.resolve(record && {url: record.url, by: record.by, seconds: record.seconds});
  }
  if (message.showInFirefox !== undefined) {
    const record = tokenRecord(message.showInFirefox, sender.tab, true);
    if (record && /^https?:/i.test(record.url)) {
      shownInFirefox.add(record.url);
      return Promise.resolve(record.url);
    }
    return Promise.resolve(null);
  }
  if (message.openNow !== undefined) {
    // (opened once only; the token stays for "Show it in Firefox instead")
    const record = tokenRecord(message.openNow, sender.tab, false);
    if (record && record.by === "wait" && !record.opened && /^https?:/i.test(record.url)) {
      record.opened = true;
      // (la ventana privada sigue siéndolo: Firefox lo baja en ella, sin pasar por la ventana de py-pdftools)
      return openUrl(record.url, record.incognito || Boolean(sender.tab.incognito));
    }
    return Promise.resolve(null);
  }
  return undefined;
}

browser.runtime.onMessage.addListener(answerMessage);
