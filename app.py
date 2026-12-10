"""PathSaakshi – officer review dashboard.

    cd D:\\nhai
    .venv\\Scripts\\python.exe -m streamlit run app.py
"""
from __future__ import annotations

import html
import io
import json
import re
import time
from pathlib import Path

import openpyxl
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from pathsaakshi import chainage as ch
from pathsaakshi.corpus import Corpus
from pathsaakshi.pipeline import run
from pathsaakshi.report import _cell

ROOT = Path(__file__).parent
DATA = ROOT / "data"
OUT = ROOT / "output"
DECISIONS = OUT / "officer_decisions.json"
# Severity colours: semantic, toned to sit on the graphite ramp
SEV = {"Critical": "#B42318", "Major": "#B54708", "Minor": "#A16207", "Advisory": "#667085"}
FAMILY = {"XDC": "Cross-document", "INT": "Internal arithmetic", "CHN": "Chainage integrity",
          "STD": "Standards", "GEO": "IRC geometry", "GIS": "Alignment (KMZ)", "CST": "Cost estimate"}
INK, MUTED, HAIR = "#1F4E79", "#737373", "#E4E4E7"
FONT = "'Segoe UI', system-ui, sans-serif"
e = html.escape

st.set_page_config(page_title="PathSaakshi · DPR review", layout="wide", page_icon=":material/route:")
st.markdown("""<style>
.block-container{padding-top:2rem;padding-bottom:4rem;max-width:1560px}
h1,h2,h3,h4{font-weight:500 !important;letter-spacing:0}
.meta{color:#737373;font-size:12px;font-family:'Cascadia Mono',Consolas,monospace}
.note{color:#525252;font-size:13px;border-left:2px solid #1F4E79;padding:4px 0 4px 12px;margin:4px 0 20px}
.cards{display:grid;grid-template-columns:1.4fr 1fr 1fr 1fr;gap:12px;margin-bottom:24px}
.card{background:#fff;border:1px solid #E4E4E7;border-radius:12px;padding:16px 20px}
.card .l{color:#525252;font-size:13px}
.card .v{font-size:30px;font-weight:500;line-height:1.1;margin:8px 0 6px;font-variant-numeric:tabular-nums}
.card .s{color:#737373;font-size:12px}
.dot{display:inline-block;width:8px;height:8px;border-radius:4px;margin:0 4px 0 10px}
.dot:first-child{margin-left:0}
.sev{display:inline-block;font-size:12px;font-weight:600;padding:2px 8px;border-radius:6px;border:1px solid currentColor}
.km{display:inline-block;font-family:'Cascadia Mono',Consolas,monospace;font-size:12px;line-height:16px;
    background:#fff;color:#171717;border:1px solid #D4D4D8;border-top:4px solid #E8B500;border-radius:6px 6px 4px 4px;
    padding:2px 8px;font-variant-numeric:tabular-nums;white-space:nowrap}
.ev{background:#fff;border:1px solid #E4E4E7;border-radius:12px;padding:12px 16px;margin-bottom:8px}
.ev .d{font-size:13px;color:#525252}
.ev .val{font-family:'Cascadia Mono',Consolas,monospace;font-size:14px;color:#171717;margin-top:6px;word-break:break-word}
.ev .n{font-size:12px;color:#737373;margin-top:4px}
.fam{display:grid;grid-template-columns:160px 1fr 96px;align-items:center;gap:12px;height:36px;font-size:13px}
.fam .bar{height:6px;background:#F4F4F5;border-radius:3px;overflow:hidden;display:flex}
.fam .bar i{display:block;height:6px}
.fam .n{font-family:'Cascadia Mono',Consolas,monospace;font-size:12px;color:#525252;text-align:right}
</style>""", unsafe_allow_html=True)


def km(x) -> str:
    """Chainage drawn as a kilometre stone: the one signature detail of this screen."""
    return f'<span class="km">{e(ch.fmt(x))}</span>' if x is not None else ""


# ------------------------------------------------------------------ data
@st.cache_resource(show_spinner=False)
def corpus() -> Corpus:
    return Corpus(DATA)


