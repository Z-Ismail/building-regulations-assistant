// The page: sends the question, shows each step on the house as it happens, then the answer.

import { House } from "/files/house.js";

const $ = (id) => document.getElementById(id);
const still = matchMedia("(prefers-reduced-motion: reduce)");
const wait = (ms) => new Promise((done) => setTimeout(done, still.matches ? 0 : ms));
const count = (n) => n.toLocaleString("en-GB");

// The guides' text comes out of the PDF without raised figures.
const tidy = (text) => text.replaceAll(" | ", " ").replace(/m([23])\b/g, (_, n) => (n === "2" ? "m²" : "m³")).replace(/ ([.,;])/g, "$1").replaceAll("'", "’");

const ELSEWHERE = "They may not cover it. Your council’s building control or planning team can tell you more.";

let guides = {}, saved = true, total = 0, house = null;
let current = null;  // the question on the page; an older one that is still running checks this and stops

function make(tag, text, className) {
  const made = document.createElement(tag);
  if (text) made.textContent = text;
  if (className) made.className = className;
  return made;
}

// A page's place among all the pages, which is also its place on the house.
const place = (document, page) => guides[document].first + page - 1;
const places = (pages) => new Set(pages.map(([document, page]) => place(document, page)));

/* ---------- Asking ---------- */

async function* events(question, signal) {
  const reply = await fetch("/ask", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question }), signal,
  });
  if (!reply.ok) throw new Error(reply.status);
  const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    const lines = (rest + value).split("\n");
    rest = lines.pop();
    for (const line of lines) yield JSON.parse(line);
  }
}

// Reads the steps as they arrive. The page shows them at a pace that can be followed.
function listen(run) {
  let found;
  run.searched = new Promise((done) => { found = done; });
  run.ended = (async () => {
    let last = null;
    try {
      for await (const event of events(run.question, run.stop.signal)) {
        last = event;
        if (event.step === "search") { run.search = event; found(); }
      }
      if (!["done", "found", "error"].includes(last?.step)) throw new Error("it stopped early");
    } catch {
      last = { step: "error", why: "Something went wrong. Wait a moment, then ask again." };
    }
    run.end = last;
    found();
  })();
}

async function ask(question) {
  current?.stop.abort();
  const run = { question, stop: new AbortController(), search: null, end: null };
  const gone = () => run !== current;
  current = run;
  listen(run);
  document.body.classList.remove("home");
  $("q").textContent = question;
  $("log").replaceChildren();
  $("tip").hidden = true;
  $("q").focus({ preventScroll: true });
  overview(run, 0);
  await wait(1400);
  await run.searched;
  if (gone()) return;
  if (run.search) {
    overview(run, 1);
    await wait(1700);
    if (gone()) return;
    overview(run, 2);
    await wait(2000);
    if (!run.end && !gone()) $("count").lastChild.append(". Writing the answer and checking it");
  }
  await run.ended;
  if (!gone()) land(run);
}

/* ---------- The search, seen on the house ---------- */

const STEPS = [
  { title: () => `${count(total)} pages`, text: () => `in ${Object.keys(guides).length} official guides`, light: () => [null] },
  {
    title: ({ search }) => `${search.close.length} pages`, text: () => "with close words or a close meaning",
    light: ({ search }) => [places(search.close), { dim: 0.1, lamps: 0.1 }],
  },
  {
    title: ({ search }) => `${search.passages} passages`, text: ({ search }) => `read in full, from ${search.read.length} pages`,
    light: ({ search }) => [places(search.read), { dim: 0.07, grow: 1, lamps: 0.05 }],
  },
];

function overview(run, step) {
  const { title, text, light } = STEPS[step], heading = $("count");
  document.body.classList.remove("deep");
  heading.replaceChildren(title(run), make("small", text(run)));
  heading.hidden = false;
  heading.className = "";
  heading.offsetWidth;  // so that it fades in again
  heading.className = "in";
  $("points").hidden = $("cite").hidden = $("picture").hidden = true;
  if (house && house.view !== "wall") house.go("wall", 1100);
  house?.light(...light(run));
}

// The steps, to go back over once the answer is there.
function log(run, now) {
  const { search, end } = run, answered = end.outcome === "answered";
  if (!search) return $("log").replaceChildren();
  const steps = [[count(total), "pages"], [search.close.length, "came close"], [search.passages, "passages read"]];
  if (end.step === "done") steps.push(answered ? ["Checked", "on the page"] : ["None", "answer it"]);
  if (end.step === "found") steps.push([end.pages.length, "best pages"]);
  const buttons = steps.map(([title, text], n) => {
    const button = make("button");
    button.type = "button";
    button.append(make("b", String(title)), text);
    if (n === now) button.setAttribute("aria-current", "step");
    button.addEventListener("click", () => { if (n < 3) { overview(run, n); log(run, n); } else land(run); });
    return button;
  });
  if (!saved && end.step === "done") buttons.push(make("span", `${end.seconds} seconds, $${end.dollars.toFixed(4)}`));
  $("log").replaceChildren(...buttons);
}

