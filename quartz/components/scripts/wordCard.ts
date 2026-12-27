// What one Arabic word means, in a card beside the word, on an ayah's page.
//
// The generator (mushaf.py, word_spans) puts every word in a <span class="w">.
// The Madani word carries its meaning in English (data-en) and Urdu (data-ur)
// and how often it is used in the Quran (data-n); an Indo-Pak word has the
// meaning of the Madani word in the same place. A note without those spans,
// or an ayah the Indo-Pak edition divides differently, has no card.
//
// Where the word has a page of its own (Words/, every ayah that uses it), the
// Madani word names it (data-page) and the card's foot is a link there. Particles
// and words in one ayah only have none.
//
// On a phone the card is docked over the thumb bar, where it hides no Arabic,
// and has a button to the next word and the one before.
//
// A mouse resting on a word opens its card for as long as it rests there. A
// click or a tap opens it to stay, until a click anywhere else. From there the
// left and right arrows step through the words and Enter opens the word's page.
// Fifty words are not fifty Tab stops but one, which opens the first word (or
// the last one read), and a screen reader still reads the ayah as one text:
// only while a card is open to stay is it a list of words to choose from.

import { computePosition, flip, offset, shift } from "@floating-ui/dom"

const OPEN_AFTER = 120 // ms: a pointer crossing the ayah opens nothing
const CLOSE_AFTER = 200 // ms: time to move from the word onto its card

// A phone held in the hand: the card is docked at the foot of the screen instead
// of floating over the ayah. custom.scss has the same query.
const DOCKED = "(hover: none) and (max-width: 800px)"

const count = new Intl.NumberFormat("en")

/** The word's own facts, or those of the Madani word in the same place. */
function factsOf(word: HTMLElement): DOMStringMap {
  const edition = word.closest<HTMLElement>("[data-script]")!
  if (edition.dataset.script === "madani") return word.dataset
  const at = [...edition.querySelectorAll(".w")].indexOf(word)
  const madani = edition.parentElement!.querySelectorAll<HTMLElement>('[data-script="madani"] .w')
  return madani[at]?.dataset ?? {}
}

const CHEVRON = (path: string) =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${path}"/></svg>`
const LEFT = CHEVRON("m15 6-6 6 6 6")
const RIGHT = CHEVRON("m9 6 6 6-6 6")

/** The card's foot: the way to every ayah that uses the word, as one row. */
function pageLink(page: string, uses: string): HTMLAnchorElement {
  const link = document.createElement("a")
  link.className = "wc-all"
  link.href = `${document.body.dataset.basepath ?? ""}/words/${encodeURIComponent(page)}`
  link.dataset.noPopover = "true"
  link.append(line("", `See all ${count.format(Number(uses))} uses`))
  link.insertAdjacentHTML("beforeend", RIGHT)
  return link
}

function line(className: string, text: string, lang?: string): HTMLElement {
  const element = document.createElement("div")
  element.className = className
  if (lang) element.lang = lang
  element.textContent = text
  return element
}