@st.cache_data(show_spinner=False)
def load_result(stamp: float) -> dict:
    f = OUT / "findings.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    return run(DATA, OUT, verbose=False)


def decisions() -> dict:
    return json.loads(DECISIONS.read_text(encoding="utf-8")) if DECISIONS.exists() else {}


def save_decision(fid: str, decision: str, remarks: str):
    d = decisions()
    d[fid] = dict(decision=decision, remarks=remarks, at=time.strftime("%Y-%m-%d %H:%M"))
    OUT.mkdir(exist_ok=True)
    DECISIONS.write_text(json.dumps(d, indent=1), encoding="utf-8")


@st.cache_data(show_spinner=False)
def excel_rows(path: str, sheet: str, row: int, around: int = 2) -> pd.DataFrame:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[sheet]
    lo = max(1, row - around)
    data = []
    for i, r in enumerate(ws.iter_rows(min_row=lo, max_row=row + around, values_only=True), start=lo):
        vals = list(r)
        while vals and vals[-1] is None:
            vals.pop()
        data.append([f"{'› ' if i == row else ''}{i}"] + ["" if v is None else str(v)[:28] for v in vals[:16]])
    width = max(len(x) for x in data)
    data = [x + [""] * (width - len(x)) for x in data]
    return pd.DataFrame(data, columns=["Row"] + [openpyxl.utils.get_column_letter(i + 1) for i in range(width - 1)])


def plot_layout(fig, h):
    fig.update_layout(height=h, margin=dict(l=8, r=8, t=8, b=8), plot_bgcolor="#fff", paper_bgcolor="#fff",
                      font=dict(family=FONT, size=12, color="#525252"),
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, font=dict(size=12)))
    fig.update_xaxes(gridcolor="#F4F4F5", zeroline=False, linecolor=HAIR, tickfont=dict(family="Consolas", color=MUTED))
    fig.update_yaxes(gridcolor="#F4F4F5", zeroline=False, tickfont=dict(color=MUTED))
    return fig


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown("#### PathSaakshi")
    st.caption("Evidence-first DPR cross-checker")
    if st.button("Run full review", icon=":material/play_arrow:", type="primary", width="stretch"):
        with st.spinner("Reading every document and running all checks"):
            run(DATA, OUT, verbose=False)
        st.cache_data.clear()
    stamp = (OUT / "findings.json").stat().st_mtime if (OUT / "findings.json").exists() else 0
    R = load_result(stamp)
    st.divider()
    sev_sel = st.pills("Severity", list(SEV), selection_mode="multi", default=list(SEV))
    cats = sorted({f["category"] for f in R["findings"]})
    cat_sel = st.multiselect("Category", cats, placeholder="All categories") or cats
    q = st.text_input("Search", placeholder="culvert, 25+540, SP:84")
    st.divider()
    st.caption(f"Generated {R['generated']} in {R['runtime_s']} s · runs offline, no document leaves this machine")

DEC = decisions()
F = [f for f in R["findings"] if f["severity"] in sev_sel and f["category"] in cat_sel
     and (not q or q.lower() in (f["title"] + f["description"] + json.dumps(f["evidence"])).lower())]
s = R["stats"]
d0, d1 = R["corridor"]["design"]
length_km = (d1 - d0) / 1000
n_checks, n_pass = sum(s["checks"].values()), sum(s["passed"].values())
reviewed = sum(1 for f in R["findings"] if f["id"] in DEC)

# ------------------------------------------------------------------ header
st.markdown(f"## DPR review · {e(R['project'])}")
st.markdown(f'<div class="meta">Design chainage {e(ch.fmt(d0))} – {e(ch.fmt(d1))} · {length_km:.3f} km · '
            f'{len(R["documents"])} documents</div>', unsafe_allow_html=True)
st.markdown('<div class="note">Machine-generated observations for the appraising officer. Each one comes from a fixed '
            'rule and cites the document, page or cell and the value it relies on. Nothing is final until you accept it.'
            '</div>', unsafe_allow_html=True)
sev_line = "".join(f'<span class="dot" style="background:{c}"></span>{s["by_severity"].get(k, 0)} {k.lower()}'
                   for k, c in SEV.items())
