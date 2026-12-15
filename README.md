# InsightBot

**Live demo:** https://insightbot-87x0.onrender.com

An AI data analyst for spreadsheets. Upload any CSV or Excel file and ask questions in Hinglish or English, like *"pichhle mahine sabse zyada kis product ki sale hui?"*. A LangGraph agent writes SQL, checks it is read-only, runs it on DuckDB, fixes its own mistakes when the query fails or returns nothing, and gives you the answer with a chart and a short report.

Free to run: the default AI is Google Gemini's free API, and Groq (free) or Ollama (local) work too. With no AI key at all it still answers common questions with a built-in rule-based SQL writer.

## Screenshots

<!-- Take screenshots of your running app, save them in docs/screenshots/, then remove these comment marks:
![Notebook](docs/screenshots/notebook.png)
![Self-correction](docs/screenshots/self-fix.png)
![Dashboard](docs/screenshots/dashboard.png)
![Dark mode](docs/screenshots/dark.png)
-->
_Screenshots coming soon._

## Features

- **Upload anything tabular:** CSV, TSV, or Excel (.xlsx, every sheet becomes its own table). Column types are detected for you, including dates and values like "₹1,200" or "12%".
- **Ask in Hinglish or English:** the agent sees the table schema and a few sample values, never your whole file.
- **Self-correcting SQL agent:** if the SQL errors (wrong column, bad syntax) or is blocked by the safety check, the agent reads the error and rewrites the query, up to 2 times. If a query returns no rows, it retries once with looser filters. Every step is shown in the notebook.
- **Answer, chart and report:** a plain answer, a chart picked for the result (bar, line, donut, scatter or a single number), the result table, and a 3 to 5 line report with follow-up questions.
- **Notebook:** every question is a cell you can re-run, edit as SQL, pin, delete, download as CSV or save as a PNG chart. Earlier questions can be used as context ("ab sirf Delhi ka dikhao").
- **SQL mode:** write your own read-only SQL; it goes through the same safety checks.
- **Dashboard:** pin answers to build a simple dashboard per dataset.
- **Data preview:** page through rows and see a per-column summary (empty values, distinct values, min and max).
- **Premium UI:** "Clean Notebook" design, light, dark and system themes, responsive down to phones, keyboard shortcuts (`/` to focus, Enter to run).
- **Indian formatting:** 12,34,567 grouping, ₹ for money columns, L and Cr on chart axes.
- **Evaluation:** 20 questions with expected answers on 3 sample datasets, scored by comparing query results.

## Architecture

```
React (Vite)  ──/api──▶  FastAPI
                          ├─ datasets        pandas / openpyxl ingest → one DuckDB file per dataset
                          ├─ agent/graph     LangGraph StateGraph
                          │    write_sql → check_sql → run_sql → explain
                          │        ▲           │          │
                          │        └─ fix_sql ◀┴──────────┘   (max 2 fixes, 1 empty-result retry, else give_up)
                          ├─ sql_safety      sqlglot parse: one SELECT/WITH only, blocked functions, row cap, timeout
                          ├─ rules_sql       offline Hinglish/English → SQL writer (fallback when no AI)
                          ├─ charts          picks a chart from the result shape
                          ├─ notebook        SQLite store for cells (questions, SQL, results, pins)
                          └─ llm/            Gemini | Groq | Ollama | Offline   (REST via httpx)
```

```
backend/
  app/            FastAPI app (routers, agent, llm providers, safety, ingest)
  tests/          pytest suite (83 tests, no network or key needed)
  eval/           questions.json (20 questions + expected SQL) and run_eval.py
  sample_data/    sales_2026.csv, students_marks.csv, company_hr.xlsx
  scripts/        check_llm.py (test your key), make_samples.py, build_demo_data.py
frontend/
  src/components  Header, Sidebar, Welcome, Cell, Chart, Composer, Dashboard, modals
  src/demo        in-browser demo server with saved answers (used for the preview build)
  src/__tests__   vitest + Testing Library
Dockerfile        one image: API + built frontend
```

## How the agent keeps your data safe

The AI only ever reads. Four layers make sure of that:

1. **Parse check:** the SQL is parsed with sqlglot. Only a single `SELECT` or `WITH` query is allowed. `INSERT`, `UPDATE`, `DELETE`, `DROP`, `CREATE`, `COPY`, `ATTACH`, `PRAGMA`, `SET` and similar are rejected, and so are file and system functions (`read_csv`, `read_parquet`, anything starting with `read_`, `duckdb_` or `pg_`).
2. **Read-only database:** queries run on a DuckDB connection opened in read-only mode, with external file and network access switched off and the configuration locked.
3. **Limits:** results are capped at 500 rows and a query is stopped after 10 seconds (both configurable in `.env`).
4. **Least data to the AI:** the model gets column names, types and a few sample values, not the full table.

A blocked query is treated like any other error: the agent is told why and gets a chance to rewrite it.

## Run it locally

Needs Python 3.11+ and Node 20+. Windows step-by-step: see [GUIDE_HINGLISH.md](GUIDE_HINGLISH.md).

```bash
# 1. Backend
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                 # Windows: copy .env.example .env
# put your GEMINI_API_KEY in .env (or set LLM_PROVIDER=offline)
python scripts/check_llm.py          # tests your key and shows which models it can use
uvicorn app.main:app --reload        # http://localhost:8000/docs

# 2. Frontend (new terminal)
cd frontend
npm install
npm run dev                          # http://localhost:5173
```

