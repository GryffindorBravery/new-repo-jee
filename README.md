# JEE Intelligent Counselling Pipeline

> Open-source, multi-agent recommendation engine for JEE aspirants — quota-aware eligibility filtering, adaptive interest questionnaire, real-time web-search enrichment, and LLM-powered explainable recommendations.

---

## Features at a Glance

| Category | Feature |
|---|---|
| **Filtering** | Correct HS/OS/AI/JK quota logic · Gender filter (supernumerary seats) · IIT vs NIT rank routing |
| **Questionnaire** | 7-stage adaptive branching (answer shapes next question) · Real-time interest cluster preview |
| **Section A** | Eligibility results grouped by institute · Sorted by prestige → branch → band |
| **Section B** | Interest × trend × quality composite scoring · At least 10 ranked recommendations |
| **XAI** | Per-card "Why?" modal (rank gap, quota, band strategy) · LLM cross-comparison |
| **Web Search** | DuckDuckGo enrichment — live placements, trends, future scope (optional, no API key) |
| **Live Data Update** | Replace the cutoffs reference dataset via CSV/XLSX upload — hot-reloads instantly, no restart |
| **Charts** | Band distribution bar · Institute-tier pie · Probability area chart |

---

## Multi-Agent Architecture

The pipeline runs four deterministic-first agents in sequence — LLM is always last:

```
Student Input
     │
     ▼
┌─────────────────────────────────────────────────────────────┐
│  STAGE 1 · Data Agent  (always on, zero latency)           │
│  Quota routing → Gender filter → Band classification       │
│  2,410 cutoff rows → filtered section-A candidates         │
└───────────────────────────┬─────────────────────────────────┘
                            │
            ┌───────────────▼──────────────────┐
            │  STAGE 2 · Scoring Agent         │
            │  Composite score per candidate:  │
            │  0.35 × interest_alignment       │
            │  0.25 × admission_probability    │
            │  0.20 × market_trend             │
            │  0.15 × institute_quality (NIRF) │
            │  0.05 × geographic_fit           │
            └───────────────┬──────────────────┘
                            │
            ┌───────────────▼──────────────────────────────────┐
            │  STAGE 3 · Search Agent  (ENABLE_WEB_SEARCH=true)│
            │  Parallel DuckDuckGo queries per top-5 candidate:│
            │  · branch_trends(program)                        │
            │  · institute_placements(institute, program)      │
            │  · future_scope(program)                         │
            │  · verify_cutoff() if VERIFY_DATA_WITH_SEARCH=t  │
            │  Results cached 24h. Zero external API keys.     │
            └───────────────┬──────────────────────────────────┘
                            │
            ┌───────────────▼──────────────────────────────────┐
            │  STAGE 4 · LLM Agent  (ENABLE_LLM=true + key)   │
            │  Groq API call with scores + search snippets:    │
            │  → Per-card explanation (data-backed, specific)  │
            │  → Cross-comparison of top 3 options             │
            │  → Overall strategic guidance                    │
            │  Rate-limited · Cached 24h · Template fallback   │
            └──────────────────────────────────────────────────┘
```

---

## Quick Start

### Prerequisites
- Python 3.11+

### 1. Install

```bash
git clone <repo-url>
cd jee-pipeline

pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env — see Environment Variables below
```

### 3. Run

```bash
python -m uvicorn app.main:app --reload --port 8000
# or simply: ./start.sh
```

Open **http://localhost:8000**

The frontend is a single self-contained `frontend/index.html` (HTML + CSS +
vanilla JavaScript, no build step) served directly by the FastAPI backend —
there is no separate frontend server to run.

---

## Getting a Groq API Key (Free, for LLM)

