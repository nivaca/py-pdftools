// En lugar del PDF, que se quedó py-pdftools: lo dice, y vuelve sola a la página de antes (o cierra la pestaña, si
// se abrió solo para el PDF), salvo que se pida verlo en Firefox.
"use strict";

const query = new URLSearchParams(location.search);
const url = query.get("url") || "";
const _ = (key) => browser.i18n.getMessage(key);

document.title = _("openedTitle");
document.getElementById("said").textContent = _(query.get("by") === "firefox" ? "openedByFirefox" : "openedByWindow");
document.getElementById("address").textContent = url;

async function leave() {
  if (history.length > 1) {
    history.back();
  } else {
    const tab = await browser.tabs.getCurrent();
    browser.tabs.remove(tab.id);
  }
}

const timer = setTimeout(leave, 2500);
document.getElementById("back").addEventListener("click", () => { clearTimeout(timer); leave(); });

// Solo con http o https: la dirección viene de la consulta de esta página
document.getElementById("firefox").addEventListener("click", async () => {
  clearTimeout(timer);
  if (/^https?:/i.test(url)) {
    await browser.runtime.sendMessage({showInFirefox: url});
    location.replace(url);
  }
});