/** Sets up the words of these paragraphs. Null where no word has a card. */
export function wordCard(paragraphs: HTMLElement[]): { remove: () => void } | null {
  if (!paragraphs.some((paragraph) => paragraph.querySelector(".w"))) return null

  const listeners = new AbortController()
  const { signal } = listeners

  const card = document.createElement("div")
  card.id = "word-card"
  card.className = "word-card"
  card.hidden = true
  // What the card says, between the two steps a phone has: a finger has no
  // arrow keys. The Arabic runs from right to left, so onward is on the left.
  const body = line("wc-body", "")
  const stepButton = (label: string, icon: string) => {
    const button = document.createElement("button")
    button.type = "button"
    button.className = "wc-step"
    button.setAttribute("aria-label", label)
    button.innerHTML = icon
    return button
  }
  const onward = stepButton("Next word", LEFT)
  const back = stepButton("Previous word", RIGHT)
  card.append(onward, body, back)
  document.body.append(card)
  const docked = window.matchMedia(DOCKED)

  // Says a word's meaning when the card's own buttons step to it. Otherwise the
  // word takes the focus and is described by the card.
  const spoken = document.createElement("div")
  spoken.className = "word-card-spoken"
  spoken.setAttribute("aria-live", "polite")
  document.body.append(spoken)

  let current: HTMLElement | null = null
  // Open to stay, not only while the mouse rests on the word.
  let pinned = false
  // The one word the Tab key stops at.
  let tabStop: HTMLElement | null = null
  // The text whose words are a list: the Bismillah over an ayah is its own.
  let list: HTMLElement | null = null
  let timer: number | undefined

  /** The words of the edition on the screen, in reading order. */
  const shown = () =>
    paragraphs
      .flatMap((paragraph) => [...paragraph.querySelectorAll<HTMLElement>(".w")])
      .filter((word) => word.getClientRects().length > 0)

  async function place(word: HTMLElement) {
    const { x, y } = await computePosition(word, card, {
      strategy: "fixed",
      placement: "top",
      middleware: [offset(4), flip({ padding: 8 }), shift({ padding: 8 })],
    })
    if (current !== word) return
    // A card that stays open goes out of sight with its word, and comes back.
    const at = word.getBoundingClientRect()
    card.style.visibility = at.bottom < 0 || at.top > window.innerHeight ? "hidden" : ""
    card.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`
  }

  function open(word: HTMLElement) {
    window.clearTimeout(timer)
    if (current === word) return
    const facts = factsOf(word)
    if (!facts.en) return
    leave()
    current = word
    word.classList.add("w-on")
    const meanings = line("wc-meanings", "")
    meanings.append(line("wc-en", facts.en))
    if (facts.ur) meanings.append(line("wc-ur", facts.ur, "ur"))
    const parts: HTMLElement[] = [meanings]
    if (facts.page) parts.push(pageLink(facts.page, facts.n!))
    // Worth knowing, and there is no page to say it. Of a particle there is
    // nothing to add.
    else if (facts.n === "1") parts.push(line("wc-once", "Used only here in the Quran"))
    body.replaceChildren(...parts)
    card.hidden = false
    if (docked.matches) {
      const words = shown()
      onward.disabled = word === words[words.length - 1]
      back.disabled = word === words[0]
      reveal(word)
    } else place(word)
  }

  /** On a phone the card is at the foot of the screen: the word stays over it. */
  function reveal(word: HTMLElement) {
    card.style.transform = ""
    const at = word.getBoundingClientRect()
    const under = at.bottom + 16 - card.getBoundingClientRect().top
    if (under > 0) window.scrollBy({ top: under })
    else if (at.top < 72) window.scrollBy({ top: at.top - 72 })
  }

  /** One word on or back, from the card's own buttons. */
  function step(by: 1 | -1) {
    const words = shown()
    const to = words[words.indexOf(current!) + by]
    if (!to) return
    pin(to, false)
    say()
  }

  function say() {
    const said = [...body.querySelectorAll(".wc-en, .wc-ur, .wc-once")]
    spoken.replaceChildren(...said.map((part) => part.cloneNode(true)))
  }

  /** Takes the marks off the word whose card was open. */
  function leave() {
    if (!current) return
    current.classList.remove("w-on")
    for (const name of ["aria-selected", "aria-describedby"]) {
      current.removeAttribute(name)
    }
    current = null
  }

  function close() {
    window.clearTimeout(timer)
    leave()
    card.hidden = true
    spoken.textContent = ""
    pinned = false
    unlist()
  }

  /** The ayah is one text again, not a list of words. */
  function unlist() {
    if (!list) return
    list.removeAttribute("role")
    list.removeAttribute("aria-orientation")
    list.removeAttribute("aria-label")
    for (const word of list.querySelectorAll(".w")) word.removeAttribute("role")
    list = null
  }

  /** Opens the word's card to stay, until a click elsewhere, and takes the
   * keyboard there unless the reader is on the card's own buttons. */
  function pin(word: HTMLElement, focus = true) {
    open(word)
    if (current !== word) return
    pinned = true
    const text = word.closest<HTMLElement>("[data-script]")!
    if (text !== list) {
      unlist()
      list = text
      list.setAttribute("role", "listbox")
      list.setAttribute("aria-orientation", "horizontal")
      list.setAttribute("aria-label", "Words")
      for (const other of list.querySelectorAll(".w")) other.setAttribute("role", "option")
    }
    word.setAttribute("aria-selected", "true")
    word.setAttribute("aria-describedby", card.id)
    const last = tabStop
    tabStop = word
    word.tabIndex = 0
    // On a phone reveal() has the page on its way; the focus would stop it.
    if (focus) word.focus({ preventScroll: docked.matches })
    // After the focus has moved: without it the word it was on would drop it.
    if (last !== word) last?.removeAttribute("tabindex")
  }

  for (const paragraph of paragraphs) {
    const wordAt = (event: Event) => (event.target as Element).closest<HTMLElement>(".w")

    paragraph.addEventListener(
      "pointerover",
      (event) => {
        const word = wordAt(event)
        // Not while text is being selected, nor away from a card that is to stay.
        if (!word || event.pointerType === "touch" || event.buttons || pinned) return
        window.clearTimeout(timer)
        if (word !== current) timer = window.setTimeout(() => open(word), OPEN_AFTER)
      },
      { signal },
    )
    paragraph.addEventListener(
      "pointerout",
      (event) => {
        if (event.pointerType === "touch" || pinned) return
        window.clearTimeout(timer)
        timer = window.setTimeout(close, CLOSE_AFTER)
      },
      { signal },
    )
    paragraph.addEventListener(
      "click",
      (event) => {
        const word = wordAt(event)
        // The end of a selection is not a tap on a word.
        if (!word || !window.getSelection()?.isCollapsed) return
        pin(word)
        // A word without a meaning has no card: the click was elsewhere.
        if (current !== word) close()
      },
      { signal },
    )
  }

  onward.addEventListener("click", () => step(1))
  back.addEventListener("click", () => step(-1))

  // The pointer may rest on the card, to read it or to select from it.
  card.addEventListener("pointerenter", () => window.clearTimeout(timer))
  card.addEventListener("pointerleave", (event) => {
    if (event.pointerType !== "touch" && !pinned) timer = window.setTimeout(close, CLOSE_AFTER)
  })

  document.addEventListener(
    "keydown",
    (event) => {
      if (!current) {
        // Closed with Escape, the word still has the focus.
        if (event.key !== "Enter" || !tabStop || event.target !== tabStop) return
        event.preventDefault()
        pin(tabStop)
        return
      }
      if (event.key === "Escape") {
        close()
        event.preventDefault()
        return
      }
      if (!pinned || event.altKey || event.ctrlKey || event.metaKey) return
      if (event.key === "Enter") {
        // On the card's own buttons, or a link elsewhere, Enter is theirs.
        if (event.target !== current) return
        const link = card.querySelector<HTMLAnchorElement>("a")
        if (!link) return
        event.preventDefault()
        link.click()
        return
      }
      const words = shown()
      const at = words.indexOf(current)
      // The text runs from right to left, so left is onward. The other keys
      // still scroll the page: a card opened with the mouse stays open too.
      const to = { ArrowLeft: at + 1, ArrowRight: at - 1 }[event.key]
      if (to === undefined) return
      event.preventDefault()
      if (words[to]) pin(words[to])
    },
    { signal },
  )

  // A tap or click anywhere else, and focus moving on, close it. A click and not
  // the first touch, so that scrolling the ayah keeps the card on a phone.
  document.addEventListener(
    "click",
    (event) => {
      const target = event.target as Element
      if (current && !card.contains(target) && !target.closest(".w")) close()
    },
    { signal },
  )
  document.addEventListener(
    "focusin",
    (event) => {
      const target = event.target as HTMLElement
      // Reached with the Tab key. (A mouse presses before it clicks, and may be
      // starting a selection.)
      if (target === tabStop) {
        if (target !== current && target.matches(":focus-visible")) pin(target)
      } else if (pinned && !card.contains(target) && !target.closest(".w")) close()
    },
    { signal },
  )

  // The card is fixed to the screen and the word is not.
  const follow = () => {
    if (current && !docked.matches) place(current)
  }
  window.addEventListener("scroll", follow, { signal, passive: true })
  window.addEventListener("resize", follow, { signal })

  // The other edition may not have the words apart (nine ayaat in Indo-Pak).
  const sync = () => {
    close()
    tabStop?.removeAttribute("tabindex")
    tabStop = shown()[0] ?? null
    if (tabStop) tabStop.tabIndex = 0
  }
  document.addEventListener("settingchange", sync, { signal })
  sync()

  return {
    remove() {
      close()
      listeners.abort()
      card.remove()
      spoken.remove()
      tabStop?.removeAttribute("tabindex")
    },
  }
}