st.markdown(f"""<div class="cards">
<div class="card"><div class="l">Observations</div><div class="v">{s['findings']}</div><div class="s">{sev_line}</div></div>
<div class="card"><div class="l">Checks passed</div><div class="v">{n_pass:,}</div>
  <div class="s">of {n_checks:,} run · {n_pass / max(n_checks, 1):.1%}</div></div>
<div class="card"><div class="l">Officer reviewed</div><div class="v">{reviewed}</div><div class="s">of {s['findings']} observations</div></div>
<div class="card"><div class="l">Facts read</div><div class="v">{s['claims'] + s['hcr'] + s['vcr'] + s['kmz_markers']:,}</div>
  <div class="s">{s['claims']} claims · {s['hcr'] + s['vcr']} curve elements · {s['kmz_markers']} GIS markers</div></div>
</div>""", unsafe_allow_html=True)

tab_obs, tab_cor, tab_claims, tab_cov = st.tabs(["Observations", "Corridor", "Claim graph", "Coverage and method"])


# ------------------------------------------------------------------ evidence
def show_evidence(ev: dict):
    c = corpus()
    where = f"{c.title(ev['doc'])}" + (f" · page {ev['page']}" if ev.get("page") else "")
    st.markdown(f'<div class="ev"><div class="d"><b>{e(ev["doc"])}</b> · {e(where)}'
                f'{" · " + e(ev["locator"]) if ev.get("locator") else ""}</div>'
                f'<div class="val">{e(str(ev.get("raw") or ev.get("value"))[:160])}</div>'
                f'{"<div class=n>" + e(ev["note"][:200]) + "</div>" if ev.get("note") else ""}</div>',
                unsafe_allow_html=True)
    if ev.get("page") and c.has(ev["doc"]) and str(c.paths[ev["doc"]]).lower().endswith(".pdf"):
        png = c.render_evidence(ev["doc"], int(ev["page"]), str(ev.get("raw") or "")[:60])
        if png:
            st.image(png, caption=f"{c.filename(ev['doc'])}, page {ev['page']}, value highlighted", width="stretch")
    elif ev["doc"] in ("COST", "CURVE") and c.has(ev["doc"]):
        m = re.match(r"(.+?)!(?:row\s*(\d+)|[A-Z]+(\d+))", ev.get("locator", ""))
        if m:
            sheet, row = m.group(1), int(m.group(2) or m.group(3))
            try:
                st.dataframe(excel_rows(str(c.paths[ev["doc"]]), sheet, row), hide_index=True, width="stretch")
                st.caption(f"{c.filename(ev['doc'])} › {sheet.strip()} › row {row} (marked ›)")
            except Exception as ex:  # odd sheet names; the citation above still stands
                st.caption(f"Preview unavailable: {ex}")


