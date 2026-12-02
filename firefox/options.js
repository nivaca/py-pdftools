// La opción «Abrir todos los PDF en py-pdftools» es tener los permisos opcionales: marcarla los pide (Firefox
// pregunta), desmarcarla los devuelve. El script de fondo se entera por permissions.onAdded y onRemoved.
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
