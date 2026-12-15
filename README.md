# Credit Dost

**A full-duplex voice money friend that speaks Hindi, Hinglish, and English—and shows its proof for every number.**

Ask *"Balance kitna hai?"* and Credit Dost replies in 1–2 short spoken sentences, naming the exact SMS, email, or statement behind every figure while the matching evidence row and money-graph nodes light up in the UI.

---

## Core Idea

1. **Plain Python does all the maths.** Regex parsers, deduplication, pattern detection, scoring, and cashflow forecasts run deterministically in `paisadost/`. The LLM never calculates or invents numbers.
2. **Every number carries proof.** Tools return `Fact {text_key, value, source_ids, source_label}` objects. The agent cites the source aloud, and the WebSocket pushes `evidence` events to glow the matching rows in the UI.
3. **Full-duplex voice (`cascadevoice/`).** Silero VAD + ElevenLabs Scribe STT + `gemini-3.8-flash` (streaming + tools) + ElevenLabs Flash v2.5 TTS, with instant barge-in and heard-only conversation history.
4. **Action with confirmation & proactive alerts.** Reminders require spoken confirmation; simulated outgoing deadline calls only trigger when an unpaid bill is due within 2 days **and** the paying bank balance is lower than the bill.

---

## Architecture

```mermaid
flowchart LR
  subgraph Browser["Browser · React + Vite (AtomUI)"]
    MIC["Mic → AudioWorklet<br/>16 kHz PCM-16, 20 ms"]
    SPK["Speaker<br/>PCM playback + fade"]
    UI["Dashboard · Talk · Evidence · Graph"]
  end

  subgraph Server["server.py · FastAPI"]
    REST["REST /api/*<br/>auth, dashboard, docs, graph, deadlines"]
    WS["/ws · VoiceSession"]
  end

  subgraph Voice["cascadevoice/"]
    VAD["Silero VAD<br/>(webrtcvad fallback)"]
    STT["ElevenLabs Scribe v2"]
    LLM["gemini-3.8-flash<br/>streamed + tools"]
    TTS["ElevenLabs Flash v2.5"]
  end

  subgraph Finance["paisadost/ · deterministic maths"]
    DOST["Dost (per user)<br/>tools, Facts, reminders"]
    LED["Ledger<br/>txns · dues · balances · cards"]
    AN["patterns.py · recommend.py"]
    DB[("data/USER/<br/>ledger .pkl · graph.db")]
  end

  MIC -- PCM --> WS --> VAD --> STT --> LLM --> TTS --> WS -- audio + events --> SPK
  LLM <-- tool call / Facts --> DOST
  DOST -- "evidence · insights · whatif · forecast · dispute" --> WS --> UI
  UI <--> REST --> DOST
  DOST --> LED & AN & DB
```

---

## Data Pipeline

```mermaid
flowchart TD
  RAW["buildathon/ · SMS, Emails, Investment/Loan/Insurance CSVs"] --> PARSE["Regex parsers<br/>parse_sms.py · parse_email.py · csvdata.py"]
  PARSE -- "unmatched money SMS" --> FALLBACK["llm_fallback.py (gemini-3.8-flash)<br/>amounts verified verbatim in SMS"]
  PARSE --> DEDUPE["dedupe.py · merge cross-channel events<br/>keep all source_ids"]
  FALLBACK --> DEDUPE
  DOCS["Uploaded PDF/TXT reports<br/>documents.py (pdftotext + verified extraction)"] --> LEDGER
  DEDUPE --> LEDGER["Ledger (loader.py)<br/>txns · dues + status · balances · cards · enquiries"]
  LEDGER --> GRAPH["graph.py → SQLite graph.db"]
  LEDGER --> CALC["patterns.py & recommend.py<br/>spend · recurring · forecast · health /100 · paydown plan"]
  CALC --> TOOLS["tools.py (Dost) → Facts → Voice LLM & UI"]
```

---

## Key Capabilities