Open the app and click one of the three sample datasets, or drop in your own file.

### With Docker

```bash
cp backend/.env.example backend/.env   # add your key
docker compose up --build              # http://localhost:8000
```

## Get a free Gemini API key

1. Open [Google AI Studio](https://aistudio.google.com/apikey) and sign in with a Google account.
2. Click **Create API key** and copy it.
3. Paste it in `backend/.env` as `GEMINI_API_KEY=...` (`LLM_PROVIDER=auto`, the default, uses it automatically).
4. Run `python scripts/check_llm.py`. It lists the models your key can use and sends a test prompt.

Keep the key only in `.env`. Never commit it or paste it anywhere public. `LLM_MODEL` can stay empty: the app picks the newest stable Flash model your key can use, so a renamed model doesn't break it. If the AI fails, the Settings window and `check_llm.py` show the reason (invalid key, region, quota, model not found) and how to fix it, and the app falls back to the rule-based writer so you still get an answer. To switch provider, set `LLM_PROVIDER=groq` (free key at console.groq.com) or `LLM_PROVIDER=ollama` (runs on your machine); no code changes.

## Tests and evaluation

```bash
cd backend && pytest                            # 83 tests: safety, ingest, charts, rules, agent loop (mocked AI), LLM providers (mocked), API
cd backend && python -m eval.run_eval           # SQL accuracy with the offline rules
cd backend && python -m eval.run_eval --ai      # SQL accuracy with your AI key
cd frontend && npm test                         # 9 UI tests
```

The eval runs each question's predicted SQL and expected SQL and compares the results (numbers within 0.5%, row order only when the question asks for a ranking). The offline rules score 20 of 20, but they were written alongside these samples, so treat that number as a regression check. The `--ai` run is the honest measure of the agent; add your own questions to `eval/questions.json` to make it stricter.

The agent tests use a scripted fake model to cover the hard paths without a network: a wrong column name that gets fixed, an unsafe query that gets rewritten, an empty result retried once, giving up after the retry limit, and falling back to rules when the AI is down.

## Deploy for free (Render)

InsightBot needs no database server: each upload is stored as a DuckDB file and the notebook in SQLite under `DATA_DIR`. **Neon is not needed.** On Render's free disk these files are temporary, so uploads disappear on restart; the bundled sample datasets can be loaded again with one click.

1. **Render:** New → Web Service → connect the repo → Runtime **Docker** → Instance type **Free**.
   - Dockerfile path: `./Dockerfile` (repo root). Docker Command: **leave empty**.
   - Health Check Path: `/api/health`
2. **Environment variables:** none are required.

| Name | Value |
|---|---|
| `LLM_PROVIDER` | `auto` (default): Groq if `GROQ_API_KEY` is set, then the free Pollinations.ai API (no key), then offline rules |
| `GROQ_API_KEY` | optional, free at console.groq.com. Add it in the Render dashboard only |
| `MAX_UPLOAD_MB` | optional, e.g. `10` to keep memory low on the 512 MB instance |

With no key, common questions are answered by the built-in rule-based SQL writer (it scores 20 of 20 on the sample eval), with charts, tables, SQL mode, the notebook and the dashboard all working; with the free Pollinations AI (no key) or a Groq key, the self-correcting AI agent answers harder questions, and it drops back to the rules whenever the AI is busy. Render sets `PORT` and `RENDER_EXTERNAL_HOSTNAME`; the app listens on `PORT` and allows the Render address for CORS.

## More free hosting options

The free tiers below need no card at the time of writing; check each site's current limits before you rely on them. Uploaded files live on the server's disk, which is temporary on free tiers, so they disappear when the service restarts. That's fine for a demo with the sample datasets.

**Option A: one service on Render (API + frontend)**
1. Push the repo to GitHub.
2. On render.com: New → Web Service → connect the repo → Runtime: Docker → Instance type: Free.
3. Environment variables: optionally `GROQ_API_KEY`. Render sets `PORT` itself.
4. Free services sleep when idle, so the first request after a while is slow.

**Option B: Hugging Face Spaces (Docker)**
1. Create a Space with SDK "Docker" (free CPU).
2. Push this repo to the Space. Add these lines at the very top of the Space's README so it uses port 8000:
   ```
   ---
   title: InsightBot
   sdk: docker
   app_port: 8000
   ---
   ```
3. Add `GEMINI_API_KEY` as a Space secret.

**Option C: frontend on Vercel, API on Render or Spaces**
1. Import the repo on vercel.com with root directory `frontend`.
2. Set `VITE_API_URL` to your API's URL.
3. On the API, set `CORS_ORIGINS` to your Vercel URL.

**Static demo (no backend):** `cd frontend && npm run build:demo` makes `dist-demo/`, a version that runs fully in the browser with saved answers from the sample files. Regenerate them with `python scripts/build_demo_data.py` after changing the backend.

## Tech stack

Python, FastAPI, LangGraph, DuckDB, sqlglot, pandas, openpyxl, httpx, SQLite, React 19, Vite, lucide-react, hand-built SVG charts, vitest, Docker, GitHub Actions.

## Resume bullet

> Built InsightBot, an AI data analyst (FastAPI, LangGraph, DuckDB, React): users upload CSV/Excel and ask questions in Hinglish or English; a LangGraph agent writes SQL, validates it with a 4-layer read-only safety system, self-corrects on errors or empty results, and returns answers with auto-picked charts and reports; evaluated on a 20-question SQL accuracy set; Dockerised with CI and 90+ automated tests.
