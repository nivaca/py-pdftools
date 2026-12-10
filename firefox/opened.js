// En lugar del PDF, que se quedó py-pdftools: lo dice, y vuelve sola a la página de antes (o cierra la pestaña, si
// se abrió solo para el PDF), salvo que se pida verlo en Firefox. Con espera (by=wait, la opción de los segundos),
// primero cuenta hacia atrás: al final, o con «Abrir ya», el script de fondo se lo da a py-pdftools.
// La consulta trae solo una ficha (token): la dirección, quién lo baja y los segundos los guarda el script de fondo.
"use strict";

const _ = (key, ...args) => browser.i18n.getMessage(key, args);

async function main() {
  // Dentro de otra página (un marco), no hace nada
  if (window.top !== window) {
    return;
  }
  const token = new URLSearchParams(location.search).get("token") || "";
  const said = document.getElementById("said");
  const now = document.getElementById("now");
  const firefox = document.getElementById("firefox");
  const heading = document.getElementById("title");
  const shown = await browser.runtime.sendMessage({shown: token}).catch(() => null);

  async function leave() {
    if (history.length > 1) {
      history.back();
    } else {
      const tab = await browser.tabs.getCurrent();
      browser.tabs.remove(tab.id);
    }
  }

  // (no token, or an old one: nothing to open nor to show)
  if (!shown || typeof shown.url !== "string") {
    said.textContent = _("expired");
    firefox.hidden = true;
    document.getElementById("back").addEventListener("click", leave);
    return;
  }
  const url = shown.url;
  document.getElementById("address").textContent = url;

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
    const by = await browser.runtime.sendMessage({openNow: token}).catch(() => null);
    if (by) {
      opened(by);
    } else {
      said.textContent = _("failed");
      now.hidden = true;
    }
  }

  const seconds = Number(shown.seconds) || 0;
  if (shown.by === "wait" && seconds > 0) {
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
    opened(shown.by);
  }

  now.addEventListener("click", openNow);
  // (volver, durante la espera, es no abrirlo en ninguno de los dos)
  document.getElementById("back").addEventListener("click", () => {
    clearTimeout(timer);
    clearInterval(counting);
    leave();
  });

  // The background gives the address back (http or https only) and lets it through once
  firefox.addEventListener("click", async () => {
    clearTimeout(timer);
    clearInterval(counting);
    const address = await browser.runtime.sendMessage({showInFirefox: token}).catch(() => null);
    if (typeof address === "string" && /^https?:/i.test(address)) {
      location.replace(address);
    }
  });
}

main();
