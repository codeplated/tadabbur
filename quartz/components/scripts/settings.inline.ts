// Runs in <head>, before the page is painted, so it never shows one edition of
// the Arabic (or anything else a setting changes on <html>) and then swaps it.

import { applyAll, get, SETTINGS } from "./settings"

applyAll()

// Another tab changed a setting: this one follows.
window.addEventListener("storage", () => {
  applyAll()
  for (const { key } of SETTINGS) {
    document.dispatchEvent(new CustomEvent("settingchange", { detail: { key, values: get(key) } }))
  }
})