1. Go to [console.groq.com/keys](https://console.groq.com/keys)
2. Create a free account and generate a key
3. Add to `.env`: `GROQ_API_KEY=gsk_your_key_here`
4. Restart the backend

**Free tier limits:** 30 RPM · 6,000 TPM · 14,400 RPD — the built-in rate limiter handles this, falling back to template explanations when limits are hit.

**Without a key:** The system still works — all deterministic scoring, web search enrichment, and template-based explanations are available.

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `GROQ_API_KEY` | `""` | Groq API key. Leave blank for template fallback. |
| `GROQ_FAST_MODEL` | `llama-4-scout-17b-16e-instruct` | Fast model for light tasks |
| `GROQ_QUALITY_MODEL` | `llama-3.3-70b-versatile` | Quality model for explanations |
| `ENABLE_LLM` | `true` | Master switch for LLM explanations |
| `ENABLE_WEB_SEARCH` | `false` | Enable DuckDuckGo search enrichment |
| `WEB_SEARCH_MAX_RESULTS` | `3` | Snippets fetched per search query |
| `VERIFY_DATA_WITH_SEARCH` | `false` | Cross-check cutoffs via JoSAA search |
| `WEIGHT_INTEREST` | `0.35` | Composite weight: interest alignment |
| `WEIGHT_RANK_FIT` | `0.25` | Composite weight: admission probability |
| `WEIGHT_TREND` | `0.20` | Composite weight: market trend score |
| `WEIGHT_QUALITY` | `0.15` | Composite weight: NIRF quality score |
| `WEIGHT_GEO` | `0.05` | Composite weight: geographic preference |
| `SECTION_B_INTEREST_N` | `10` | Max interest-match candidates in Section B |
| `CACHE_TTL_HOURS` | `24` | TTL for LLM response and search cache |
| `LOG_LEVEL` | `INFO` | Logging level (DEBUG for search traces) |

---

## API Reference

### `POST /predict`
**Main prediction endpoint.**

```json
{
  "jee_mains_rank": 5000,
  "jee_adv_rank": null,
  "gender": "Male",
  "home_state": "Tamil Nadu",
  "interests": ["coding", "ai_ml"],
  "limit": 50
}
```

Returns `section_a` (eligibility rows) + `section_b` (interest-ranked recommendations) + `explanations` (LLM XAI text).

---

### `POST /api/questionnaire/start`
Start adaptive questionnaire. Returns first question with emoji options, `stage`, `total_stages`, `branch_label`.

### `POST /api/questionnaire/answer`
Submit answer → returns next question or `is_complete: true` with final `cluster_scores` dict.

### `POST /api/questionnaire/submit`
Submit questionnaire + student ranks → runs full pipeline using questionnaire cluster scores as interest weights.

### `POST /api/upload/cutoffs`
Replace the institute cutoffs reference dataset (`data/JEE_2025_Cutoffs.xlsx`)
that every `/predict` call runs against. Upload a CSV/XLSX shaped like
`Institute, Academic Program Name, Quota, Seat Type, Gender, Opening Rank,
Closing Rank` — column names don't need to match exactly, headers are
resolved with a hybrid static + LLM strategy (see
`app/core/cutoffs_resolver.py`):

1. **Static matching** — a built-in alias/fuzzy-match table instantly
   recognizes common variants (`College`, `Branch`, `Category`, `OR`/`CR`,
   etc.), no network call needed.
2. **Dynamic (LLM) matching** — if required columns are still unresolved,
   the remaining headers + a few sample values are sent to the Groq LLM
   (same client used elsewhere in the app, with the same rate-limit/cache
   behavior) to semantically map them. If the LLM is disabled, unavailable,
   or rate-limited, the request fails with a specific, actionable 400 error
   instead of crashing.
3. If the uploaded file looks like a **per-student rank list**
   (`jee_mains_rank`, `home_state`, etc.) rather than a cutoffs table, the
   endpoint detects this and returns a message pointing at `/predict`
   instead of a generic "missing columns" error.

On success the current dataset is backed up to
`data/_cutoffs_backups/`, the new file replaces it, and the in-memory
`DataBundle` is hot-reloaded — every subsequent `/predict` call (and the
questionnaire flow) immediately uses the new data, with no restart needed.
The response includes `column_resolution` (which original column mapped to
which field, and whether AI-assisted matching was used) and
`quality_warnings` (non-fatal data-quality notes, e.g. inverted rank
ranges or blank institute names).

This endpoint never predicts anything itself — predictions always go
through `POST /predict`, which is unchanged and already runs the three-tier
pipeline below.

### `POST /predict`
Algorithm always runs first (deterministic quota/gender/band filtering —
this never depends on network or LLM availability). On top of that:

| `ENABLE_LLM` | `ENABLE_WEB_SEARCH` | Behavior |
|---|---|---|
| `false` | `false` | Algorithm only — Section A/B from rank-band matching, no explanations beyond deterministic scores. |
| `true` | `false` | Algorithm + Groq-generated explanations/guidance for Section B (falls back to deterministic templates if the LLM is unavailable/rate-limited). |
| `true` | `true` | Algorithm + LLM, with Section B candidates additionally enriched with live DuckDuckGo search context (placements, trends) before explanations are generated. |

Both flags live in `.env` (`ENABLE_LLM`, `ENABLE_WEB_SEARCH`) and are read
per-request from `app.config.settings`, so toggling them takes effect on the
next call with no restart needed.

### `GET /api/status`
Shows active agents, LLM config, search config, and data statistics. Use for debugging.

### `GET /health`
Basic health check — data loaded status and row counts.

---

## Project Structure

```
jee-pipeline/
├── app/
│   ├── agents/
│   │   ├── search_agent.py        # DuckDuckGo — enriches top-N recommendations
│   │   └── orchestrator.py        # Coordinates scoring → search → LLM pipeline
│   ├── core/
│   │   ├── data_loader.py         # Singleton data bundle (XLSX + JSON)
│   │   ├── quota_router.py        # HS / OS / AI / JK quota logic
│   │   ├── rank_filter.py         # Band classification + admission probability
│   │   ├── gender_filter.py       # Supernumerary seat detection
│   │   └── institute_classifier.py
│   ├── intelligence/
│   │   ├── interest_mapper.py     # Composite scoring engine
│   │   ├── questionnaire_agent.py # Branching questionnaire router
│   │   ├── career_path_simulator.py
│   │   └── crisis_mode.py         # Fallback strategies for low-rank students
│   ├── llm/
│   │   ├── groq_client.py         # Rate-limited Groq wrapper + template fallback
│   │   ├── prompts.py             # Prompt builders (incorporates search context)
│   │   ├── cache.py               # SHA256 TTL cache for LLM responses
│   │   └── rate_limiter.py        # Sliding-window RPM / TPM / RPD limiter
│   ├── output/
│   │   ├── section_a.py
│   │   ├── section_b.py
│   │   └── sorters.py
│   └── api/routes/
│       ├── predict.py             # POST /predict
│       ├── questionnaire.py
│       ├── upload.py
│       └── health.py              # GET /health + GET /api/status
├── data/
│   ├── JEE_2025_Cutoffs.xlsx      # 2,410 rows · OPEN · Round 6 final
│   ├── questionnaire_schema.json  # 25+ node branching tree
│   ├── branch_interest_matrix.json
│   ├── trend_signals.json
│   ├── nirf_data.json
│   ├── state_institute_map.json
│   └── quota_policies.json
├── frontend/
│   ├── index.html                 # Entire UI: HTML + CSS + vanilla JS, no build step
│   ├── favicon.svg
│   └── README.md
├── .env                           # Local config (gitignored)
├── .env.example                   # Template for new contributors
├── requirements.txt
└── README.md
```

---

## Data Sources & Caveats

| Data | Source | Scope |
|---|---|---|
| Cutoff ranks | JoSAA 2025 Round 6 final | OPEN category only. No OBC/SC/ST/EWS data. |
| Quality scores | NIRF 2024 Engineering rankings | 54 institutes with NIRF data |
| Trend signals | Static signals (NASSCOM, industry reports) | Updated periodically by maintainers |
| Live market data | DuckDuckGo (when enabled) | Real-time, cached 24h per query |

**Important:** Cutoffs shift ±500–2,000 ranks year-over-year. Treat all probabilities as directional estimates, not guarantees. Always verify at [josaa.nic.in](https://josaa.nic.in) before locking JoSAA choices.
