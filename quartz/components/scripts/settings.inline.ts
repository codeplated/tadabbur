// Runs in <head>, before the page is painted, so it never shows a theme (or
// anything else a setting changes on <html>) and then swaps it.

import { applyAll, get, isChosen, SETTINGS } from "./settings"

applyAll()

// While the theme is Auto, it follows the system as the system changes.
window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
  if (!isChosen("theme")) applyAll()
})

// Another tab changed a setting: this one follows.
window.addEventListener("storage", () => {
  applyAll()
  for (const { key } of SETTINGS) {
    document.dispatchEvent(new CustomEvent("settingchange", { detail: { key, values: get(key) } }))
  }
})
