"""Accuracy assessment by mutation testing (seeded-error injection).

There is no labelled 'answer key' of DPR errors, so we create one: take the
real sample package, inject a known error of a known type at a random site,
re-run the full review, and check whether a NEW observation of the expected
rule family appears. Repeating this many times per error type measures recall
(detection rate) per type. Precision on the real, un-mutated package is
measured separately by manual verification of every baseline observation
(results are written to output/evaluation.json).

    python -m pathsaakshi.evaluate data output/evaluation.json
"""
from __future__ import annotations

import copy
import json
import random
import re
import sys
import time
from contextlib import ExitStack
from unittest import mock

from . import chainage as ch
from . import extract_data as D
from .corpus import Corpus, Line
from .pipeline import run


class MutCorpus(Corpus):
    """A corpus whose text lines can be edited in memory (shares the parsed PDFs)."""

    def __init__(self, base: Corpus, doc: str, new_lines: list[Line]):
        self.__dict__.update(base.__dict__)
        self._lines = dict(base._lines)
        self._lines[doc] = new_lines


def _section_idx(lines, start, end):
    s_re, e_re = re.compile(start, re.I), re.compile(end, re.I)
    for i, ln in enumerate(lines):
        if "....." not in ln.text and s_re.search(ln.text):
            for j in range(i + 1, len(lines)):
                if e_re.search(lines[j].text):
                    return i + 1, j
            return i + 1, len(lines)
    return None


# --------------------------------------------------------------------------- text mutations
def m_replace(doc, start, end, line_re, fn, expect, desc, skip_first=0, pred=None):
    """Pick a random line in a section matching line_re and replace it with fn(text)."""
    def op(base: Corpus, rng: random.Random):
        lines = list(base.lines(doc))
        sec = _section_idx(lines, start, end)
        if not sec:
            return None
        cand = [i for i in range(*sec) if re.match(line_re, lines[i].text)
                and (pred is None or pred(lines, i))][skip_first:]
        if not cand:
            return None
        i = rng.choice(cand)
        new = fn(lines[i].text, rng)
        if new is None or new == lines[i].text:
            return None
        lines[i] = Line(lines[i].page, new)
        return MutCorpus(base, doc, lines), f"{doc} p.{lines[i].page}: '{base.lines(doc)[i].text}' â†’ '{new}'"
    return dict(op=op, expect=expect, desc=desc, kind="text")


def m_delete_row(doc, start, end, expect, desc):
    def op(base, rng):
        lines = list(base.lines(doc))
        sec = _section_idx(lines, start, end)
        if not sec:
            return None
        cand = [i for i in range(*sec) if re.match(r"^\d{1,3}\.?$", lines[i].text) and i + 1 < len(lines)
                and ch.is_chainage(lines[i + 1].text.split(" ")[0])]
        if len(cand) < 2:
            return None
        i = rng.choice(cand)
        removed = lines[i + 1].text
        del lines[i:i + 2]
        return MutCorpus(base, doc, lines), f"{doc}: deleted row at {removed}"
    return dict(op=op, expect=expect, desc=desc, kind="text")


def _bump_int(t, rng):
    m = re.match(r"^(\d+)(.*)$", t)
    if not m:
        return None
    v = int(m.group(1)) + rng.choice([-2, -1, 1, 2])
    if v < 0:
        return None
    return f"{v:0{len(m.group(1))}d}{m.group(2)}"


def _shift_ch(delta):
    def f(t, rng):
        v = ch.parse(t)
        return ch.fmt(v + delta) if v is not None else None
    return f


def _km_typo(t, rng):
    v = ch.parse(t)
    if v is None:
        return None
    return ch.fmt(v - rng.choice([3000, 5000, 9000]))   # e.g. 33+330 typed as 24+330


