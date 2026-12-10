import "@fontsource-variable/fraunces/full.css";
import "@fontsource-variable/instrument-sans";
import "@fontsource-variable/jetbrains-mono";
import Lenis from "lenis";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { SEV, fmtCh, esc, csvCell, docPairs, example, contradictions } from "./util.js";

gsap.registerPlugin(ScrollTrigger);
if ("scrollRestoration" in history) history.scrollRestoration = "manual";
const $ = s => document.querySelector(s);
const FAMILY = { GEO: "IRC geometry", CHN: "Chainage integrity", GIS: "Alignment (KMZ)", CST: "Cost estimate",
  XDC: "Cross-document", INT: "Internal arithmetic", STD: "Standards" };
const OPTS = ["Pending", "Accepted", "Accepted with modification", "Rejected (not an issue)"];
const N = n => Number(n).toLocaleString("en-IN");
// a hosted review lives under ?job=<id>; without one the server reviews its local ./data folder
const JOB = new URLSearchParams(location.search).get("job");
const api = (path, q = {}) => `/api/${path}?${new URLSearchParams(JOB ? { ...q, job: JOB } : q)}`;

const lenis = new Lenis({ lerp: 0.16, smoothWheel: true });
lenis.on("scroll", ScrollTrigger.update);
gsap.ticker.add(t => lenis.raf(t * 1000));
gsap.ticker.lagSmoothing(0);
document.addEventListener("click", e => {
  const a = e.target.closest('a[href^="#"]'); if (!a) return;
  e.preventDefault(); lenis.scrollTo(a.getAttribute("href") === "#top" ? 0 : a.getAttribute("href"), { duration: 1.1 });
});

const res = await fetch(api("result"));
if (!res.ok) { location.replace("/upload.html"); await new Promise(() => {}); }   // no package yet: go and upload one
const [R, DEC0] = await Promise.all([res.json(), fetch(api("decisions")).then(r => r.json())]);
let DEC = DEC0, sel = R.findings[0]?.id, filter = new Set(Object.keys(SEV));
const S = R.stats, nChecks = Object.values(S.checks).reduce((a, b) => a + b, 0), nPass = Object.values(S.passed).reduce((a, b) => a + b, 0);
const [d0, d1] = R.corridor.design, lenKm = (d1 - d0) / 1000;
const pairs = docPairs(R), nBad = [...pairs.values()].filter(v => v === "bad").length;
const { ex, ev: exEv } = example(R);
const located = R.findings.filter(f => f.lat != null), glob = R.findings.filter(f => f.lat == null);

// ---------------------------------------------------------------- story copy, all from the result
$("#stats").innerHTML = [
  [N(nChecks), "checks run"], [S.findings, "observations"], [`${R.runtime_s} s`, "for the whole package"],
  [Object.keys(R.documents).length, "documents cross-read"],
].map(([b, s]) => `<div><b>${b}</b><span>${s}</span></div>`).join("");
const nDocs = Object.keys(R.documents).length;
const WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen",
  "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty"];
const word = WORDS[nDocs] || String(nDocs);
$("#n-docs").textContent = word;
$("h1 .l1").textContent = `${word[0].toUpperCase()}${word.slice(1)} witness${nDocs === 1 ? "" : "es"}.`;
$("#b2-title").textContent = `${S.claims} statements, read where they are printed`;
$("#b2-text").textContent = `Lengths, bridge counts, span arrangements and chainages appear in more than one document. ${pairs.size} pairs of documents state at least one fact in common, and each thread joins one pair.`;
$("#b3-title").textContent = `${nBad} pairs of witnesses contradict each other`;
$("#example").innerHTML = ex ? `<p class="ex-t">${esc(ex.title)}</p>
  <table>${exEv.map(e => `<tr><td class="d">${esc(e.doc)}</td><td>${esc(e.page ? `page ${e.page}` : (e.locator || "").replace("!", ", "))}</td><td class="v">${esc(String(e.value).replace(/ x /g, " × "))}</td></tr>`).join("")}</table>` : "";
$("#b4-title").textContent = `${N(nChecks)} checks. ${N(nChecks - nPass)} failed.`;
$("#b5-title").textContent = `${located.length} observations, pinned to the road`;
$("#b5-text").textContent = `The KMZ alignment, ${lenKm.toFixed(1)} km from ${fmtCh(d0)} to ${fmtCh(d1)}, with a kilometre stone every 5 km. A taller pin is a more serious observation. Click one to open its evidence.`;
$("#glob").innerHTML = `<h3>${glob.length} more apply to the whole project</h3><div class="gwrap">` + glob.map(f =>
  `<button class="gchip" data-id="${esc(f.id)}" title="${esc(f.title)}"><i class="dot" style="background:${SEV[f.severity]}"></i>${esc(f.id)}</button>`).join("") + "</div>";
