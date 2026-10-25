// The Madani | Indo-Pak switch: which edition of the Arabic is shown. One of
// two, so pressing one releases the other. A surah's page has it among its
// switches, an ayah's page beside the Arabic; both keep the Script setting
// (settings.ts), so every switch on the page and in other tabs agrees.

import { get, set, setting } from "./settings"

export function scriptSwitch(): { element: HTMLElement; remove: () => void } {
  const element = document.createElement("div")
  element.className = "sp-show sp-script"
  element.setAttribute("role", "group")
  element.setAttribute("aria-label", "Script of the Arabic")
  element.innerHTML = setting("script")
    .options.map(
      (option) =>
        `<button type="button" data-script-choice="${option.value}">${option.label}</button>`,
    )
    .join("")

  function sync() {
    const [chosen] = get("script")
    for (const button of element.querySelectorAll<HTMLButtonElement>("button")) {
      button.setAttribute("aria-pressed", String(button.dataset.scriptChoice === chosen))
    }
  }

  const onClick = (event: Event) => {
    const button = (event.target as HTMLElement).closest<HTMLButtonElement>("button")
    if (button?.dataset.scriptChoice) set("script", [button.dataset.scriptChoice])
  }

  const onSetting = (event: Event) => {
    if ((event as CustomEvent<{ key: string }>).detail.key === "script") sync()
  }

  element.addEventListener("click", onClick)
  document.addEventListener("settingchange", onSetting)
  sync()

  return {
    element,
    remove() {
      element.removeEventListener("click", onClick)
      document.removeEventListener("settingchange", onSetting)
      element.remove()
    },
  }
}
