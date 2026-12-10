---
title: PathSaakshi
emoji: 🛣️
colorFrom: yellow
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
short_description: Evidence-first review of highway DPR packages
---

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

You need Python 3.11 or later. Node.js is only needed if you change the website. To use it without installing anything, see [Hosted version](#hosted-version).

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

## Hosted version

The same app runs as a web service: visitors open the site, upload a DPR package as one zip, and get the full review and the 3D story for that package. Each upload is reviewed in its own private folder with its own address (`/?job=<id>`), and the folder is deleted after 24 hours. Anyone with that address can open the review.

The Plan & Profile and Road Furniture drawing PDFs are not read by any rule, so leaving them out of the zip cuts a typical package from about 680 MB to under 40 MB. Uploads are limited to 1 GB.

### Deploy on Hugging Face Spaces

1. Sign in at huggingface.co and choose **New Space**. Name it `PathSaakshi`, pick **Docker** with the **Blank** template, and the free CPU hardware.
2. Push this repository to the Space's git address. Git asks for your Hugging Face user name and an access token with write permission (Settings, Access Tokens):

   ```powershell
   git remote add space https://huggingface.co/spaces/<your-user-name>/PathSaakshi
   git push space main
   ```

3. The Space builds the `Dockerfile` (a few minutes) and is then live at `https://<your-user-name>-pathsaakshi.hf.space`.

The block at the top of this README is the Space's configuration. The image installs only `requirements-server.txt` and serves the built site in `web/dist`, so rebuild the site with `npm run build` before pushing front-end changes.

To run the hosted version on your own machine: `docker build -t pathsaakshi .` then `docker run -p 7860:7860 pathsaakshi`.

## Data

The sample DPR material was provided by NHAI for this hackathon only and may not be shared or published, so it is not in this repository. `data/` and `output/` are ignored by git. Run locally, the server listens on 127.0.0.1 only and no document leaves the machine; uploading a package to a hosted copy sends it to that host.
