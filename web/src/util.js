export const SEV = { Critical: "#e5484d", Major: "#f0883e", Minor: "#c8b28a", Advisory: "#8b93a7" };

export function fmtCh(m) {
  if (m == null) return "";
  const km = Math.floor(m / 1000), r = Math.round(m - km * 1000);
  return `${km}+${String(r).padStart(3, "0")}`;
}

export function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// CSV for the officer's register; a cell starting with = + - @ must not become a formula
export function csvCell(v) {
  let s = String(v ?? "");
  if (/^[=+\-@]/.test(s)) s = "'" + s;
  return `"${s.replace(/"/g, '""')}"`;
}

// pairs of documents that state the same fact: "bad" where the values differ or an observation cites both
export function docPairs(R) {
  const docs = new Set(Object.keys(R.documents)), pairs = new Map(), byKey = {};
  R.claims.filter(c => !c.key.startsWith("code_ref")).forEach(c => (byKey[c.key] ||= []).push(c));
  Object.values(byKey).forEach(cs => {
    const ds = [...new Set(cs.map(c => c.doc))].filter(d => docs.has(d));
    const agree = new Set(cs.map(c => String(c.value))).size === 1;
    for (let i = 1; i < ds.length; i++) { const k = [ds[0], ds[i]].sort().join("|"); pairs.set(k, pairs.get(k) === "bad" || !agree ? "bad" : "ok"); }
  });
  R.findings.forEach(f => {
    const ds = [...new Set(f.evidence.map(e => e.doc))].filter(d => docs.has(d));
    for (let i = 1; i < ds.length; i++) pairs.set([ds[0], ds[i]].sort().join("|"), "bad");
  });
  return pairs;
}

// statements that contradict each other: one line per observation whose evidence comes from two documents with different values
export function contradictions(R, max = 8) {
  const docs = new Set(Object.keys(R.documents)), out = [];
  for (const f of R.findings) {
    const ev = [...new Map(f.evidence.filter(e => docs.has(e.doc)).map(e => [e.doc, e])).values()];
    if (ev.length >= 2 && String(ev[0].value) !== String(ev[1].value))
      out.push({ id: f.id, what: f.title.split(": ")[0], a: ev[0], b: ev[1] });   // "IRC:SP:73" must not be cut
    if (out.length >= max) break;
  }
  return out;
}

// the observation used as the worked example: the first whose evidence sets two documents side by side
export function example(R) {
  const docs = Object.keys(R.documents);
  const two = f => { const d = [...new Set(f.evidence.map(e => e.doc))]; return d.length >= 2 && d.every(x => docs.includes(x)); };
  // a cross-document count reads at a glance, so prefer one; else any two-document observation
  const ex = R.findings.find(f => f.id.startsWith("XDC") && two(f)) || R.findings.find(two);
  return ex ? { ex, ev: [...new Map(ex.evidence.map(e => [e.doc, e])).values()].slice(0, 2) } : { ex: null, ev: [] };
}
