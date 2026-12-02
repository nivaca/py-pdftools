// Los textos de las páginas: cada elemento con data-i18n recibe el mensaje de ese nombre (_locales/)
"use strict";

for (const element of document.querySelectorAll("[data-i18n]")) {
  element.textContent = browser.i18n.getMessage(element.dataset.i18n);
}
document.documentElement.lang = browser.i18n.getUILanguage();
