// The surah index beside a list of ayaat grouped by surah: a theme's page, a
// person's page and a Name's page. The index is there twice: a list beside the
// ayaat where there is a column for it (`rail`), and a select that stays under
// the top of the screen where there is not (`bar`, holding `select`). This
// marks the surah being read in both, keeps the list scrolled to it, and makes
// the select and the "top" links move the page.
//
// Each group is an element with an id (a surah's section or its heading); the
// list's links point at those ids and the select's values are them. A group
// that is hidden (a person's page showing only the ayaat that name them) is
// passed over; `refresh` marks again after one is hidden or shown.

export type SurahIndex = {
  root: HTMLElement
  groups: HTMLElement[]
  rail: HTMLElement | null
  bar: HTMLElement | null
  select: HTMLSelectElement | null
  // Where "top" goes: this element, or the top of the page.
  top?: HTMLElement
}

/**
 * Moves the page to a surah. A heading that sticks to the top of the screen
 * says it is there already once it has been passed, so going back to it is
 * worked out from the ayaat under it. On a word's page the ayaat off the screen
 * have a guessed height until they are drawn (custom.scss), so the page is
 * moved again until the surah is where it should be.
 */
function goTo(group: HTMLElement) {
  const list = group.nextElementSibling
  if (!(group instanceof HTMLHeadingElement) || !list) {
    group.scrollIntoView()
    return
  }
  const off = () =>
    list.getBoundingClientRect().top -
    group.offsetHeight -
    parseFloat(getComputedStyle(group).scrollMarginTop)
  // A smooth scroll is one movement; correcting it on the way would stop it.
  if (getComputedStyle(document.documentElement).scrollBehavior === "smooth") {
    window.scrollBy({ top: off() })
    return
  }
  // The ayaat get their height a frame or two after they come into view, so
  // once in the right place is not enough: it has to stay there.
  let frames = 30
  let still = 0
  const move = () => {
    const by = off()
    still = Math.abs(by) < 1 ? still + 1 : 0
    if (still === 0) window.scrollBy({ top: by })
    if (still < 5 && --frames > 0) requestAnimationFrame(move)
  }
  move()
}

export function followSurahs({ root, groups, rail, bar, select, top }: SurahIndex) {
  const links = new Map<string, HTMLAnchorElement>()
  for (const link of rail?.querySelectorAll<HTMLAnchorElement>("li > a") ?? []) {
    links.set(decodeURIComponent(link.hash.slice(1)), link)
  }

  let current: string | null = null
  let queued = false

  // The surah being read is the last one whose heading has passed the line
  // just under whatever is stuck to the top of the screen.
  function mark() {
    queued = false
    const barShown = bar !== null && bar.offsetParent !== null
    const line = (barShown ? bar.getBoundingClientRect().bottom : 0) + 32
    let id = ""
    for (const group of groups) {
      if (group.hidden) continue
      if (group.getBoundingClientRect().top > line) break
      id = group.id
    }
    if (id === current) return

    if (current) links.get(current)?.removeAttribute("aria-current")
    current = id
    const link = links.get(id)
    link?.setAttribute("aria-current", "location")
    if (select) select.value = id || (groups.find((group) => !group.hidden) ?? groups[0]).id

    // Back above the first surah, the list goes back to its start.
    if (rail && !link) rail.scrollTop = 0

    // Keep the marked surah in view in the list. The list's own scroll is
    // moved, not scrollIntoView, which would also move the page.
    if (rail && link && rail.scrollHeight > rail.clientHeight) {
      const top = link.getBoundingClientRect().top - rail.getBoundingClientRect().top
      const room = rail.clientHeight
      if (top < 48 || top > room - 80) {
        rail.scrollTop = Math.max(0, rail.scrollTop + top - room / 3)
      }
    }
  }

  const onScroll = () => {
    if (queued) return
    queued = true
    requestAnimationFrame(mark)
  }

  const onSelect = () => {
    if (!select) return
    const target = document.getElementById(select.value)
    if (!target) return
    goTo(target)
    history.replaceState(history.state, "", "#" + select.value)
  }

  // A surah in the list: the page goes there as the select takes it. A click
  // meant for a new tab is left to the browser.
  const onLink = (event: MouseEvent) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)
      return
    const link = (event.target as HTMLElement).closest<HTMLAnchorElement>("li > a")
    const target = link && document.getElementById(decodeURIComponent(link.hash.slice(1)))
    if (!link || !target) return
    event.preventDefault()
    event.stopPropagation()
    goTo(target)
    history.pushState({}, "", link.href)
  }

  const onTop = (event: Event) => {
    if (!(event.target as HTMLElement).closest(".tt-top")) return
    event.preventDefault()
    if (top) top.scrollIntoView()
    else window.scrollTo({ top: 0 })
    history.replaceState(history.state, "", location.pathname + location.search)
  }

  window.addEventListener("scroll", onScroll, { passive: true })
  window.addEventListener("resize", onScroll)
  select?.addEventListener("change", onSelect)
  rail?.addEventListener("click", onLink)
  root.addEventListener("click", onTop)
  window.addCleanup(() => {
    window.removeEventListener("scroll", onScroll)
    window.removeEventListener("resize", onScroll)
    select?.removeEventListener("change", onSelect)
    rail?.removeEventListener("click", onLink)
    root.removeEventListener("click", onTop)
  })

  mark()

  return {
    refresh() {
      if (current) links.get(current)?.removeAttribute("aria-current")
      current = null
      mark()
    },
  }
}