$("#glob").addEventListener("click", e => { const c = e.target.closest(".gchip"); if (c) pick(c.dataset.id, true); });
$("#nav-meta").textContent = `${R.project.split(" Section")[0]} · ${JOB ? "hosted review" : "runs offline"}`;
if (JOB) {
  $("#foot-h").innerHTML = "Reviewed on this server.<br>Deleted after 24 hours.";
  $("#foot-p").textContent = "Your package was unpacked into a private folder for this review only. Keep this page's address to come back to it; anyone with the address can open it.";
}
$("#foot-meta").textContent = `${R.project}. Reviewed ${R.generated || ""}`.trim();

// the headline's testimony: real contradictions from this package, one at a time
const said = contradictions(R);
const val = e => esc(String(e.value).replace(/ x /g, " × ").slice(0, 22));
const line = c => `<span class="d">${esc(c.a.doc)}</span><b>${val(c.a)}</b><span class="ne">≠</span><span class="d">${esc(c.b.doc)}</span><b>${val(c.b)}</b><span class="w">${esc(c.what)}</span>`;
if (said.length) {
  const box = $("#testimony"), row = box.querySelector(".row");
  let k = 0; row.innerHTML = line(said[0]);
  if (said.length > 1 && !matchMedia("(prefers-reduced-motion: reduce)").matches) setInterval(() => {
    if (document.hidden || scrollY > innerHeight) return;
    row.classList.add("out");
    setTimeout(() => { k = (k + 1) % said.length; row.innerHTML = line(said[k]); row.classList.remove("out"); }, 260);
  }, 3200);
} else $("#testimony").remove();

// ---------------------------------------------------------------- the stage
const tag = $("#tag");
let tagKey = "";
function hover(h) {
  if (!h) { tag.classList.remove("on"); tagKey = ""; return; }
  tag.style.transform = `translate(${Math.min(h.x + 16, innerWidth - 340)}px, ${Math.min(h.y + 16, innerHeight - 120)}px)`;
  tag.classList.add("on");
  const key = h.doc || h.f.id;
  if (key === tagKey) return;           // same item: move the tag, keep its content
  tagKey = key;
  tag.innerHTML = h.doc ? `<div class="m">${esc(h.doc)}</div>${esc(h.title)}<div class="m">${h.facts} facts read · ${h.obs} observations cite it</div>`
    : `<div class="m">${esc(h.f.id)} · ${fmtCh(h.f.chainage_from)}</div>${esc(h.f.title)}`;
}
import("./stage.js").then(({ initStage }) => initStage({ R, onHover: hover, onPick: id => pick(id, true) })).then(s => {
  if (!s) return;
  // beat i is in full view when the page sits at stops[i]; between stops the camera travels
  const beatEls = [...document.querySelectorAll(".beat")];
  const stops = () => beatEls.map((el, i) => i === 0 ? 0 : el.classList.contains("beat--top") ? el.offsetTop : el.offsetTop + el.offsetHeight / 2 - innerHeight / 2);
  const toP = y => { const c = stops(); if (y <= c[0]) return 0; for (let i = 1; i < c.length; i++) if (y < c[i]) return i - 1 + (y - c[i - 1]) / (c[i] - c[i - 1]); return c.length - 1; };
  lenis.on("scroll", () => s.setProgress(toP(scrollY)));
  s.setProgress(toP(scrollY));
  ScrollTrigger.create({ trigger: "#story", start: "top top", end: "bottom 70%", onToggle: self => s.setLive(self.isActive) });
  // once the review panel covers the stage there is nothing to see, so stop drawing it
  ScrollTrigger.create({ trigger: "#review", start: "top 20%", end: "max", onToggle: self => s.setPaused(self.isActive) });
}).catch(() => document.body.classList.add("stage-failed"));

// each beat: one scrubbed timeline, in, hold, out (two tweens on the same element would fight)
const beats = gsap.utils.toArray(".beat");
beats.forEach((el, i) => {
  const tl = gsap.timeline({ scrollTrigger: { trigger: el, start: "top bottom", end: "bottom top", scrub: true } });
  if (i) tl.fromTo(el.children, { opacity: 0, y: 32 }, { opacity: 1, y: 0, stagger: 0.08, duration: 1, ease: "none" });
  tl.to({}, { duration: i ? 2 : 3 });
  if (i < beats.length - 1) tl.to(el.children, { opacity: 0, y: -32, stagger: 0.04, duration: 1, ease: "none" });
});
gsap.to(".stage-dim", { opacity: 0.86, ease: "none", scrollTrigger: { trigger: "#review", start: "top 95%", end: "top 30%", scrub: true } });

