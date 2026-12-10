# PathSaakshi (पथ-साक्षी)

Evidence-first review of highway Detailed Project Reports (DPRs). Built for NHAI Innovation Hackathon 8.0, on the problem statement "AI-enabled automation of DPR review and validation".

A DPR package is a dozen or more documents that all describe the same road: the main report, Schedules A to D of the concession agreement, the pavement and traffic reports, the cost estimate workbook, the curve reports and the alignment KMZ. When they disagree, the error usually surfaces during construction. PathSaakshi ("witness of the path") reads the whole package, cross-examines every document against the others, and pins each contradiction to its page, spreadsheet cell and chainage, so the reviewing officer can see the evidence before accepting or rejecting the observation.

On the hackathon's sample package (14 documents, about 600 PDF pages, a 73-sheet estimate) a full review takes about 5 seconds, runs 1,964 checks and raises 21 observations.

## How it works

1. **Extract.** Every number the package states becomes a claim with its value, document, page or cell, and the exact source text.
2. **Align.** Claims about the same parameter are lined up across documents and placed on one chainage axis, with existing chainages mapped to design chainages.
3. **Validate.** Fixed, explainable rules check the claims. No language model decides a finding, so the same package always gives the same result.

   | Family | What it checks |
   |---|---|
   | XDC | The same fact stated differently in two documents (lengths, structure counts, spans) |
   | INT | Table arithmetic inside one document |
   | CHN | Chainage continuity, gaps, overlaps and typos |
   | STD | The governing IRC manual matches the project type |
   | GEO | IRC geometry on every horizontal and vertical curve |
   | GIS | The structure list against the KMZ alignment |
   | CST | The cost estimate against the technical schedules |

4. **Report.** Each observation has a severity (Critical, Major, Minor, Advisory), highlighted evidence, the requirement it relies on, a suggested compliance action, and the status "Pending officer review". The officer records Accept, Accept with modification, or Reject, with remarks.

Accuracy is measured by planting known errors (changed spans, deleted structure rows, mistyped chainages) into a copy of the package and counting how many the rules catch (`pathsaakshi/evaluate.py`).

## Run it

You need Python 3.11 or later. Node.js is only needed if you change the website.

```powershell
git clone https://github.com/udbhav-metla/PathSaakshi.git
cd PathSaakshi
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Put your DPR package in a folder named `data` (PDFs, the cost estimate and curve report workbooks, the alignment KMZ). File names are matched by pattern in `pathsaakshi/corpus.py`. Then:

```powershell
.\.venv\Scripts\python.exe -m pathsaakshi.pipeline data output   # review the package into output\
.\.venv\Scripts\python.exe -m pathsaakshi.serve                 # review site on http://127.0.0.1:8600
```

On macOS or Linux use `.venv/bin/python` in place of `.\.venv\Scripts\python.exe`.

Other commands:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py                              # analyst console in tables
.\.venv\Scripts\python.exe tests\test_core.py                                   # core tests, no data needed
node web\test_util.mjs                                                          # website logic tests
.\.venv\Scripts\python.exe -m pathsaakshi.evaluate data output\evaluation.json  # planted-error accuracy test
```

To change the website, run `npm install` and then `npm run build` in `web/`. The built site in `web/dist` is committed, so you can skip this step otherwise.

## The review site

Scrolling the site plays a 3D story built from the review result:
- the package as a pile of sheets;
- threads between documents that state the same fact, red where they disagree;
- one contradiction up close;
- every check as a cube, with the failed ones in red;
- the alignment, with each observation pinned to its chainage.

Below the story is the workspace, with each observation, the cited PDF page with the value highlighted, the cited spreadsheet rows, and the officer's decision. Decisions are saved to `output/officer_decisions.json` and can be exported as CSV.

The site uses Three.js, GSAP and Lenis, built with Vite. Fonts are bundled, so it needs no internet connection.

## Outputs

| File | Contents |
|---|---|
| `output/Review_Observations.xlsx` | Observation register with officer decision columns, coverage, and every extracted claim |
| `output/Review_Observations.html` | Printable review memo |
| `output/findings.json` | Machine-readable result, read by the site |
| `output/evaluation.json` | Planted-error accuracy results |
| `output/officer_decisions.json` | Decisions and remarks saved from the site |

## Repository layout

```
pathsaakshi/
  corpus.py        document registry, page text, evidence highlighting
  chainage.py      chainage parsing (12+340, km 14/250, 12+340.00m)
  textparse.py     rebuilds table rows from one-cell-per-line PDF text
  extract_pdf.py   claims from the DPR, Schedules A and B, code references
  extract_data.py  cost estimate and curve reports (xlsx), alignment (kmz)
  rules.py         validation rules (XDC, INT, CHN, STD, GEO, GIS, CST)
  pipeline.py      orchestration, project facts, chainage transform
  report.py        Excel register and HTML memo
  evaluate.py      accuracy measurement with planted errors
  serve.py         local server for the site and its data API
web/               3D review site source; web/dist is the built site
app.py             analyst console (Streamlit)
tests/             core tests
```

## Data and deployment

The sample DPR material was provided by NHAI for this hackathon only and may not be shared or published, so it is not in this repository. `data/` and `output/` are ignored by git.

PathSaakshi is meant to run on the reviewing officer's own computer. The server listens on 127.0.0.1 only, and no document leaves the machine. A hosted copy would either have no package to show or would have to publish one, so this repository does not include a deployment setup.
