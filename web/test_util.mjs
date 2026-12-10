// Checks the logic behind the story's headline numbers. Run: node web/test_util.mjs
import assert from "node:assert/strict";
import { docPairs, example, contradictions, csvCell, fmtCh } from "./src/util.js";

const ev = (doc, value) => ({ doc, value, page: 1, locator: "", raw: String(value) });
const R = {
  documents: { DPR: {}, "SCH-B": {}, COST: {} },
  claims: [
    { key: "length", doc: "DPR", value: 48.5 }, { key: "length", doc: "SCH-B", value: 48.5 },     // agree
    { key: "culverts", doc: "DPR", value: 42 }, { key: "culverts", doc: "COST", value: 41 },     // disagree
    { key: "code_ref.x", doc: "DPR", value: "a" }, { key: "code_ref.x", doc: "COST", value: "b" }, // code refs are ignored
  ],
  findings: [
    { id: "CST-SPAN-01", title: "Bridge: spans differ", evidence: [ev("COST", "2 x 25"), ev("SCH-B", "2 x 40")] },
    { id: "XDC-CNT-01", title: "Box culverts: counts differ", evidence: [ev("SCH-B", 41), ev("DPR", 42), ev("DPR", 42)] },
    { id: "INT-01", title: "One document only", evidence: [ev("DPR", 1)] },
  ],
};

const pairs = docPairs(R);
assert.equal(pairs.get("DPR|SCH-B"), "bad", "a pair an observation cites counts as disagreeing even if a shared fact agrees");
assert.equal(pairs.get("COST|DPR"), "bad", "different values for the same fact");
assert.equal(pairs.get("COST|SCH-B"), "bad");
assert.equal(pairs.size, 3);
assert.equal(docPairs({ ...R, findings: [] }).get("DPR|SCH-B"), "ok", "same value in both documents agrees");

assert.equal(example(R).ex.id, "XDC-CNT-01", "a cross-document count is preferred as the worked example");
assert.deepEqual(example(R).ev.map(e => e.doc), ["SCH-B", "DPR"], "one piece of evidence per document");
assert.equal(example({ ...R, findings: [R.findings[2]] }).ex, null);

const c = contradictions(R);
assert.deepEqual(c.map(x => [x.id, x.what]), [["CST-SPAN-01", "Bridge"], ["XDC-CNT-01", "Box culverts"]]);

assert.equal(csvCell("=1+1"), `"'=1+1"`);
assert.equal(fmtCh(25540), "25+540");
console.log("web util tests passed");