// ---------------------------------------------------------------- review
function chips() {
  $("#chips").innerHTML = Object.keys(SEV).map(k =>
    `<button class="chip ${filter.has(k) ? "on" : ""}" data-k="${k}"><i class="dot" style="background:${SEV[k]}"></i>${k}<span class="n">${S.by_severity[k] || 0}</span></button>`).join("");
}
$("#chips").addEventListener("click", e => {
  const b = e.target.closest(".chip"); if (!b) return;
  filter.has(b.dataset.k) ? filter.delete(b.dataset.k) : filter.add(b.dataset.k);
  if (!filter.size) Object.keys(SEV).forEach(k => filter.add(k));
  chips(); list();
});
function progress() {
  const n = R.findings.filter(f => DEC[f.id] && DEC[f.id].decision !== "Pending").length;
  $("#prog-text").textContent = `${n} of ${R.findings.length} decided`;
  $("#prog-bar").style.transform = `scaleX(${n / R.findings.length})`;
}
function list() {
  const F = R.findings.filter(f => filter.has(f.severity));
  $("#list").innerHTML = F.map(f => {
    const d = DEC[f.id]?.decision;
    return `<li tabindex="0" data-id="${esc(f.id)}" class="${f.id === sel ? "sel" : ""}">
      <i class="dot" style="background:${SEV[f.severity]}"></i><span class="id">${esc(f.id)}</span>
      ${f.chainage_from != null ? `<span class="km">${fmtCh(f.chainage_from)}</span>` : d && d !== "Pending" ? `<span class="ok">${esc(d.split(" ")[0])}</span>` : "<span></span>"}
      <span class="t">${esc(f.title)}</span></li>`;
  }).join("");
}
$("#list").addEventListener("click", e => { const li = e.target.closest("li"); if (li) pick(li.dataset.id); });
$("#list").addEventListener("keydown", e => {
  if (!["ArrowDown", "ArrowUp"].includes(e.key)) return;
  e.preventDefault();
  const items = [...$("#list").children], i = items.findIndex(li => li.dataset.id === sel);
  const nx = items[Math.min(Math.max(i + (e.key === "ArrowDown" ? 1 : -1), 0), items.length - 1)];
  if (nx) { pick(nx.dataset.id); $(`#list li[data-id="${nx.dataset.id}"]`).focus(); }
});
function evidence(e, i) {
  const head = `<div class="h"><b>${esc(e.doc)}</b> · ${esc(R.documents[e.doc]?.title || "")}${e.page ? ` · page ${e.page}` : ""}
    ${e.locator ? `<br>${esc(e.locator)}` : ""}<div class="v">${esc(String(e.raw ?? e.value).slice(0, 140))}</div></div>`;
  const style = `style="animation-delay:${i * 60}ms"`;
  const isPdf = (R.documents[e.doc]?.file || "").toLowerCase().endsWith(".pdf");
  if (e.page && isPdf) {
    const q = new URLSearchParams({ doc: e.doc, page: e.page, needle: String(e.raw || "").slice(0, 60) });
    return `<div class="ev" ${style}>${head}<img loading="lazy" alt="${esc(e.doc)} page ${e.page}, cited value highlighted" src="${api("evidence", Object.fromEntries(q))}"></div>`;
  }
  const m = /^(.+?)!(?:row\s*(\d+)|[A-Z]+(\d+))/.exec(e.locator || "");
  if (m && (e.doc === "COST" || e.doc === "CURVE")) {
    const id = `xl-${i}`, q = new URLSearchParams({ doc: e.doc, sheet: m[1], row: m[2] || m[3] });
    fetch(api("excel", Object.fromEntries(q))).then(r => r.json()).then(x => {
      const el = document.getElementById(id); if (!el || !x.rows) return;
      el.innerHTML = `<table>${x.rows.map(r => `<tr class="${r.cited ? "cited" : ""}"><td>${r.row}</td>${r.cells.map(c => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</table>`;
    });
    return `<div class="ev" ${style}>${head}<div id="${id}"></div></div>`;
  }
  return `<div class="ev" ${style}>${head}</div>`;
}
function detail() {
  const f = R.findings.find(x => x.id === sel); if (!f) return;
  const cur = DEC[f.id] || {};
  $("#detail").innerHTML = `
    <div class="meta"><span class="sev" style="color:${SEV[f.severity]}">${f.severity}</span><span class="mono">${esc(f.id)}</span>${esc(f.category)} · confidence ${Math.round(f.confidence * 100)}%
      ${f.chainage_from != null ? `<span class="km">${fmtCh(f.chainage_from)}</span>${f.basis === "existing" ? ` existing ch., about design ${fmtCh(f.design_ch)}` : ""}` : ""}</div>
    <h3>${esc(f.title)}</h3>
    <p class="desc">${esc(f.description)}</p>
    <div class="ba"><div><b>Requirement</b>${esc(f.requirement || "Not stated")}</div><div><b>Suggested action</b>${esc(f.action || "Not stated")}</div></div>
    <div class="evs">${f.evidence.slice(0, 6).map(evidence).join("")}</div>
    <div class="decide">${OPTS.map(o => `<button class="chip ${(cur.decision || "Pending") === o ? "on " + o.split(" ")[0] : ""}" data-o="${esc(o)}">${esc(o)}</button>`).join("")}
      <span class="saved">${cur.at ? `saved ${esc(cur.at)}` : ""}</span>
      <textarea id="remarks" placeholder="Remarks for the register" maxlength="2000">${esc(cur.remarks || "")}</textarea></div>`;
}
$("#detail").addEventListener("click", async e => {
  const b = e.target.closest(".decide .chip"); if (!b) return;
  const r = await fetch(api("decisions"), { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id: sel, decision: b.dataset.o, remarks: $("#remarks").value }) });
  if (r.ok) { DEC = await r.json(); detail(); list(); progress(); }
});
function pick(id, scroll) {
  sel = id; list(); detail();
  if (scroll) lenis.scrollTo("#review", { duration: 1.4 });
}
$("#download").addEventListener("click", () => {
  const head = ["ID", "Severity", "Category", "Observation", "Details", "Chainage", "Evidence", "Requirement", "Action", "Officer decision", "Officer remarks"];
  const rows = R.findings.map(f => [f.id, f.severity, f.category, f.title, f.description, fmtCh(f.chainage_from),
    f.evidence.slice(0, 6).map(e => `${e.doc} p.${e.page || "-"} ${e.locator}: ${String(e.raw).slice(0, 60)}`).join("; "),
    f.requirement, f.action, DEC[f.id]?.decision || "Pending", DEC[f.id]?.remarks || ""]);
  const csv = "﻿" + [head, ...rows].map(r => r.map(csvCell).join(",")).join("\r\n");
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([csv], { type: "text/csv" })),
    download: "DPR_Review_Observations_with_decisions.csv" });
  a.click(); URL.revokeObjectURL(a.href);
});
chips(); list(); detail(); progress();

// ---------------------------------------------------------------- method
$("#cov-title").textContent = `${N(nPass)} of ${N(nChecks)} checks passed. The ${N(nChecks - nPass)} that did not are the observations.`;
$("#families").innerHTML = Object.entries(FAMILY).sort((a, b) => (S.checks[b[0]] || 0) - (S.checks[a[0]] || 0)).map(([k, name]) => {
  const n = S.checks[k] || 0, p = S.passed[k] || 0;
  return `<div class="fam"><span>${name}</span><span class="bar"><i style="--w:${n ? p / n : 0}"></i></span><span class="n">${N(p)} / ${N(n)}</span></div>`;
}).join("");
const w = S.by_severity;
$("#indicators").innerHTML = [
  [(10 * S.findings / lenKm).toFixed(1), "observations per 10 km"],
  [10 * (w.Critical || 0) + 3 * (w.Major || 0) + (w.Minor || 0), "weighted deficiency index, Critical 10, Major 3, Minor 1"],
  [`${(100 * nPass / nChecks).toFixed(1)}%`, "of checks passed"],
].map(([b, s]) => `<div><b>${b}</b><span>${s}</span></div>`).join("");
$("#steps").innerHTML = [["Extract", "every value with its document, page or cell, and the text as printed"],
  ["Normalise", "chainages to metres on one counting basis, existing mapped to design"],
  ["Verify", "fixed rules across documents, IRC geometry, the KMZ alignment"],
  ["Explain", "evidence, requirement, suggested action, severity"],
  ["Decide", "the officer accepts, modifies or rejects, and the register records it"]].map(([b, s]) =>
  `<li><span class="k"></span><div><b>${b}</b><span>${s}</span></div></li>`).join("");
ScrollTrigger.batch(".reveal", { start: "top 85%", once: true, onEnter: els => gsap.to(els, { opacity: 1, y: 0, stagger: 0.1, duration: 0.6, ease: "power2.out" }) });