TEXT_MUTATIONS = {
    "Summary-table count changed (DPR Table 6-2)": m_replace(
        "DPR", r"^Table 6-2 Key Features", r"^Figure 6\.1", r"^\d{2} Nos\.$", _bump_int, ["XDC", "INT"],
        "A structure count in the DPR key-features table is altered"),
    "Schedule total changed (Sch-A Sec. 10)": m_replace(
        "SCH-A", r"^10\. Total number of structures", r"^11\. Bus bays", r"^\d{2}$", _bump_int, ["XDC", "INT"],
        "A declared structure total in Schedule A is altered"),
    "Land-use length wrong (Sch-A Sec. 2)": m_replace(
        "SCH-A", r"^2\. Land", r"^A\. Built-up", r"^\d{3,4}$",
        lambda t, r: str(int(t) + r.choice([-60, -25, 25, 60])), ["CHN"], "A segment length no longer equals To âˆ’ From"),
    "RoW chainage shifted (Sch-A Annex-II)": m_replace(
        "SCH-A", r"^Right of Way \(RoW\)", r"^PROW is attached", r"^\d{3}\+\d{3}$", _shift_ch(40), ["CHN"],
        "A RoW boundary chainage is mistyped by 40 m", skip_first=1),
    "Junction chainage typo (Sch-A Sec. C)": m_replace(
        "SCH-A", r"^C\. Details of connecting road", r"^2\. Land", r"^\d{3}\+\d{3}$", _km_typo, ["CHN"],
        "A junction chainage has a wrong km digit", skip_first=1),
    "Row deleted from structure list (Sch-B VUP)": m_delete_row(
        "SCH-B", r"^2\.9\.2 Vehicle Underpasses", r"^2\.9\.3", ["XDC", "INT"],
        "One VUP is dropped from Schedule B's list"),
    "Row deleted from structure list (Sch-B PUP)": m_delete_row(
        "SCH-B", r"^2\.9\.5 Cattle/ Pedestrian Underpasses", r"^2\.9\.[6-9]", ["XDC", "INT"],
        "One PUP is dropped from Schedule B's list"),
    "Bridge span changed (Sch-B new major bridges)": m_replace(
        "SCH-B", r"^A\. Major Bridges \(Main Carriageway\)", r"^B\. Minor Bridges", r"^\d+ x \d+\.\d+$",
        lambda t, r: re.sub(r"x (\d+\.\d+)", lambda m: f"x {float(m.group(1)) + r.choice([-5, 5, 10]):.2f}", t),
        ["CST"], "Span arrangement in Schedule B no longer matches the priced bridge"),
    "Pavement thickness changed (DPR Table 6-6)": m_replace(
        "DPR", r"^Table 6-6 Proposed Pavement", r"^Subgrade", r"^\d+ mm$",
        lambda t, r: f"{int(t.split()[0]) + r.choice([-10, 10, 20])} mm", ["XDC"],
        "A main-carriageway pavement layer thickness differs from the pavement design report",
        pred=lambda L, i: not re.match(r"^\d+ mm$", L[i - 1].text)),   # MCW column = first value after label
    "Lane configuration mislabelled (Sch-A Annex-I)": m_replace(
        "SCH-A", r"^Existing Lane Configuration", r"^Total Length", r"^Two-Lane \+ PS$",
        lambda t, r: "Four-Lane", ["XDC"], "A two-lane stretch is labelled four-lane"),
}


# --------------------------------------------------------------------------- data mutations
def d_mutation(target, fn, expect, desc):
    def op(base, rng, cache):
        src = cache["recap"]["RECAP (HAM)"] if target == "recap" else cache[target]
        data = copy.deepcopy(src)
        note = fn(data, rng)
        if note is None:
            return None
        return {target: data}, note
    return dict(op=op, expect=expect, desc=desc, kind="data")


def _recap_item(data, rng):
    it = rng.choice(data["items"])
    delta = rng.choice([1e5, 5e6, -2e6])
    it["amount"] += delta
    it["crore"] = it["amount"] / 1e7 if it["crore"] is not None else None
    return f"RECAP row {it['row']} amount changed by {delta:+,.0f} without updating the total"


def _curve_radius(data, rng):
    cs = [e for e in data if e["type"] == "Curve" and e["speed"]]
    e = rng.choice(cs)
    rmin = e["speed"] ** 2 / (127 * 0.22)
    e["radius"] = round(rmin * rng.uniform(0.55, 0.9), 1)
    return f"Curve {e['number']} radius set to {e['radius']} m (< {rmin:.0f} m for {e['speed']:.0f} km/h)"


def _curve_gap(data, rng):
    i = rng.randrange(1, len(data))
    data[i]["start"] += rng.choice([1.5, 5.0, -3.0])
    return f"Element {data[i]['no']} start station shifted (alignment discontinuity)"


def _kmz_drop(data, rng):
    i = rng.randrange(5, len(data) - 5)
    del data[i:i + 3]
    return f"3 chainage markers removed after {data[i - 1]['name']}"


def _vc_k(data, rng):
    cs = [v for v in data if v["k"] and v["k_ssd"] and "crest" in v["kind"].lower()]
    v = rng.choice(cs)
    v["k"] = round(v["k_ssd"] * rng.uniform(0.5, 0.9), 1)
    return f"Crest curve at {v['raw_pvi']} K reduced to {v['k']}"


