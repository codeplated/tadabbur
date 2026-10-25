// What a reader can choose beside the text, in one table: the page applies it
// before it is first painted (settings.inline.ts), and every switch for it (the
// surah page's Show and Script switches, the ayah page's Script switch) reads
// and writes the same entry, so they always agree. The theme is the darkmode
// plugin's own.
//
// Choices are kept in this browser, each under its own key.

export type Choice = { value: string; label: string }

export type Setting = {
  key: string
  // one: a choice of one; many: any of them
  kind: "one" | "many"
  options: Choice[]
  storage: string
  // Nothing stored: what the reader sees. Never written back.
  fallback: () => string[]
  // For "many": of these, one always stays on.
  keepOne?: string[]
  // What a choice changes on <html>, run before the first paint and on every
  // change. A setting that only a page's own script reads has none.
  apply?: (values: string[]) => void
}

const SOUTH_ASIA_ZONES = ["Asia/Karachi", "Asia/Kolkata", "Asia/Calcutta", "Asia/Dhaka"]
const SOUTH_ASIA_LANGUAGES = ["ur", "hi", "bn"]
const SOUTH_ASIA_REGIONS = ["PK", "IN", "BD"]

function southAsian(): boolean {
  try {
    if (SOUTH_ASIA_ZONES.includes(Intl.DateTimeFormat().resolvedOptions().timeZone)) return true
  } catch {}
  return (navigator.languages ?? [navigator.language]).some((tag) => {
    const [language, ...rest] = tag.split("-")
    return (
      SOUTH_ASIA_LANGUAGES.includes(language.toLowerCase()) ||
      rest.some((part) => SOUTH_ASIA_REGIONS.includes(part.toUpperCase()))
    )
  })
}

export const SETTINGS: Setting[] = [
  {
    key: "script",
    kind: "one",
    options: [
      { value: "madani", label: "Madani" },
      { value: "indopak", label: "Indo-Pak" },
    ],
    storage: "tadabbur:mushaf",
    // Where Indo-Pak mushafs are what readers learned from: Pakistan, India and
    // Bangladesh, by the device's time zone, then by its languages. A guess,
    // never stored; the reader's choice replaces it.
    fallback: () => [southAsian() ? "indopak" : "madani"],
    apply: ([value]) => document.documentElement.setAttribute("data-mushaf", value),
  },
  {
    key: "show",
    kind: "many",
    options: [
      { value: "ar", label: "Arabic" },
      { value: "en", label: "English" },
      { value: "ur", label: "Urdu" },
      { value: "themes", label: "Themes" },
    ],
    storage: "tadabbur:surah-show",
    fallback: () => ["ar", "en", "ur", "themes"],
    // A surah with no text is a column of numbers.
    keepOne: ["ar", "en", "ur"],
  },
]

export function setting(key: string): Setting {
  return SETTINGS.find((entry) => entry.key === key)!
}

// Storage can be refused (private browsing); the page then forgets.
function stored(entry: Setting): string[] | null {
  let saved: string | null = null
  try {
    saved = localStorage.getItem(entry.storage)
  } catch {}
  if (saved === null) return null
  const values = saved.split(",").filter((value) => entry.options.some((o) => o.value === value))
  if (entry.kind === "one") return values.length === 1 ? values : null
  return values
}

export function get(key: string): string[] {
  const entry = setting(key)
  const values = stored(entry) ?? entry.fallback()
  if (entry.keepOne && !values.some((value) => entry.keepOne!.includes(value))) {
    values.push(entry.keepOne[0])
  }
  return values
}

export function set(key: string, values: string[]) {
  const entry = setting(key)
  try {
    localStorage.setItem(entry.storage, values.join(","))
  } catch {}
  const now = get(key)
  entry.apply?.(now)
  document.dispatchEvent(new CustomEvent("settingchange", { detail: { key, values: now } }))
}

export function applyAll() {
  for (const entry of SETTINGS) entry.apply?.(get(entry.key))
}