# ------------------------------------------------------------------ observations
with tab_obs:
    if not F:
        st.info("No observations match the filters")
    else:
        df = pd.DataFrame([dict(ID=f["id"], Severity=f["severity"], Observation=f["title"],
                                Chainage=(ch.fmt(f["chainage_from"]) if f.get("chainage_from") else ""),
                                Officer=DEC.get(f["id"], {}).get("decision", "Pending")) for f in F])
        styled = df.style.map(lambda v: f"color:{SEV[v]};font-weight:600", subset=["Severity"])
        left, right = st.columns([1, 1.1], gap="large")
        with left:
            pick = st.dataframe(styled, hide_index=True, width="stretch", height=620, on_select="rerun",
                                selection_mode="single-row",
                                column_config={"Observation": st.column_config.TextColumn(width="large"),
                                               "ID": st.column_config.TextColumn(width=96)})
            sel = pick.selection.rows[0] if pick.selection.rows else 0
        f = F[sel]
        with right:
            loc = ""
            if f.get("chainage_from") is not None:
                loc = km(f["chainage_from"])
                if f.get("basis") == "existing":
                    loc += f' <span class="meta">existing chainage, about design {e(ch.fmt(f["design_ch"]))}</span>'
            st.markdown(f'<span class="sev" style="color:{SEV[f["severity"]]}">{e(f["severity"])}</span> '
                        f'<span class="meta">&nbsp;{e(f["id"])} · {e(f["category"])} · confidence '
                        f'{f["confidence"]:.0%}</span>', unsafe_allow_html=True)
            st.markdown(f"#### {e(f['title'])}")
            if loc:
                st.markdown(loc, unsafe_allow_html=True)
            st.write(f["description"])
            st.markdown(f"**Basis** · {e(f['requirement'] or '—')}")
            st.markdown(f"**Suggested action** · {e(f['action'] or '—')}")
            with st.form(f"dec_{f['id']}", border=True):
                cur = DEC.get(f["id"], {})
                opts = ["Pending", "Accepted", "Accepted with modification", "Rejected (not an issue)"]
                d = st.radio("Officer decision", opts, horizontal=True,
                             index=opts.index(cur.get("decision", "Pending")))
                rmk = st.text_area("Remarks", cur.get("remarks", ""), height=72)
                if st.form_submit_button("Save decision", type="primary"):
                    save_decision(f["id"], d, rmk)
                    st.rerun()
                if cur.get("at"):
                    st.caption(f"Last saved {cur['at']}")
        evs = f["evidence"]
        st.markdown(f"##### Evidence · {len(evs)} source{'s' if len(evs) != 1 else ''}")
        cols = st.columns(min(3, len(evs)) or 1, gap="medium")
        for i, ev in enumerate(evs[:9]):
            with cols[i % len(cols)]:
                show_evidence(ev)
        rows = []
        for f2 in R["findings"]:
            dd = DEC.get(f2["id"], {})
            rows.append({k: _cell(v) for k, v in dict(
                ID=f2["id"], Severity=f2["severity"], Category=f2["category"], Observation=f2["title"],
                Details=f2["description"], Chainage=ch.fmt(f2["chainage_from"]) if f2.get("chainage_from") else "",
                Evidence="; ".join(f"{x['doc']} p.{x['page'] or '-'} {x['locator']}: {str(x['raw'])[:60]}"
                                   for x in f2["evidence"][:6]),
                Requirement=f2["requirement"], Action=f2["action"],
                Officer_decision=dd.get("decision", "Pending"), Officer_remarks=dd.get("remarks", "")).items()})
        buf = io.BytesIO()
        pd.DataFrame(rows).to_excel(buf, index=False, sheet_name="Observations")
        st.download_button("Download observation register", buf.getvalue(), icon=":material/download:",
                           file_name="DPR_Review_Observations_with_decisions.xlsx")

