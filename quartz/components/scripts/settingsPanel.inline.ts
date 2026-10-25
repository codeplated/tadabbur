// The Settings panel (Settings.tsx): drawn from the table in settings.ts, a
// group of radios or checkboxes per setting, under a heading per group. A
// change takes effect at once and is kept for every page. The panel is a
// modal <dialog>, so focus stays in it, Escape closes it and focus goes back
// to the button. On a phone it rises over the thumb bar as a sheet; anywhere
// wider it opens under the button.

import { get, set, setting, SETTINGS } from "./settings"

const PHONE = "(max-width: 800px)"

function field(key: string): string {
  const entry = setting(key)
  const type = entry.kind === "one" ? "radio" : "checkbox"
  const options = entry.options
    .map(
      (option) =>
        `<label><input type="${type}" name="${entry.key}" value="${option.value}" />` +
        `<span>${option.label}</span></label>`,
    )
    .join("")
  return (
    `<fieldset data-key="${entry.key}"><legend>${entry.label}</legend>` +
    `<div class="settings-options">${options}</div></fieldset>`
  )
}

function render(form: HTMLElement) {
  const groups = [...new Set(SETTINGS.map((entry) => entry.group))]
  form.innerHTML = groups
    .map(
      (group) =>
        `<section><h3>${group}</h3>` +
        SETTINGS.filter((entry) => entry.group === group)
          .map((entry) => field(entry.key))
          .join("") +
        `</section>`,
    )
    .join("")
}

// The inputs show what is in force, and the last of a keepOne set cannot be
// switched off.
function sync(form: HTMLElement) {
  for (const fieldset of form.querySelectorAll<HTMLFieldSetElement>("fieldset[data-key]")) {
    const entry = setting(fieldset.dataset.key!)
    const values = get(entry.key)
    const kept = values.filter((value) => entry.keepOne?.includes(value))
    for (const input of fieldset.querySelectorAll<HTMLInputElement>("input")) {
      input.checked = values.includes(input.value)
      input.disabled = input.checked && kept.length === 1 && kept[0] === input.value
    }
  }
}

document.addEventListener("nav", () => {
  const button = document.querySelector<HTMLButtonElement>(".settings-btn")
  const dialog = document.querySelector<HTMLDialogElement>("dialog#settings")
  const form = dialog?.querySelector<HTMLFormElement>(".settings-form")
  if (!button || !dialog || !form) return
  // Without this script the button would do nothing, so it starts hidden.
  button.hidden = false
  if (!form.hasChildNodes()) render(form)

  // Under the button, kept on the screen.
  function place() {
    if (window.matchMedia(PHONE).matches) {
      for (const property of ["top", "left", "max-height"]) dialog!.style.removeProperty(property)
      return
    }
    const rect = button!.getBoundingClientRect()
    const width = dialog!.offsetWidth
    const left = Math.max(16, Math.min(rect.right - width, window.innerWidth - width - 16))
    dialog!.style.top = `${rect.bottom + 8}px`
    dialog!.style.left = `${left}px`
    dialog!.style.maxHeight = `calc(100dvh - ${rect.bottom + 24}px)`
  }

  const open = () => {
    sync(form)
    dialog.showModal()
    button.setAttribute("aria-expanded", "true")
    place()
  }
  const onClose = () => button.setAttribute("aria-expanded", "false")
  // A click on the backdrop lands on the dialog itself, outside its content.
  const onBackdrop = (event: MouseEvent) => {
    if (event.target === dialog) dialog.close()
  }
  const onCloseButton = (event: Event) => {
    if ((event.target as HTMLElement).closest(".settings-close")) dialog.close()
  }
  const onChange = (event: Event) => {
    const input = event.target as HTMLInputElement
    const fieldset = input.closest<HTMLFieldSetElement>("fieldset[data-key]")
    if (!fieldset) return
    const values = [...fieldset.querySelectorAll<HTMLInputElement>("input:checked")].map(
      (checked) => checked.value,
    )
    set(fieldset.dataset.key!, values)
  }
  const onSetting = () => sync(form)
  const onResize = () => {
    if (dialog.open) place()
  }

  button.addEventListener("click", open)
  dialog.addEventListener("close", onClose)
  dialog.addEventListener("click", onBackdrop)
  dialog.addEventListener("click", onCloseButton)
  form.addEventListener("change", onChange)
  document.addEventListener("settingchange", onSetting)
  window.addEventListener("resize", onResize)

  window.addCleanup(() => {
    button.removeEventListener("click", open)
    dialog.removeEventListener("close", onClose)
    dialog.removeEventListener("click", onBackdrop)
    dialog.removeEventListener("click", onCloseButton)
    form.removeEventListener("change", onChange)
    document.removeEventListener("settingchange", onSetting)
    window.removeEventListener("resize", onResize)
    if (dialog.open) dialog.close()
  })
})
