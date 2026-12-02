// La opción «Abrir todos los PDF en py-pdftools» es tener los permisos opcionales: marcarla los pide (Firefox
// pregunta), desmarcarla los devuelve. El script de fondo se entera por permissions.onAdded y onRemoved.
// La lista de sitios que se dejan a Firefox va a storage.local; el script de fondo la lee al cambiar.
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
