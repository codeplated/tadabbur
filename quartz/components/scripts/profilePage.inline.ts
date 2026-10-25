// A person's page and a Name's page (`cssclasses: [profile]`): their ayaat as
// a theme's page shows them.
//
// The generator lists the ayaat last, under "Mentioned in Quran" (a person) or
// "Key Ayaat" (a Name): a heading per surah, then each ayah's reference, its
// English and its themes. That much is the page with scripts off. This adds
// what a theme's page has around its ayaat:
//   - on a desktop, a column beside the page that stays in view: the page's
//     sections, then the surahs with how many ayaat each, the one being read
//     marked (it replaces the stock contents, graph and backlinks there);
//   - anywhere narrower, a select of the surahs that stays under the top of
//     the screen while the ayaat are read;
//   - a click anywhere on an ayah opens its page, as on a surah's page;
//   - on a person's page, a switch between all their ayaat, those that say
//     their name and those that do not.
// surahIndex.ts does the marking and the moving, for theme pages too.

import { followSurahs } from "./surahIndex"

const AYAAT = "h2#mentioned-in-quran, h2#key-ayaat"

const CHEVRON_UP =
  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 15 6-6 6 6"/></svg>'

// A heading's words without its anchor icon, its number, its Arabic or Urdu, or
// its count, and without what joined them ("Path — Straight Path | …").
function words(heading: HTMLElement): string {
  const copy = heading.cloneNode(true) as HTMLElement
  copy.querySelectorAll('a[role="anchor"], .num, [lang], .count').forEach((part) => part.remove())
  return (
    copy.textContent
      ?.replace(/\s+/g, " ")
      .replace(/[\s|—·]+$/, "")
      .trim() ?? ""
  )
}

function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className: string,
  text?: string,
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag)
  if (className) node.className = className
  if (text !== undefined) node.textContent = text
  return node
}

