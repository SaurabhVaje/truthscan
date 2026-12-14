# TruthScan — AI-Powered Fake News Detector

> **Real-time misinformation detection using live global news search, TF-IDF NLP, and a multi-signal verdict engine. Zero paid API. Fully self-contained.**

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?style=flat&logo=react&logoColor=black)
![Vite](https://img.shields.io/badge/Vite-5-646CFF?style=flat&logo=vite&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green?style=flat)

---

## What It Does

TruthScan takes any news headline or article, actively searches for it across **Google News (8 country editions)**, **GDELT (100+ countries)**, and **15 international RSS feeds**, then cross-references the claim using:

- **TF-IDF cosine similarity** — measures how closely found articles match the input
- **Claim contradiction engine** — detects when real sources report the *opposite* of the claim
- **12-signal linguistic analysis** — sensationalism, clickbait, anonymous sources, exaggeration, citation quality, named entities, and more
- **World-Agreement Gate architecture** — verdict is gated on world confirmation first; linguistic quality only adjusts confidence within a bucket

**No OpenAI. No Claude. No paid APIs. Runs completely free.**

---

## Architecture

```
truthscan/
├── backend/
│   ├── main.py            # FastAPI — 991 lines, full NLP pipeline
│   └── requirements.txt   # 5 dependencies, no paid APIs
└── frontend/
    ├── src/
    │   ├── App.jsx         # React UI — 720 lines
    │   └── main.jsx
    ├── index.html
    ├── package.json
    └── vite.config.js      # Proxies /api → localhost:8000
```

---

## Technical Pipeline

### Step 1 — Keyword Extraction
Extracts the 6 most meaningful keywords from the input using **in-document TF-IDF weighting** — terms scored by `frequency × log(1 + doc_len/freq)`.

### Step 2 — Parallel Global Search
Three searches run simultaneously via `asyncio.gather`:

| Source | Coverage | Articles |
|--------|----------|---------|
| Google News RSS (8 editions) | US, UK, India, AU, CA, SG, IE, ZA | ~80 |
| GDELT Project API | 100+ countries, 65+ languages | ~25 |
| Static RSS baseline | BBC, NPR, Guardian, Al Jazeera, DW, France24, ToI, SCMP, CBC | ~150 |

### Step 3 — TF-IDF Similarity (Pure Python)
Builds TF-IDF vectors for every fetched article and the query **from scratch** (no sklearn). Computes cosine similarity between query and every article.

```
tf(term)  = count(term) / total_words
idf(term) = log((N+1) / (df(term)+1))
sim(A,B)  = dot(A,B) / (|A| × |B|)
```

### Step 4 — Claim Contradiction Engine
Extracts **directional poles** from text using 9 contradiction pair dictionaries (open vs close, rise vs fall, ceasefire vs resumed war, etc.). Only articles with **similarity ≥ 0.07** are checked. If 60%+ of close-matching articles use opposite directional language → contradiction flagged.

### Step 5 — 12-Signal Linguistic Engine

| Signal | What It Catches |
|--------|----------------|
| `sensationalism_score` | 50+ loaded words: "bombshell", "plandemic" |
| `caps_ratio` | ALL-CAPS abuse |
| `citation_signals` | "according to", "officials said" |
| `anonymous_source_count` | "on condition of anonymity" |
| `specific_claim_count` | "within 30 days", "above 20%" |
| `exaggeration_count` | "total shutdown", "wiped off the map" |
| `conspiracy_journalism` | "confirmed through leaked documents" |
| `conspiracy_markers` | "deep state", "false flag" |
| `credible_source_vocab` | Reuters, BBC, WHO, university |
| `clickbait_triggers` | "you won't believe" |
| `lexical_diversity` | Unique token ratio |
| `named_entities` | Proper noun count |

### Step 6 — World-Agreement Gate Verdict Engine

The verdict bucket is determined **first** by world confirmation. Linguistic quality only adjusts confidence *within* that bucket. A perfectly-written fabrication **cannot** reach REAL without world confirmation.

```
GATE_STRONG  (T1 confirms ≥ 2) → REAL or MISLEADING
GATE_SINGLE  (T1 confirms = 1) → REAL or MISLEADING
GATE_WEAK    (non-T1 confirms) → low-conf REAL or UNVERIFIED
GATE_RELATED (topic found, claim unconfirmed) → UNVERIFIED or MISLEADING
GATE_NONE    (nothing found)   → UNVERIFIED or FAKE (never REAL)
```

Hard disqualifier overrides:
- `hard_fake_language` — sensationalism ≥ 7 + citations < 0.5 + exclamations ≥ 2
- `hard_conspiracy` — conspiracy markers ≥ 2
- `is_exaggerated` — extreme outcome language on a real but milder event
- `hard_contradiction` — 60%+ of close-matching articles report the opposite

---

## Quick Start

### Prerequisites
- Python 3.11+  
- Node.js 18+

### 1. Backend

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** — done. No API key required.

---

## API Reference

### `POST /analyze`

```bash
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{"text": "Your news article or headline here"}'
```

**Response:**
```json
{
  "verdict": "REAL | FAKE | MISLEADING | UNVERIFIED",
  "confidence": 87,
  "summary": "...",
  "red_flags": ["..."],
  "green_flags": ["..."],
  "agreement_summary": {
    "confirms_count": 4,
    "tier1_confirms": 2,
    "confirming_outlets": ["BBC", "Reuters"]
  },
  "contradiction_analysis": {
    "contradiction_score": 0,
    "contradiction_ratio": 0.0
  },
  "score_breakdown": {
    "world_gate": "SINGLE",
    "ling_quality": 22.5,
    "total": 42.3
  },
  "articles_searched": 187,
  "gnews_found": 52,
  "gdelt_found": 18
}
```

### `GET /health`
Returns engine status and source counts.

---

## Validated Test Cases (10/10)

| Input Type | Expected | Result |
|------------|----------|--------|
| Well-written diplomatic leak (anonymous sources) | UNVERIFIED | ✅ |
| Fabricated anonymous quote | UNVERIFIED | ✅ |
| Exaggerated real event | MISLEADING | ✅ |
| Real event with inflated numbers | MISLEADING | ✅ |
| Real niche news (no corpus match) | UNVERIFIED | ✅ |
| Satire in journalistic style | UNVERIFIED | ✅ |
| Confirmed real news (2 Tier-1 outlets) | REAL | ✅ |
| Polished fake statistic | UNVERIFIED | ✅ |
| Real topic, false conclusion | MISLEADING | ✅ |
| Conspiracy dressed as journalism | FAKE | ✅ |

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.11, FastAPI, Uvicorn |
| NLP | Custom TF-IDF + 12-signal engine (pure Python, no ML library) |
| Search | Google News RSS (8 editions), GDELT API, 15 RSS feeds |
| Frontend | React 18, Vite 5 |
| API cost | **$0** |

---

## Author

**Saurabh Vaje** — BTech AI/DS Engineering, Pimpri Chinchwad University, Pune

---

## License

MIT