/* ---------- The answer ---------- */

function land(run) {
  const { end } = run, found = end.step === "found" && end.pages.length > 0;
  $("count").hidden = true;
  $("points").hidden = false;
  log(run, 3);
  if (end.outcome === "answered" || found) {
    const points = (found ? end.pages : end.points).map((point) => {
      const button = make("button", found ? heading(point) : tidy(point.text));
      button.type = "button";
      button.addEventListener("click", () => open(point, button));
      if (found) button.append(make("small", name(point)));
      return [point, button];
    });
    const items = points.map(([, button]) => { const item = make("li", "", "in"); item.append(button); return item; });
    if (found) items.unshift(make("li", "There’s no saved answer to that. These pages are the closest, best first.", "aside"));
    if (end.missing) items.push(make("li", end.missing, "aside"));
    $("points").className = found ? "pages" : "";
    $("points").replaceChildren(...items);
    return open(...points[0]);
  }
  const [title, text] = end.step === "error" ? ["That didn’t work.", end.why] : ["The guides don’t say.", ELSEWHERE];
  $("points").replaceChildren(make("li", title, "main in"), make("li", text, "aside"));
  $("cite").hidden = $("picture").hidden = true;
  document.body.classList.remove("deep");
  if (house?.view === "page") house.go("wall", 1100);
  house?.light(new Set(), { dim: 0.12, lamps: 0.1 });
}

const heading = (page) => tidy(page.heading.split(" > ").pop()) || guides[page.document].title;
const name = ({ document, page }) => `Approved Document ${document}, page ${page}`;

async function open(point, button) {
  for (const other of $("points").querySelectorAll("button")) other.setAttribute("aria-pressed", other === button);
  const { document: code, pdf_page: page, quote = "" } = point, run = current;
  const link = make("a", "Open it on GOV.UK");
  Object.assign(link, { href: `${guides[code].url}#page=${page}`, target: "_blank", rel: "noopener" });
  $("cite").replaceChildren(`${name(point)}. `, link, ". This isn’t legal or building advice.");
  $("cite").hidden = false;
  document.body.classList.add("deep");
  const source = `/guide/${code}/${page}`, query = new URLSearchParams({ quote });
  if (!house) {
    Object.assign($("picture"), { src: `${source}?${query}`, alt: name(point), hidden: false });
    return;
  }
  house.load(source);
  const marks = quote ? await fetch(`/marks/${code}/${page}?${query}`).then((reply) => (reply.ok ? reply.json() : []), () => []) : [];
  if (run === current && button.getAttribute("aria-pressed") === "true" && document.body.classList.contains("deep")) {
    house.lift(place(code, page), source, marks);
  }
}

/* ---------- The start of the page ---------- */

function home() {
  current?.stop.abort();
  current = null;
  document.body.className = house ? "home" : "home flat";
  house?.go("home", 1300);
  house?.light(null);
  $("question").value = "";
  $("question").focus({ preventScroll: true });
}

function tip(event) {
  const page = event.pointerType === "mouse" ? house.under(event.clientX, event.clientY) : null, box = $("tip");
  box.hidden = page === null;
  if (page === null) return;
  const [code, guide] = Object.entries(guides).findLast(([, { first }]) => first <= page);
  box.textContent = `Approved Document ${code}: ${guide.title}`;
  box.style.left = `${Math.min(innerWidth - 310, event.clientX + 14)}px`;
  box.style.top = `${Math.min(innerHeight - 60, event.clientY + 16)}px`;
}

async function begin() {
  const start = await (await fetch("/start")).json();
  ({ guides, saved } = start);
  total = Object.values(guides).reduce((sum, { pages }) => sum + pages, 0);
  for (const { label, question } of start.examples) {
    const button = make("button", label);
    button.type = "button";
    button.title = question;
    button.addEventListener("click", () => ask(question));
    $("asks").append(button);
  }
  try {
    house = new House($("house"), { total, across: start.across, room: () => [$("home").offsetHeight, $("foot").offsetHeight] });
    $("house").addEventListener("pointermove", tip);
    $("house").addEventListener("pointerleave", () => { $("tip").hidden = true; });
    document.fonts.ready.then(() => house.resize());
  } catch {
    document.body.classList.add("flat");  // no 3D here, so the guide's page is shown as a picture
  }
}

$("form").addEventListener("submit", (event) => {
  event.preventDefault();
  const question = $("question").value.trim();
  if (question.length >= 3) ask(question);
});
$("back").addEventListener("click", home);
addEventListener("keydown", (event) => { if (event.key === "Escape" && current) home(); });
begin();