document.addEventListener("nav", () => {
  const article = document.querySelector<HTMLElement>("article.profile")
  const body = article?.querySelector<HTMLElement>(":scope > div")
  const heading = body?.querySelector<HTMLElement>(`:scope > :is(${AYAAT})`)
  if (!article || !body || !heading || article.classList.contains("pf-ready")) return

  // ── The ayaat as one section ────────────────────────────────────────────
  // So the select stays stuck only while the ayaat are read.
  const section = el("section", "pf-ayaat")
  section.setAttribute("aria-labelledby", heading.id)
  heading.before(section)
  let node: ChildNode | null = heading
  while (
    node &&
    !(node !== heading && node instanceof HTMLHeadingElement && node.tagName === "H2")
  ) {
    const next: ChildNode | null = node.nextSibling
    section.append(node)
    node = next
  }

  const groups = [...section.querySelectorAll<HTMLElement>(":scope > h3[id]")]
  const surahs = groups.map((group) => ({
    id: group.id,
    num: group.querySelector(".num")?.textContent?.trim() ?? "",
    name: words(group),
    count: group.querySelector(".count")?.firstChild?.textContent?.trim() ?? "",
  }))

  // ── Named, not named (a person's page) ──────────────────────────────────
  // The generator marks each ayah that says the person's name ("Named") and
  // writes a line over the ayaat that says what Named and Not named mean.
  // Where some ayaat are named and some are not, a switch shows either kind
  // alone; the line goes under it as its key.
  const ayaat = [...section.querySelectorAll<HTMLLIElement>(":scope > ul > li")]
  const isNamed = (ayah: HTMLElement) => ayah.querySelector(":scope > .named") !== null
  const namedCount = ayaat.filter(isNamed).length
  let chooser: HTMLElement | null = null
  const kindButtons: HTMLButtonElement[] = []
  if (namedCount > 0 && namedCount < ayaat.length) {
    chooser = el("div", "pf-named")
    const label = el("span", "pf-named-label", "Show")
    label.id = "pf-named-label"
    const row = el("div", "sp-show pf-named-switch")
    row.setAttribute("role", "group")
    row.setAttribute("aria-labelledby", label.id)
    for (const [kind, name, count] of [
      ["all", "All", ayaat.length],
      ["named", "Named", namedCount],
      ["not-named", "Not named", ayaat.length - namedCount],
    ] as const) {
      const button = el("button", "")
      button.type = "button"
      button.dataset.kind = kind
      button.append(el("span", "pf-named-name", name), el("span", "pf-named-count", String(count)))
      kindButtons.push(button)
      row.append(button)
    }
    chooser.append(label, row)
    const key = heading.nextElementSibling
    if (key instanceof HTMLParagraphElement) {
      key.classList.add("pf-named-key")
      chooser.append(key)
    }
    heading.after(chooser)
  }

  // ── The column beside the page (a desktop) ──────────────────────────────
  const aside = el("aside", "pf-aside")
  aside.setAttribute("aria-label", "On this page")

  const contents = el("nav", "pf-contents")
  contents.setAttribute("aria-label", "Sections")
  contents.append(el("div", "pf-rail-head", "On this page"))
  const sections = el("ul", "")
  for (const h2 of body.querySelectorAll<HTMLElement>("h2[id]")) {
    const link = el("a", "", words(h2))
    link.href = `#${h2.id}`
    if (h2.lang) link.lang = h2.lang
    const item = el("li", "")
    item.append(link)
    sections.append(item)
  }
  contents.append(sections)
  aside.append(contents)

  let rail: HTMLElement | null = null
  let bar: HTMLElement | null = null
  let select: HTMLSelectElement | null = null
  if (groups.length > 1) {
    rail = el("nav", "tt-jump")
    rail.setAttribute("aria-label", "Surahs on this page")
    const head = el("div", "tt-jump-head")
    head.append(el("span", "", "Surahs"))
    const top = el("a", "tt-top", "Top")
    top.href = `#${heading.id}`
    head.append(top)
    const list = el("ul", "")
    for (const surah of surahs) {
      const link = el("a", "")
      link.href = `#${surah.id}`
      link.append(
        el("span", "tt-jump-num", surah.num),
        el("span", "tt-jump-name", surah.name),
        el("span", "tt-count", surah.count),
      )
      const item = el("li", "")
      item.append(link)
      list.append(item)
    }
    rail.append(head, list)
    aside.append(rail)

    // ── The select (anywhere narrower) ────────────────────────────────────
    bar = el("div", "tt-bar")
    const wrap = el("span", "tt-select-wrap")
    select = el("select", "tt-select")
    select.setAttribute("aria-label", "Jump to surah")
    for (const surah of surahs) {
      const option = el("option", "", `${surah.num}. ${surah.name} (${surah.count})`)
      option.value = surah.id
      select.append(option)
    }
    wrap.append(select)
    const up = el("a", "tt-top")
    up.href = `#${heading.id}`
    up.setAttribute("aria-label", "Back to the first surah")
    up.innerHTML = CHEVRON_UP
    bar.append(wrap, up)
    ;(chooser ?? heading).after(bar)
  }

  // The page goes into one block beside the column, so its spacing is what it
  // was. The column comes first: the keyboard reaches a surah in a few steps,
  // not after every ayah and theme on the page.
  const main = el("div", "pf-main")
  main.append(...body.childNodes)
  body.append(aside, main)

  // ── Every ayah opens its own page ───────────────────────────────────────
  // A click on a link inside it (a theme) goes where that link goes, and a
  // click that ends a selection is a reader copying the text.
  for (const number of section.querySelectorAll<HTMLAnchorElement>(
    ":scope > ul > li > a:first-child",
  )) {
    number.setAttribute("aria-label", `Ayah ${number.textContent}: tafsir and recitation`)
  }
  const onAyah = (event: MouseEvent) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)
      return
    const target = event.target as HTMLElement
    if (target.closest("a, button, select")) return
    const ayah = target.closest("li")
    if (!ayah || ayah.parentElement?.parentElement !== section) return
    if (String(window.getSelection() ?? "").trim()) return
    ayah.querySelector<HTMLAnchorElement>(":scope > a")?.click()
  }
  section.addEventListener("click", onAyah)
  window.addCleanup(() => section.removeEventListener("click", onAyah))

  article.classList.add("pf-ready")
  const index =
    groups.length > 1
      ? followSurahs({ root: article, groups, rail, bar, select, top: heading })
      : null

  // Shows one kind of ayah, or both. A surah with none of that kind goes, from
  // the page and from both indexes, and every count says what is shown. The
  // choice is kept in the address, so Back from an ayah returns to it.
  const show = (kind: string) => {
    groups.forEach((group, i) => {
      const list = group.nextElementSibling
      let shown = 0
      for (const ayah of list instanceof HTMLUListElement ? list.children : []) {
        const on = kind === "all" || (kind === "named") === isNamed(ayah as HTMLElement)
        ;(ayah as HTMLElement).hidden = !on
        if (on) shown++
      }
      group.hidden = shown === 0
      if (list instanceof HTMLElement) list.hidden = shown === 0
      const count = group.querySelector(".count")
      if (count?.firstChild) count.firstChild.textContent = `${shown} `
      const unit = count?.querySelector(".unit")
      if (unit) unit.textContent = shown === 1 ? "ayah" : "ayaat"
      surahs[i].count = String(shown)
      const item = rail?.querySelectorAll<HTMLElement>("li")[i]
      if (item) {
        item.hidden = shown === 0
        item.querySelector(".tt-count")!.textContent = String(shown)
      }
    })
    if (select) {
      select.replaceChildren(
        ...surahs
          .filter((surah) => surah.count !== "0")
          .map((surah) => {
            const option = el("option", "", `${surah.num}. ${surah.name} (${surah.count})`)
            option.value = surah.id
            return option
          }),
      )
    }
    for (const button of kindButtons) {
      button.setAttribute("aria-pressed", String(button.dataset.kind === kind))
    }
    article.dataset.ayaat = kind
    index?.refresh()
  }

  if (chooser) {
    const params = new URLSearchParams(location.search)
    const asked = params.get("ayaat")
    show(asked === "named" || asked === "not-named" ? asked : "all")
    const onKind = (event: MouseEvent) => {
      const button = (event.target as HTMLElement).closest<HTMLButtonElement>("button[data-kind]")
      if (!button) return
      const kind = button.dataset.kind!
      show(kind)
      const query = new URLSearchParams(location.search)
      if (kind === "all") query.delete("ayaat")
      else query.set("ayaat", kind)
      const search = query.toString()
      history.replaceState(
        history.state,
        "",
        location.pathname + (search ? "?" + search : "") + location.hash,
      )
    }
    chooser.addEventListener("click", onKind)
    window.addCleanup(() => chooser!.removeEventListener("click", onKind))
  }

  // A link to a surah or a section was followed before the page was laid out
  // in two columns, which moved it; go to it again.
  const target = location.hash
    ? document.getElementById(decodeURIComponent(location.hash.slice(1)))
    : null
  if (target && body.contains(target)) target.scrollIntoView({ behavior: "instant" })
})
