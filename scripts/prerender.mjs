// Writes the landscape HTML (stats, model cards, timeline, registry date) into index.html
// so that search engines see the model content without running JavaScript.
// The page script re-renders the same blocks on load, so browser behaviour is unchanged.
// Usage (repo root):  node scripts/prerender.mjs
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const indexPath = path.join(root, "index.html");
const models = JSON.parse(fs.readFileSync(path.join(root, "03-registry", "models.json"), "utf8"));
const board = JSON.parse(fs.readFileSync(path.join(root, "03-registry", "leaderboard.json"), "utf8"));
let html = fs.readFileSync(indexPath, "utf8");

const esc = (v) => String(v)
  .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

// Same mapping as loadData() in index.html.
const MODELS = models.models.map((m) => ({
  name: m.name, year: m.year, org: m.org, params: m.params, paradigm: m.paradigm,
  modalities: m.modalities, track: m.track, idea: m.idea || m.key_idea, status: m.status,
  link: m.link, tasks: m.tasks, datasets: m.datasets,
}));
const BENCH = board.benchmarks;

// GAPS count: entries of the GAPS array in index.html.
const gStart = html.indexOf("const GAPS=[");
if (gStart < 0) throw new Error("GAPS array not found in index.html");
const gEnd = html.indexOf("\n];", gStart);
const GAPS_COUNT = (html.slice(gStart, gEnd).match(/\{t:"G\d/g) || []).length;
if (GAPS_COUNT === 0) throw new Error("no GAPS entries found");

// ---- same templates as stats(), cards(), timeline() in index.html, with no filters active ----
function renderStats() {
  const frontier = MODELS.filter((m) => m.status === "frontier").length;
  const prod = MODELS.filter((m) => m.status === "production").length;
  const vlm = MODELS.filter((m) => m.track === "vlm").length;
  return `
   <div class="stat"><div class="n">${MODELS.length}</div><div class="l">models tracked</div></div>
   <div class="stat"><div class="n">${frontier}</div><div class="l">frontier (2025–26)</div></div>
   <div class="stat"><div class="n">${prod}</div><div class="l">production-ready</div></div>
   <div class="stat"><div class="n">${vlm}</div><div class="l">vision-language models</div></div>
   <div class="stat"><div class="n">${GAPS_COUNT}</div><div class="l">open gaps mapped</div></div>
   <div class="stat"><div class="n">${BENCH.length}</div><div class="l">benchmarks tracked</div></div>`;
}

// Newest first: by year, then by arXiv number (yymm.nnnnn = submission order); non-arXiv papers close their year.
const arxivNo = (m) => +((/(?:arxiv\.org\/abs|hf\.co\/papers)\/(\d{4}\.\d{4,5})/.exec(m.link || "") || [])[1] || 0);
const latestFirst = (a, b) => b.year - a.year || arxivNo(b) - arxivNo(a);
function renderCards() {
  const list = MODELS.slice().sort(latestFirst);
  return list.map((m) => `
   <div class="card">
    <div class="top"><h3><a href="${esc(m.link)}" target="_blank">${esc(m.name)}</a></h3><span class="yr">${esc(m.year)} · ${esc(m.org)}</span></div>
    <div class="meta">${m.params&&m.params!=="—"?esc(m.params)+" params · ":""}${esc(m.paradigm)}</div>
    <div class="idea">${esc(m.idea)}</div>
    ${m.datasets?`<div class="meta" style="margin-top:2px">📚 ${esc(m.datasets)}</div>`:''}
    ${m.tasks?`<div class="tags" style="margin-top:2px">${m.tasks.map(t=>`<span class="tag task">${esc(t)}</span>`).join("")}</div>`:''}
    <div class="tags">
      <span class="badge ${esc(m.status)}">${esc(m.status)}</span>
      ${m.track==="vlm"?'<span class="badge vlmb">VLM</span>':''}
      <span class="tag par">${esc(m.paradigm)}</span>
      ${m.modalities.map(x=>`<span class="tag mod">${esc(x)}</span>`).join("")}
    </div>
   </div>`).join("") || "<p style='color:var(--muted)'>No models match.</p>";
}

function renderTimeline() {
  const byYear = {};
  MODELS.slice().sort(latestFirst).forEach((m) => { (byYear[m.year] = byYear[m.year] || []).push(m.name); });
  return "<h2 class='display'>Evolution timeline</h2>" +
    Object.keys(byYear).sort((a, b) => b - a).map((y) => `
    <div class="tl-row"><div class="tl-year">${esc(y)}</div>
    <div class="tl-items">${byYear[y].map(n=>`<span class="tl-item">${esc(n)}</span>`).join("")}</div></div>`).join("");
}

const TRACK_LBL = { vision: "Vision track", vlm: "VLM track", agent: "Agents" };
const TRACK_CLS = { vision: "production", vlm: "vlmb", agent: "agentb" };

// Same template as bench() in index.html with the "All" track selected.
function renderBench() {
  return BENCH.map((b) => {
    const t = b.track || "vision";
    const leaders = (b.leaders || []).filter(Boolean);
    const unknown = leaders.every((l) => /^none/i.test(l));
    const links = [["Paper", b.link], ["Code", b.code], ["Dataset", b.dataset], ["Leaderboard", b.leaderboard], ["SatML leaderboard", b.community_leaderboard]].filter((x) => x[1]);
    return `<article class="bench">
     <div class="bh"><h3><a href="${esc(b.link)}" target="_blank">${esc(b.name)}</a><span class="yr">${esc(b.year)}</span></h3>
     <span class="badge ${TRACK_CLS[t] || "production"}">${esc(TRACK_LBL[t] || t)}</span></div>
     <div class="measures">${esc(b.measures)}</div>
     ${leaders.length ? `<div class="lead">Top${b.leaders_note ? " (" + esc(b.leaders_note) + ")" : ""}: <b class="${unknown ? "none" : ""}">${leaders.map(esc).join(" · ")}</b></div>` : ""}
     <div class="find">${esc(b.finding)}</div>
     <div class="links">${links.map(([l, u]) => `<a href="${esc(u)}" target="_blank" rel="noopener">${l} ↗</a>`).join("")}</div>
   </article>`;
  }).join("");
}

function renderUpd() {
  return models.updated
    ? esc("Registry updated " + models.updated + " · " + models.models.length + " models")
    : "";
}

// Replace only the text between the marker pair for `name`; fail if the pair is missing or duplicated.
function fill(name, content) {
  const re = new RegExp(`<!--pre:${name}-->[\\s\\S]*?<!--/pre:${name}-->`, "g");
  const found = html.match(re);
  if (!found || found.length !== 1) {
    throw new Error(`expected exactly one <!--pre:${name}--> marker pair in index.html, found ${found ? found.length : 0}`);
  }
  html = html.replace(re, () => `<!--pre:${name}-->${content}<!--/pre:${name}-->`);
}

const statsHtml = renderStats();
const cardsHtml = renderCards();
const timelineHtml = renderTimeline();
const updHtml = renderUpd();
fill("upd", updHtml);
fill("stats", statsHtml);
fill("cards", cardsHtml);
fill("timeline", timelineHtml);
fill("bench", renderBench());

fs.writeFileSync(indexPath, html, "utf8");
const years = new Set(MODELS.map((m) => m.year)).size;
console.log(`prerender: wrote ${MODELS.length} model cards, ${years} timeline years, ${GAPS_COUNT} gaps and ${BENCH.length} benchmarks into index.html (registry ${models.updated || "undated"})`);
