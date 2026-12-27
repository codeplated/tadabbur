// Does a finger or a click reach the link it is on? Run it before every push to the live site:
//   node scripts/check-taps.mjs https://sources-page.tadabbur-e5z.pages.dev
//   node scripts/check-taps.mjs http://localhost:8080
// On one page of each kind, at phone, tablet and desktop width, every visible link,
// button and fold must be the topmost thing at its own middle. Then real touches on an
// ayah's page must do what they say. Exit code 1 if anything fails.
// Needs a Chrome: the env variable CHROME, or Playwright's headless shell.
import { spawn } from "node:child_process"
import { globSync, mkdtempSync } from "node:fs"
import { homedir, tmpdir } from "node:os"
import { join } from "node:path"
import WebSocket from "ws"

const base = (process.argv[2] ?? "http://localhost:8080").replace(/\/$/, "")
const chrome =
  process.env.CHROME ??
  globSync(join(homedir(), ".cache/ms-playwright/*/*/chrome-headless-shell")).sort().at(-1)
if (!chrome) throw new Error("No Chrome found. Set CHROME to its path.")

const AYAH = "/the-quran/36---ya-sin/36_3"
const PAGES = [
  "/",
  AYAH,
  "/the-quran/2---the-cow/2_255",
  "/the-quran/2---the-cow/2_51",
  "/the-quran/2---the-cow/",
  "/asma-ul-husna/",
  "/asma-ul-husna/98---al-warith-ٱلْوَارِث",
  "/personalities/",
  "/personalities/musa-(moses)-—-مُوسَى",
  "/words/صَيْد",
  "/tags/tawheed",
  "/sources",
]
const WIDTHS = [
  [390, true],
  [820, true],
  [1280, false],
]

const wait = (ms) => new Promise((done) => setTimeout(done, ms))
const profile = mkdtempSync(join(tmpdir(), "check-taps-"))
const browser = spawn(
  chrome,
  ["--no-sandbox", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "about:blank"],
  { stdio: ["ignore", "ignore", "pipe"] },
)
const port = await new Promise((done, fail) => {
  let log = ""
  browser.stderr.on("data", (chunk) => {
    log += chunk
    const found = log.match(/ws:\/\/127\.0\.0\.1:(\d+)/)
    if (found) done(found[1])
  })
  browser.on("exit", () => fail(new Error("Chrome did not start: " + log.slice(-300))))
})

async function open(width, touch) {
  const target = await (
    await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })
  ).json()
  const socket = new WebSocket(target.webSocketDebuggerUrl)
  await new Promise((done) => socket.on("open", done))
  let id = 0
  const waiting = new Map()
  socket.on("message", (data) => {
    const answer = JSON.parse(data)
    waiting.get(answer.id)?.(answer.result ?? answer.error)
    waiting.delete(answer.id)
  })
  const send = (method, params = {}) =>
    new Promise((done) => {
      waiting.set(++id, done)
      socket.send(JSON.stringify({ id, method, params }))
    })
  const run = async (expression) => {
    const answer = await send("Runtime.evaluate", { expression, returnByValue: true })
    if (answer.exceptionDetails) throw new Error(answer.exceptionDetails.exception?.description)
    return answer.result?.value
  }
  await send("Page.enable")
  await send("Emulation.setDeviceMetricsOverride", {
    width,
    height: 844,
    deviceScaleFactor: 1,
    mobile: touch,
  })
  if (touch) await send("Emulation.setTouchEmulationEnabled", { enabled: true })
  const go = async (path) => {
    await send("Page.navigate", { url: base + encodeURI(path) })
    for (let i = 0; i < 100; i++) {
      await wait(100)
      if (await run(`document.readyState === "complete" && location.href !== "about:blank"`)) break
    }
    await wait(900)
    if (!(await run(`!!document.querySelector("h1")`))) throw new Error(`No page at ${path}`)
  }
  return { send, run, go }
}

// Runs in the page: the links that something else lies on top of, at their own middle.
const covered = () => {
  const bad = []
  let tried = 0
  for (const el of document.querySelectorAll("a[href], button, summary")) {
    if (!el.checkVisibility({ visibilityProperty: true, opacityProperty: true })) continue
    el.scrollIntoView({ block: "center", inline: "center", behavior: "instant" })
    const box = [...el.getClientRects()].find((r) => r.width > 4 && r.height > 4)
    if (!box) continue
    const x = box.x + box.width / 2
    const y = box.y + box.height / 2
    if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) continue
    tried++
    const top = document.elementFromPoint(x, y)
    if (!top || el.contains(top) || top.contains(el)) continue
    // Asked once, and it has a close button: allowed to lie over the page.
    if (top.closest("#fb-nudge")) continue
    const over = top.closest("a[href], button, summary")
    if (over && over.href && over.href === el.href) continue
    const name = (e) =>
      `${e.tagName} "${e.textContent.trim().slice(0, 24)}" ${e.getAttribute("href") ?? e.className}`
    bad.push(`${name(el)}  under  ${name(over ?? top)}`)
  }
  return { tried, bad }
}

let failures = 0
await Promise.all(
  WIDTHS.map(async ([width, touch]) => {
    const page = await open(width, touch)
    let tried = 0
    for (const path of PAGES) {
      await page.go(path)
      const result = await page.run(`(${covered})()`)
      tried += result.tried
      if (!result.tried) throw new Error(`Nothing to tap on ${path}`)
      if (!result.bad.length) continue
      failures += result.bad.length
      console.log(`FAIL ${width}px ${path}: ${result.bad.length} of ${result.tried} covered`)
      for (const line of result.bad.slice(0, 3)) console.log(`     ${line}`)
    }
    console.log(`${width}px: ${tried} links and buttons on ${PAGES.length} pages`)
  }),
)

const TAPS = [
  ["theme", ".ayah-links.themes li a", `location.pathname.includes("/tags/")`],
  ["next ayah", 'article.ayah a[href$="36_4"]', `location.pathname.endsWith("/36_4")`],
  ["person", ".ayah-links.who li a", `location.pathname.includes("/personalities/")`],
  ["tafsir", "details.tafsir summary", `!!document.querySelector("details.tafsir[open]")`],
  ["word", "article.ayah .w", `!!document.querySelector(".word-card")?.offsetHeight`],
]
const phone = await open(390, true)
for (const [name, selector, expected] of TAPS) {
  await phone.go(AYAH)
  const point = await phone.run(`(() => {
    const el = [...document.querySelectorAll(${JSON.stringify(selector)})].find((e) => e.checkVisibility({ visibilityProperty: true }))
    if (!el) return null
    el.scrollIntoView({ block: "center", behavior: "instant" })
    const box = el.getBoundingClientRect()
    return { x: box.x + box.width / 2, y: box.y + box.height / 2 }
  })()`)
  let ok = false
  if (point) {
    await wait(200)
    await phone.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [point] })
    await phone.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] })
    for (let i = 0; i < 30 && !ok; i++) {
      await wait(100)
      ok = await phone.run(expected).catch(() => false)
    }
  }
  if (!ok) failures++
  console.log(`${ok ? "ok  " : "FAIL"} tap on ${name}`)
}

browser.kill()
console.log(failures ? `${failures} failures` : "All taps reach their link.")
process.exit(failures ? 1 : 0)
