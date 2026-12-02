// «Abrir en py-pdftools»: la dirección del PDF de un enlace, o del de la pestaña, va por la mensajería nativa al
// puente de py-pdftools (py_pdftools/core/bridge.py). Si el sitio da el PDF a cualquiera, lo baja la ventana de
// py-pdftools, con su avance; si no (pide iniciar sesión), lo baja Firefox, con las cookies del sitio, y la ruta
// del archivo va al puente, que lo comprueba y lo abre.
// Con la opción «Abrir todos los PDF en py-pdftools» (options.html, que pide los permisos opcionales), lo mismo
// para cada PDF que una pestaña va a mostrar: se ve por las cabeceras de la respuesta, antes de que llegue el PDF.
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
// (el vigilante de los PDF ya preguntó), y entonces no se avisa: la página «Abierto» lo dice.
async function openUrl(url, incognito, answer) {
  try {
    if (!url) {
      return;
    }
    const address = new URL(url);
    if (address.protocol === "file:") {
      await send(decodeURIComponent(address.pathname));
      return;
    }
    if (address.protocol !== "http:" && address.protocol !== "https:") {
      return;
    }
    // First py-pdftools itself (its window shows the download); Firefox only if the site needs the browser
    if (!incognito && !answer) {
      answer = await ask({url});
      if (answer.ok) {
        return;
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
  } catch (error) {
    notify(error.message || String(error));
  }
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

function openedPage(url, by) {
  return browser.runtime.getURL("opened.html") + "?" + new URLSearchParams({url, by}).toString();
}

// Una pestaña va a mostrar una respuesta: si es un PDF, se lo queda py-pdftools
async function watch(details) {
  if (details.method !== "GET" || details.incognito || details.statusCode !== 200 || !isPdf(details)) {
    return {};
  }
  if (shownInFirefox.delete(details.url)) {
    return {};
  }
  let answer;
  try {
    answer = await ask({url: details.url});
  } catch (error) {
    return {};  // (py-pdftools not installed: Firefox shows it, as without the extension)
  }
  if (answer.ok) {
    return {redirectUrl: openedPage(details.url, "window")};
  }
  if (!answer.fallback) {
    return {};
  }
  // (pide iniciar sesión: lo baja Firefox, con la sesión, y se lo da a py-pdftools)
  openUrl(details.url, false, answer);
  return {redirectUrl: openedPage(details.url, "firefox")};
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

// From opened.html: show this address in Firefox once
browser.runtime.onMessage.addListener((message) => {
  if (message && typeof message.showInFirefox === "string") {
    shownInFirefox.add(message.showInFirefox);
    return Promise.resolve(true);
  }
  return undefined;
});
