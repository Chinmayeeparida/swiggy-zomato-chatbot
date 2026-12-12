# Swiggy vs Zomato: an annual report chatbot for investors

Ask questions about Swiggy and Eternal (formerly Zomato) and get answers taken **only from their annual reports**, with the page number for every fact. One click gives a CEO-ready KPI brief, plain-language "watch out" warnings, and a recommendation built from four simple checks.

**Live app:** `http://<your-elastic-ip>` · **API test page:** `http://<your-elastic-ip>:8000/docs`

![Home screen](screenshots/home.png)

---

## What it does

| Feature | How it works |
|---|---|
| **Q&A with citations** | Searches the reports for the most relevant passages, then Gemini answers using only those passages. Every fact carries its source, like *(Swiggy FY26, p. 118)*. If the answer is not in the reports, it replies exactly: *"I don't have that information"*. |
| **KPI brief (one click)** | Revenue, profit or loss, cash and investments, loans, orders and users for FY24 to FY26, each with % change, an arrow, one plain sentence and its source page. |
| **Watch-out cards** | Rules that catch numbers that can fool you, e.g. Eternal's revenue +169% is mostly a change in how Blinkit counts sales, since orders grew 55%. |
| **Recommendation** | Four checks from the reports only: Is it growing? Is it making money? Is it safe? Can we trust the numbers? Clear lean, what could change it, and *"For information, not financial advice"*. |
| **Price check** | Live share price from NSE (yfinance), clearly labelled *"Extra · not used in recommendation"*. |

| CEO summary | Recommendation |
|---|---|
| ![CEO summary](screenshots/ceo-summary.png) | ![Recommendation](screenshots/recommendation.png) |

---

## How it works

```mermaid
flowchart TD
    A[4 annual reports<br/>Swiggy and Eternal, FY25 and FY26] --> B[Read every page<br/>pypdf]
    B --> C[Cut into pieces<br/>1,000 characters, 150 overlap]
    C --> D[Turn pieces into meaning codes<br/>bge-small, runs locally]
    D --> E[(Chroma library)]

    Q[User question] --> F{Investing question?}
    F -- yes --> R[Recommendation card<br/>no Gemini needed]
    F -- no --> G[Find the 6 closest pieces<br/>filtered by company and year]
    E --> G
    G --> H[Gemini answers from those pieces only<br/>with page citations]

    A --> K[Gemini fills a strict form<br/>with key numbers + pages]
    K --> L[Human check<br/>corrections with page proof]
    L --> M[KPI table]
    M --> N[Python rules: watch-outs,<br/>CEO summary, recommendation]
```

**Two doors (FastAPI):**

| Endpoint | What it returns |
|---|---|
| `POST /ask` | `{"question": "..."}` → answer, sources (company, report, page) |
| `GET /kpibrief` | The ready-made brief: key numbers, business numbers, strengths, risks, watch-outs, recommendation |
| `GET /price` | Live prices (extra, not used in the recommendation) |
| `GET /health` | `{"status": "ok"}` |

The screen (Streamlit) only talks to these doors. It never touches the reports or Gemini directly.

---

## Design choices

**Chunk size 1,000 characters, overlap 150.** A financial report paragraph, or a few rows of a table, usually fits in about 1,000 characters, so each piece carries one complete idea. Much smaller pieces split a number from its label ("Revenue from operations" in one piece, "23,053" in the next); much larger pieces mix several topics and blur the search. The 150-character overlap means a sentence cut at a boundary still appears whole in one of the two pieces. Each page is cut separately, so every piece keeps its exact page number for citations.

**Answers only from the reports.** The prompt forces Gemini to use only the retrieved passages, cite a page after every fact, prefer consolidated (whole-group) figures, and reply *"I don't have that information"* when the passages don't contain the answer.

**Numbers come from Python, not from the AI.** Gemini reads the financial statement pages once and fills a strict form (value + page + the report's own label). After that, every percentage, arrow and sentence on screen is calculated by Python, so a number can never be misremembered.

**A human check on the AI.** Every extracted number was checked against the PDF. Where Gemini picked the wrong figure (e.g. plain EBITDA instead of Adjusted EBITDA, which sit side by side in the same chart), a correction list with the page as proof overrides it.

**Fair comparisons.** Cash is compared as cash + bank deposits + investments, because "cash and cash equivalents" alone made the wrong company look richer. Users are shown with each company's own definition (Eternal counts food delivery customers, Swiggy counts the whole platform).

**Free and fast.** The embedding model runs locally (no API cost or limits). The KPI brief, watch-outs and recommendation are prepared in advance, so they open instantly and use no Gemini requests.

---

## Run it on your computer

```bash
python -m venv venv
venv\Scripts\activate            # Windows  (Mac/Linux: source venv/bin/activate)
pip install -r requirements.txt
```

Create a `.env` file (never upload it):

```
GOOGLE_API_KEY=your-key-here
GEMINI_MODEL=gemini-3.5-flash
```

Put the four annual reports in `data/reports/` named like `Swiggy_Fy_26.pdf`, `Eternal_Fy_25.pdf` (downloaded from each company's investor relations website). Then:

```bash
python -m app.build_store                    # build the searchable library (once)
python -m app.build_kpis                     # read the key numbers with Gemini (once, 4 requests)
python -m app.build_watchouts                # watch-out cards (about 6 requests)
python -m app.build_brief                    # CEO summary
python -m app.build_recommendation           # recommendation

uvicorn app.main:app                         # terminal 1: the API
streamlit run app/screen.py                  # terminal 2: the screen
```

Useful extras: `python -m app.build_kpis --fix-only` applies the human-checked corrections without calling Gemini; `python -m app.build_watchouts --dry-run` shows which traps fire without calling Gemini; `python -m app.try_questions` asks questions in the terminal.

## Run it with Docker (as deployed on AWS)

```bash
docker build -t szc .
docker run -d --restart unless-stopped --env-file .env -p 80:8501 -p 8000:8000 --name szc szc
```

---

## Project files

```
app/
  read_reports.py         read every page of every report
  make_chunks.py          cut pages into pieces (1,000 / 150)
  build_store.py          build the Chroma library
  ask.py                  Q&A: search + Gemini with citation rules
  try_questions.py        ask questions in the terminal
  build_kpis.py           key numbers + human-checked corrections
  build_watchouts.py      trap rules + Gemini's "why" pointers
  build_brief.py          CEO summary (plain sentences, arrows, sources)
  build_recommendation.py the four checks and the lean
  price_check.py          live share price (extra)
  main.py                 FastAPI: /ask, /kpibrief, /price, /health
  screen.py               Streamlit screen
data/
  kpis.json, watchouts.json, kpibrief.json, recommendation.json
```

**Tech:** Python · LangChain · Gemini · Chroma · Hugging Face (BAAI/bge-small-en-v1.5) · FastAPI · Streamlit · yfinance · Docker · AWS EC2

## Limits

- Covers two companies and two annual reports each (three years of figures). Built as a trial that can extend to more NSE/BSE-listed companies.
- The free Gemini plan has a daily request limit; typed questions use one request each, while the brief and cards use none.
- **For information only, not financial advice.**