* **Voice Q&A & Advisor (`paisadost/tools.py`):** `get_insights`, `answer_question`, `what_if_prepay` (avalanche paydown by APR), `assess_purchase` + `web_lookup`, `get_forecast` (30-day committed cashflow), `get_score_coach`, `draft_dispute` (double-charge refund email), and `set_reminder` (voice-confirmed).
* **Document Ingestion (`paisadost/documents.py`):** Drop a CIBIL report or bank/card statement (including password-protected PDFs) into chat; numbers are strictly verified against the document text before updating the ledger, health score, and graph.
* **Proactive Outgoing Call (`deadline_check`):** Triggered via **Check deadlines** only when `0 <= days_left <= 2` and `balance < due_amount` (with a clearly labelled *"Simulate low balance"* demo toggle in the UI).
* **Live Proof & Personas:** Cited SMS/email/CSV rows pin and glow in the Evidence panel and light up on the `d3-force` Money Graph. Includes 7 pre-cached demo personas and an offline `?mock=1` UI mode.

---

## Setup & Run

**Requirements:** Python 3.11+, Node 18+ (only needed if rebuilding the frontend).

### 1. Configure `.env`
Create `.env` in the project root:

```env
ELEVENLABS_API_KEY=your_elevenlabs_key
GEMINI_API_KEY=your_gemini_key

# Optional
OPENAI_API_KEY=your_openai_key   # used by web_lookup (or if STT_PROVIDER="openai")
DEMO_PASSWORD=paisadost          # default login password
SESSION_SECRET=change-me
AS_OF=2026-10-16                 # snapshot reference date
```

### 2. Install & Run
```bash
pip install -e ".[dev]"
python server.py
```
Open **`http://127.0.0.1:8000`** and sign in with **`lokesh.m993@gmail.com`** / **`paisadost`** (or any persona email in `buildathon/emails/users_data.csv`).

### 3. Frontend Dev / Mock Mode (Optional)
```bash
cd frontend
npm install
npm run dev      # serves UI on http://localhost:5173 (proxies /api and /ws to :8000)
```
Append **`?mock=1`** on `:5173` to preview the UI with mock data and a simulated call without running the backend.

### 4. Tests & Benchmarks
```bash
python -m pytest                              # voice-layer tests (paisadost tests run if raw CSVs exist)
python scripts/latency_harness.py             # offline pipeline latency check with stub vendors
```

---

## Repository Structure

| Path | Purpose |
|---|---|
| [server.py](server.py) | FastAPI app: REST `/api/*` routes, `/ws` voice sessions, persona warmup, static UI serving |
| [paisadost/](paisadost/) | Deterministic finance engine: parsers, dedupe, `Ledger`, SQLite graph, patterns, recommendations, `Dost` tools |
| [cascadevoice/](cascadevoice/) | Reusable full-duplex voice layer: Silero/WebRTC VAD, Scribe STT, streaming LLM, ElevenLabs TTS, barge-in |
| [frontend/](frontend/) | React 18 + Vite UI on AtomUI (`emerald`), voice WebSocket/AudioWorklet client, graph view, mock mode |
| [web/](web/) | Standalone fallback HTML voice console (`index.html`) and mic test (`mictest.html`) |
| [data/](data/) | Per-user cached ledgers (`.pkl`), SQLite money graphs (`graph.db`), reminders, and uploaded docs |
| [buildathon/](buildathon/) | Dataset directory (`emails/users_data.csv` + optional raw SMS/email/loan/investment CSVs) |
| [tests/](tests/) | Unit & integration tests for `cascadevoice` and `paisadost` |
| [scripts/](scripts/) · [examples/](examples/) | `latency_harness.py` benchmark and `custom_hook.py` minimal `cascadevoice` example |

For endpoint schemas, graph details, and live walkthrough steps, see [API.md](API.md), [SCHEMA.md](SCHEMA.md), and [DEMO.md](DEMO.md).