# ------------------------------------------------------------------ corridor
with tab_cor:
    pts = [f for f in F if f.get("design_ch") is not None]
    st.markdown("Every located observation on one design-chainage axis. Schedule A uses existing chainage; it is "
                "converted with a transform learned from the realignment and bypass tables of Schedule B.")
    level = {"Critical": 4, "Major": 3, "Minor": 2, "Advisory": 1}
    fig = go.Figure()
    for a, b, lab in R["corridor"].get("spans", []):
        fig.add_vrect(x0=a / 1000, x1=b / 1000, fillcolor=INK, opacity=0.06, line_width=0,
                      annotation_text=lab, annotation_position="top left",
                      annotation_font=dict(size=11, color=MUTED))
    # the road itself, with km stones every 5 km
    fig.add_shape(type="rect", x0=d0 / 1000, x1=d1 / 1000, y0=-0.18, y1=0.18, fillcolor="#3F3F46", line_width=0)
    fig.add_shape(type="line", x0=d0 / 1000, x1=d1 / 1000, y0=0, y1=0, line=dict(color="#FAFAFA", width=1, dash="dash"))
    stones = list(range(int(d0 // 5000 + 1) * 5, int(d1 // 1000) + 1, 5))
    fig.add_trace(go.Scatter(x=stones, y=[-0.42] * len(stones), mode="markers+text", text=[f"{k}" for k in stones],
                             textposition="bottom center", textfont=dict(family="Consolas", size=11, color=MUTED),
                             marker=dict(symbol="square", size=9, color="#fff", line=dict(color="#E8B500", width=2)),
                             hoverinfo="skip", showlegend=False))
    for sev, col in SEV.items():
        ss = [f for f in pts if f["severity"] == sev]
        if not ss:
            continue
        ss.sort(key=lambda f: f["design_ch"])
        xs = [f["design_ch"] / 1000 for f in ss]
        for x in xs:
            fig.add_shape(type="line", x0=x, x1=x, y0=0.18, y1=level[sev], line=dict(color=col, width=1))
        # pins closer than 6 km alternate their label side so IDs never overprint
        pos = ["top center"] * len(xs)
        for i in range(1, len(xs)):
            if xs[i] - xs[i - 1] < 6:
                pos[i - 1], pos[i] = "top left", "top right"
        fig.add_trace(go.Scatter(
            x=xs, y=[level[sev]] * len(ss), mode="markers+text", name=sev, text=[f["id"] for f in ss],
            textposition=pos, textfont=dict(size=10, color=col, family="Consolas"),
            marker=dict(size=11, color=col, line=dict(width=2, color="#fff")),
            hovertext=[f"{f['id']} · {ch.fmt(f['chainage_from'])}<br>{f['title'][:90]}" for f in ss], hoverinfo="text"))
    plot_layout(fig, 380)
    fig.update_xaxes(range=[d0 / 1000 - 4, d1 / 1000 + 6], showgrid=False, showticklabels=False, title=None)
    fig.update_yaxes(range=[-0.9, 4.9], tickvals=[1, 2, 3, 4], ticktext=["Advisory", "Minor", "Major", "Critical"],
                     showgrid=True)
    st.plotly_chart(fig, width="stretch")
    st.caption("Kilometre stones every 5 km (design chainage). Shaded bands are realignments and bypasses from Schedule B.")
    tm = R["corridor"].get("chainage_map", [])
    if tm:
        st.markdown('<div class="meta">Existing → design control points: ' +
                    " · ".join(f"{e(ch.fmt(a))} → {e(ch.fmt(b))}" for a, b in tm) + "</div>", unsafe_allow_html=True)
    mk = R["corridor"]["markers"]
    if mk:
        m = go.Figure()
        m.add_trace(go.Scattermap(lat=[x["lat"] for x in mk], lon=[x["lon"] for x in mk], mode="lines",
                                  line=dict(width=4, color="#3F3F46"), name="Design alignment (KMZ)", hoverinfo="skip"))
        k5 = [x for x in mk if x["c"] % 5000 == 0]
        m.add_trace(go.Scattermap(lat=[x["lat"] for x in k5], lon=[x["lon"] for x in k5], mode="markers+text",
                                  text=[x["n"] for x in k5], textposition="top right", textfont=dict(size=11),
                                  marker=dict(size=7, color="#E8B500"), name="Km stones", hoverinfo="text"))
        for sev, col in SEV.items():
            ss = [f for f in pts if f["severity"] == sev and f.get("lat")]
            if ss:
                m.add_trace(go.Scattermap(lat=[f["lat"] for f in ss], lon=[f["lon"] for f in ss], mode="markers",
                                          marker=dict(size=13, color=col), name=sev,
                                          text=[f"{f['id']}: {f['title'][:80]}" for f in ss], hoverinfo="text"))
        m.update_layout(map=dict(style="carto-positron", zoom=9.4,
                                 center=dict(lat=sum(x["lat"] for x in mk) / len(mk),
                                             lon=sum(x["lon"] for x in mk) / len(mk))),
                        height=480, margin=dict(l=0, r=0, t=0, b=0), font=dict(family=FONT),
                        legend=dict(orientation="h", y=0.01, x=0.01, bgcolor="rgba(255,255,255,0.9)"))
        st.markdown("##### Alignment")
        st.plotly_chart(m, width="stretch")
        st.caption("Base map tiles need an internet connection; the alignment and pins are drawn from the KMZ either way")
    glob = [f for f in F if f.get("design_ch") is None]
    if glob:
        st.markdown("**Project-wide observations, no single location** · " + ", ".join(f"`{f['id']}`" for f in glob))

# ------------------------------------------------------------------ claim graph
with tab_claims:
    st.markdown("Every number read is stored as a claim with its source. Claims about the same parameter are lined up "
                "here, so a disagreement between documents shows at a glance.")
    cl = pd.DataFrame(R["claims"])
    cl = cl[~cl["key"].str.startswith("code_ref")]
    summary = []
    for key, g in cl.groupby("key"):
        vals = sorted(set(map(str, g["value"])))
        summary.append(dict(Parameter=key, Sources=len(g), Documents=", ".join(sorted(set(g["doc"]))),
                            Values=" / ".join(vals), Status="Agree" if len(vals) == 1 else "Disagree"))
    sdf = pd.DataFrame(summary)
    if st.toggle("Only parameters stated in two or more places", value=True):
        sdf = sdf[sdf["Sources"] > 1]
    st.dataframe(sdf.style.map(lambda v: f"color:{SEV['Critical'] if v == 'Disagree' else '#16a34a'};font-weight:600",
                               subset=["Status"]), hide_index=True, width="stretch", height=360)
    pick = st.selectbox("Inspect a parameter", sdf["Parameter"].tolist() or sorted(cl["key"].unique()))
    st.dataframe(cl[cl["key"] == pick][["value", "doc", "page", "locator", "raw", "note"]], hide_index=True,
                 width="stretch")

# ------------------------------------------------------------------ coverage
with tab_cov:
    c1, c2 = st.columns([1.3, 1], gap="large")
    with c1:
        st.markdown("##### What was verified")
        st.caption("Passed checks are evidence of compliance too. Dark: passed · amber: raised an observation")
        rows = []
        for k, name in sorted(FAMILY.items(), key=lambda kv: -s["checks"].get(kv[0], 0)):
            n, p = s["checks"].get(k, 0), s["passed"].get(k, 0)
            w = 100 * p / n if n else 0
            rows.append(f'<div class="fam"><span>{name}</span><span class="bar"><i style="width:{w:.1f}%;background:#3F3F46">'
                        f'</i><i style="width:{100 - w:.1f}%;background:#E8B500"></i></span>'
                        f'<span class="n">{p:,} / {n:,}</span></div>')
        st.markdown("".join(rows), unsafe_allow_html=True)
        st.markdown("##### Indicators for consultant rating")
        w = s["by_severity"]
        idx = 10 * w.get("Critical", 0) + 3 * w.get("Major", 0) + w.get("Minor", 0)
        st.markdown(f"""<div class="cards" style="grid-template-columns:1fr 1fr 1fr">
<div class="card"><div class="l">Observations per 10 km</div><div class="v">{10 * s['findings'] / length_km:.1f}</div>
<div class="s">{s['findings']} over {length_km:.1f} km</div></div>
<div class="card"><div class="l">Weighted deficiency index</div><div class="v">{idx}</div>
<div class="s">critical ×10, major ×3, minor ×1</div></div>
<div class="card"><div class="l">Check pass rate</div><div class="v">{n_pass / max(n_checks, 1):.1%}</div>
<div class="s">{n_checks - n_pass} checks failed</div></div></div>""", unsafe_allow_html=True)
        st.caption("Objective, repeatable figures that could feed the DPR consultant rating proposed by MoRTH (2025 "
                   "concept note). Indicative only; the officer's accepted observations are what count")
    with c2:
        st.markdown("##### Documents read")
        st.dataframe(pd.DataFrame([dict(ID=k2, Document=v["title"], File=v["file"])
                                   for k2, v in R["documents"].items()]), hide_index=True, width="stretch", height=420)
    st.markdown("""##### How an observation is made
1. **Extract.** Text, tables, Excel cells and KMZ geometry become claims: value, document, page or cell, raw text.
2. **Normalise.** Chainages to metres, counts to one basis, existing chainage to design chainage.
3. **Verify.** Fixed rules compare claims across documents, redo the arithmetic, recompute IRC geometry and check the alignment.
4. **Explain.** Each observation carries its evidence, the requirement relied on, a suggested action and a severity.
5. **Decide.** The officer accepts, modifies or rejects. Decisions go out with the register.""")