DATA_MUTATIONS = {
    "Cost recap item changed, total not updated": d_mutation("recap", _recap_item, ["CST"],
                                                              "A sub-estimate amount no longer adds up to the total"),
    "Horizontal curve radius below IRC minimum": d_mutation("hcr", _curve_radius, ["GEO"],
                                                            "A curve radius is set below VÂ²/127(e+f)"),
    "Alignment station discontinuity": d_mutation("hcr", _curve_gap, ["GEO"],
                                                  "Consecutive alignment elements no longer join"),
    "Crest curve K below SSD requirement": d_mutation("vcr", _vc_k, ["GEO"],
                                                      "A crest vertical curve is too short for stopping sight distance"),
    "GIS chainage markers missing": d_mutation("kmz", _kmz_drop, ["GIS"],
                                               "Chainage markers are missing in the alignment KMZ"),
}


def _sig(f):
    # title + description: a mutation that changes the values reported in an existing
    # observation (e.g. a third conflicting count) is a detection too.
    return f["rule_id"] + "|" + f["title"] + "|" + f["description"]


def evaluate(data_dir="data", trials=8, seed=7, verbose=True):
    rng = random.Random(seed)
    base = Corpus(data_dir)
    t0 = time.time()
    # cache the expensive structured inputs once
    cache = dict(hcr=D.horizontal_curves(base), vcr=D.vertical_curves(base), kmz=D.kmz_markers(base),
                 err=D.excel_error_cells(base), bridges=D.cost_bridges(base),
                 recap={s: D.recap(base, s) for s in ("RECAP (HAM)", "RECAP (EPC)")})

    def patched(over: dict):
        st = ExitStack()
        rc = over.get("recap")
        st.enter_context(mock.patch.object(D, "horizontal_curves", lambda c: copy.deepcopy(over.get("hcr", cache["hcr"]))))
        st.enter_context(mock.patch.object(D, "vertical_curves", lambda c: copy.deepcopy(over.get("vcr", cache["vcr"]))))
        st.enter_context(mock.patch.object(D, "kmz_markers", lambda c: copy.deepcopy(over.get("kmz", cache["kmz"]))))
        st.enter_context(mock.patch.object(D, "excel_error_cells", lambda c: cache["err"]))
        st.enter_context(mock.patch.object(D, "cost_bridges", lambda c: copy.deepcopy(cache["bridges"])))
        st.enter_context(mock.patch.object(
            D, "recap", lambda c, s: copy.deepcopy(rc if (rc and s == "RECAP (HAM)") else cache["recap"][s])))
        return st

    with patched({}):
        baseline = run(data_dir, None, verbose=False, corpus=base)
    base_sigs = {_sig(f) for f in baseline["findings"]}
    results = {}
    for name, m in {**TEXT_MUTATIONS, **DATA_MUTATIONS}.items():
        rows = []
        tries = 0
        while len(rows) < trials and tries < trials * 4:
            tries += 1
            if m["kind"] == "text":
                out = m["op"](base, rng)
                if not out:
                    continue
                corp, note = out
                with patched({}):
                    res = run(data_dir, None, verbose=False, corpus=corp)
            else:
                out = m["op"](base, rng, cache)
                if not out:
                    continue
                over, note = out
                key = next(iter(over))
                with patched({key: over[key]}):
                    res = run(data_dir, None, verbose=False, corpus=base)
            new = [f for f in res["findings"] if _sig(f) not in base_sigs]
            hit = [f for f in new if f["rule_id"].split("-")[0] in m["expect"]]
            rows.append(dict(mutation=note, detected=bool(hit),
                             by=[f["id"] + ": " + f["title"][:90] for f in hit][:2],
                             collateral=len(new) - len(hit)))
        det = sum(r["detected"] for r in rows)
        results[name] = dict(description=m["desc"], expected_rules=m["expect"], trials=len(rows), detected=det,
                             recall=round(det / len(rows), 3) if rows else None, samples=rows)
        if verbose:
            print(f"{name:52s} {det:>2}/{len(rows):<2} detected")
    total = sum(r["trials"] for r in results.values())
    det = sum(r["detected"] for r in results.values())
    summary = dict(seed=seed, trials_per_type=trials, mutation_types=len(results), total_trials=total,
                   total_detected=det, overall_recall=round(det / total, 3) if total else None,
                   baseline_findings=len(baseline["findings"]), runtime_s=round(time.time() - t0, 1))
    if verbose:
        print(f"\nOVERALL: {det}/{total} injected errors detected (recall {summary['overall_recall']:.1%}) "
              f"in {summary['runtime_s']} s")
    return dict(summary=summary, results=results)


if __name__ == "__main__":
    data = sys.argv[1] if len(sys.argv) > 1 else "data"
    out = sys.argv[2] if len(sys.argv) > 2 else "output/evaluation.json"
    r = evaluate(data)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(r, fh, indent=1)
