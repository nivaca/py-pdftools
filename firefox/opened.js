// En lugar del PDF, que se quedó py-pdftools: lo dice, y vuelve sola a la página de antes (o cierra la pestaña, si
// se abrió solo para el PDF), salvo que se pida verlo en Firefox. Con espera (by=wait, la opción de los segundos),
// primero cuenta hacia atrás: al final, o con «Abrir ya», el script de fondo se lo da a py-pdftools.
"use strict";

const query = new URLSearchParams(location.search);
const url = query.get("url") || "";
const _ = (key, ...args) => browser.i18n.getMessage(key, args);
const said = document.getElementById("said");
const now = document.getElementById("now");
const heading = document.getElementById("title");

document.getElementById("address").textContent = url;

async function leave() {
  if (history.length > 1) {
    history.back();
  } else {
    const tab = await browser.tabs.getCurrent();
    browser.tabs.remove(tab.id);
  }
}

let timer = null;
let counting = null;

// Abierto (o pedido): se dice quién lo baja, y la pestaña vuelve en un momento
function opened(by) {
  document.title = heading.textContent = _("openedTitle");
  said.textContent = _(by === "firefox" ? "openedByFirefox" : "openedByWindow");
  now.hidden = true;
  timer = setTimeout(leave, 2500);
}

// La espera acabada: py-pdftools lo pide al script de fondo; si no pudo, la pestaña se queda (Firefox lo avisó)
async function openNow() {
  clearInterval(counting);
  counting = null;
  now.disabled = true;
  said.textContent = _("opening");  // (un sitio con sesión: Firefox lo baja antes, y puede tardar)
  const by = await browser.runtime.sendMessage({openNow: url}).catch(() => null);
  if (by) {
    opened(by);
  } else {
    said.textContent = _("failed");
    now.hidden = true;
  }
}

const seconds = Number(query.get("seconds")) || 0;
if (query.get("by") === "wait" && seconds > 0 && /^https?:/i.test(url)) {
  let left = seconds;
  document.title = heading.textContent = _("waitingTitle");
  now.hidden = false;
  const show = () => { said.textContent = _("waiting", String(left)); };
  show();
  counting = setInterval(() => {
    left -= 1;
    if (left <= 0) {
      openNow();
    } else {
      show();
    }
  }, 1000);
} else {
  opened(query.get("by"));
}

now.addEventListener("click", openNow);
// (volver, durante la espera, es no abrirlo en ninguno de los dos)
document.getElementById("back").addEventListener("click", () => {
  clearTimeout(timer);
  clearInterval(counting);
  leave();
});

// Solo con http o https: la dirección viene de la consulta de esta página
document.getElementById("firefox").addEventListener("click", async () => {
  clearTimeout(timer);
  clearInterval(counting);
  if (/^https?:/i.test(url)) {
    await browser.runtime.sendMessage({showInFirefox: url});
    location.replace(url);
  }
});
