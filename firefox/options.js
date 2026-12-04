// La opción «Abrir todos los PDF en py-pdftools» es tener los permisos opcionales: marcarla los pide (Firefox
// pregunta), desmarcarla los devuelve. El script de fondo se entera por permissions.onAdded y onRemoved.
// La lista de sitios que se dejan a Firefox y los segundos de espera van a storage.local; el script de fondo
// los lee al cambiar.
"use strict";

const NEEDED = {permissions: ["webRequest", "webRequestBlocking"], origins: ["<all_urls>"]};
const box = document.getElementById("every");

browser.permissions.contains(NEEDED).then((granted) => { box.checked = granted; });

box.addEventListener("change", async () => {
  // (request must come first in the click's handler, or Firefox refuses it)
  if (box.checked) {
    box.checked = await browser.permissions.request(NEEDED);
  } else {
    await browser.permissions.remove(NEEDED);
  }
});

// Sites left to Firefox: saved as typed, a moment after the last key, and when leaving the box
const list = document.getElementById("list");
let pending = null;

browser.storage.local.get({leftToFirefox: ""}).then((saved) => { list.value = saved.leftToFirefox; });

function save() {
  clearTimeout(pending);
  pending = null;
  return browser.storage.local.set({leftToFirefox: list.value});
}

list.addEventListener("input", () => {
  clearTimeout(pending);
  pending = setTimeout(save, 400);
});
list.addEventListener("change", save);

// Seconds of waiting before a PDF goes to py-pdftools: whole, from 0 to 60, kept as typed
const wait = document.getElementById("wait");

browser.storage.local.get({wait: 0}).then((saved) => { wait.value = String(saved.wait || 0); });

wait.addEventListener("change", () => {
  const seconds = Math.min(Math.max(Math.round(Number(wait.value)) || 0, 0), 60);
  wait.value = String(seconds);
  browser.storage.local.set({wait: seconds});
});
