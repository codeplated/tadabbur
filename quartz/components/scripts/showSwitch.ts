// The Show switches: Arabic, English, Urdu and, on a surah's page, Themes. They
// keep the Show setting (settings.ts), so a language hidden on a surah's page is
// hidden on a word's page too, and the other way round. What is hidden is a
// class on the article (sp-no-ar); custom.scss does the hiding.

import { get, set, setting } from "./settings"

const SHOW = setting("show")

export function showSwitch(
  article: HTMLElement,
  // Which of the setting's parts this page has.
  parts = SHOW.options.map((option) => option.value),
): { element: HTMLElement; remove: () => void } {
  const isText = (part: string) => SHOW.keepOne!.includes(part)
  let shown = new Set(get("show"))

  const element = document.createElement("div")
  element.className = "sp-show"
  element.setAttribute("role", "group")
  element.setAttribute("aria-label", "Show in the text")
  const buttons = SHOW.options
    .filter((option) => parts.includes(option.value))
    .map((option) => {
      const button = document.createElement("button")
      button.type = "button"
      button.dataset.part = option.value
      button.textContent = option.label
      return button
    })
  element.append(...buttons)

  // get() keeps one language on: a page with no text is a column of numbers.
  function apply() {
    const languages = [...shown].filter(isText).length
    for (const button of buttons) {
      const part = button.dataset.part!
      const on = shown.has(part)
      article.classList.toggle(`sp-no-${part}`, !on)
      button.setAttribute("aria-pressed", String(on))
      // The last language left cannot be switched off.
      button.disabled = on && isText(part) && languages === 1
    }
  }

  const onClick = (event: Event) => {
    const button = (event.target as HTMLElement).closest<HTMLButtonElement>("button[data-part]")
    if (!button || button.disabled) return
    const part = button.dataset.part!
    const next = new Set(shown)
    if (next.has(part)) next.delete(part)
    else next.add(part)
    set("show", [...next])
  }

  // A change here, on another page or in another tab.
  const onSetting = (event: Event) => {
    const { key, values } = (event as CustomEvent<{ key: string; values: string[] }>).detail
    if (key !== "show") return
    shown = new Set(values)
    apply()
  }

  element.addEventListener("click", onClick)
  document.addEventListener("settingchange", onSetting)
  apply()

  return {
    element,
    remove() {
      element.removeEventListener("click", onClick)
      document.removeEventListener("settingchange", onSetting)
    },
  }
}
