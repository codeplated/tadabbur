// Which edition of the Arabic is shown, Madani or Indo-Pak, said in one line
// under the text, as the recitation names its reciter: "Madani script · Switch
// to Indo-Pak". A reader chooses once and rarely again, so it is a caption with
// one small button in it, not a switch that takes a row (owner, 2026-10-25).
// A surah's page has it over the surah's first ayah, an ayah's page under the
// Arabic; both keep the Script setting (settings.ts), so every one on the page
// and in other tabs agrees.

import { get, set, setting } from "./settings"

export function scriptSwitch(): { element: HTMLElement; remove: () => void } {
  const { options } = setting("script")
  const element = document.createElement("p")
  element.className = "script-note"
  const now = document.createElement("span")
  // Said when it changes: the button the reader pressed changes its words.
  now.setAttribute("aria-live", "polite")
  const button = document.createElement("button")
  button.type = "button"
  element.append(now, " · ", button)

  // The one after the chosen, so with two the button offers the other.
  function next() {
    const [chosen] = get("script")
    const at = options.findIndex((option) => option.value === chosen)
    return { chosen: options[Math.max(at, 0)], other: options[(at + 1) % options.length] }
  }

  function sync() {
    const { chosen, other } = next()
    now.textContent = `${chosen.label} script`
    button.textContent = `Switch to ${other.label}`
    button.dataset.scriptChoice = other.value
  }

  const onClick = () => set("script", [next().other.value])

  const onSetting = (event: Event) => {
    if ((event as CustomEvent<{ key: string }>).detail.key === "script") sync()
  }

  button.addEventListener("click", onClick)
  document.addEventListener("settingchange", onSetting)
  sync()

  return {
    element,
    remove() {
      button.removeEventListener("click", onClick)
      document.removeEventListener("settingchange", onSetting)
      element.remove()
    },
  }
}
