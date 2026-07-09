# 🚗 AI Car Assistant — Local Agentic AI with a Small Language Model

An intelligent in-car assistant that runs **fully locally**: a LangGraph multi-agent
pipeline over **Phi-3 Mini (via Ollama)**, with **true hybrid RAG** (BM25 + BGE dense
vectors + Reciprocal Rank Fusion), **ChromaDB long-term memory**, **safety-gated tool
calling**, and a **per-request explainability trace** rendered live in a React dashboard.

> Portfolio focus: AI engineering — agent orchestration, memory systems, retrieval,
> reasoning, and tool use. The UI exists to make the AI observable, not to be fancy.

---

## 1. Architecture

```
┌────────────────────────────────────────────────────────────────────────┐
│  React + Tailwind Dashboard                                            │
│  Vehicle state · Chat · Explainability panel (intent, memories, docs,  │
│  reasoning, safety verdict, tool calls, agent trace)                   │
└──────────────────────────────┬─────────────────────────────────────────┘
                               │ REST (FastAPI)
┌──────────────────────────────▼─────────────────────────────────────────┐
│  LangGraph workflow (one run per /chat request)                        │
│                                                                        │
│   commander ─► memory_recall ─►(knowledge?)─► retrieve ─► reasoning    │
│       │                                          │            │        │
│       │                                          └────────────┤        │
│       │                                              (plan?)  ▼        │
│       │                                                    safety      │
│       │                                          allow ──► tools       │
│       │                                  confirm/block ──► respond     │
│       │                                                       │        │
│       └──────────────────────────────► respond ─► reflect ─► memory_update
│                                                                        │
│  Agents: Commander · Memory · Retrieval · Reasoning · Safety ·         │
│          VehicleControl · Reflection                                   │
└───────┬───────────────┬──────────────────┬─────────────────┬───────────┘
        │               │                  │                 │
   ┌────▼────┐    ┌─────▼─────┐      ┌─────▼─────┐     ┌─────▼─────┐
   │ Ollama  │    │ ChromaDB  │      │  SQLite   │     │   Tools   │
   │Phi-3Mini│    │ memories +│      │ history,  │     │ climate,  │
   │ (local) │    │ KB chunks │      │ prefs,    │     │ windows,  │
   └─────────┘    │ BGE-small │      │ logs      │     │ music...  │
                  └───────────┘      └───────────┘     └───────────┘
```

### The core SLM engineering decision
Phi-3 Mini (3.8B) cannot reliably emit valid JSON tool calls or follow complex routing
instructions at the speed required for real-time vehicle interaction. So this system is built **deterministic-first, LLM-enriched**:

| Concern | Primary mechanism | LLM role |
|---|---|---|
| Intent detection | Ordered regex rules | Fallback classifier (validated against label set) |
| Tool selection & args | Slot extraction + context rules | Reasoning narrative for explainability |
| Safety | Hard-coded rules (never an LLM) | none |
| Response wording | — | Primary, with deterministic fallback text |
| Query rewriting, summarization | — | Primary, output validated |

Every LLM call has a timeout guard and a deterministic fallback — the assistant keeps
working (with plainer wording) even if Ollama is down. This is the correct production
pattern for small models and a key talking point in interviews.

---

## 2. Project Structure

```
backend/
  app/
    main.py             FastAPI entry point (startup: DB init, KB ingestion)
    config.py           All settings (model, paths, retrieval params)
    api/routes.py       REST endpoints
    graph/              LangGraph workflow ("graph", not "langgraph", to avoid
      state.py            shadowing the installed langgraph package)
      nodes.py          9 nodes, each delegating to an agent + tracing
      workflow.py       Graph wiring + run_chat() entry point
    agents/
      commander.py      Intent + sentiment + routing + confirmation handling
      retrieval_agent.py  Query rewriting + hybrid search
      memory_agent.py   Recall, preference learning, conversation summarization
      reasoning_agent.py  Context-aware action planning (slot filling + rules)
      safety_agent.py   Plan review: allow / confirm / block
      vehicle_agent.py  Tool execution
      reflection_agent.py Response verification against tool ground truth
      session_store.py  Pending confirmations + last trace
    tools/
      registry.py       Dispatch + tool catalog + SQLite logging
      vehicle_tools.py  climate, windows, sunroof, status
      media_tools.py    music    navigation_tools.py    emergency_tools.py
    memory/
      short_term.py     Recent-turns window (SQLite)
      long_term.py      ChromaDB memory store (dedup, user-scoped, relevance-filtered)
    rag/
      ingest.py         load → chunk → embed → Chroma
      hybrid.py         BM25 + dense + RRF fusion
    embeddings/bge.py   BAAI/bge-small-en-v1.5 singleton (query-prefix aware)
    services/           vehicle simulator, intent rules, sentiment lexicon
    db/database.py      SQLite schema + helpers
  data/knowledge_base/  5 markdown sources (manual, maintenance, troubleshooting,
                        features, FAQ)
  scripts/ingest_kb.py  Force re-ingestion
frontend/
  src/App.jsx           3-pane layout, vehicle polling
  src/components/       Dashboard.jsx · Chat.jsx · AgentPanel.jsx (explainability)
```

---

## 3. Database Schema (SQLite)

```sql
users                (user_id PK, name, created_at)
vehicle_state        (key PK, value JSON, updated_at)        -- simulator truth
conversation_history (id PK, user_id, session_id, role, content, created_at)
preferences          (user_id, key, value, updated_at, PK(user_id, key))
tool_logs            (id PK, user_id, tool_name, arguments, result, success, created_at)
agent_logs           (id PK, session_id, agent, action, detail, created_at)
```

ChromaDB collections: `knowledge_base` (RAG chunks) and `user_memories`
(preference / habit / place / summary / fact, scoped by `user_id` metadata).

---

## 4. Memory Architecture

- **Short-term**: last 8 turns from SQLite, injected verbatim into prompts.
- **Long-term (ChromaDB + BGE)**: retrieved semantically before *every* response;
  near-duplicate memories are upserted instead of accumulating; matches below a
  relevance floor are dropped (noisy memories actively hurt small models).
- **Learning paths**:
  1. *Explicit* — "I prefer 21 degrees" → stored on the spot.
  2. *Behavioural* — setting temperature / picking a genre / navigating somewhere
     updates `preferences` and writes a memory ("Driver's preferred cabin temperature is 21C").
  3. *Summarization* — every 10 turns the SLM compresses the conversation into a
     stored summary, keeping prompts short while preserving context.

Learned preferences feed back into planning: "it's hot" cools the cabin to *your*
temperature, "play music" picks *your* genre.

---

## 5. Hybrid Search (BM25 + Dense + RRF)

1. **Dense**: query embedded with `BAAI/bge-small-en-v1.5` (with BGE's recommended
   query instruction prefix), cosine search in Chroma.
2. **Sparse**: BM25-Okapi over the same chunks (index rebuilt from the Chroma
   collection, so the two retrievers can never drift apart).
3. **Fusion**: Reciprocal Rank Fusion, `score(d) = Σ 1/(60 + rank_r(d))` —
   rank-based, so no score calibration between BM25 and cosine is needed.

Each result records `found_by: {dense: 2, bm25: 1}`, shown in the UI — you can
literally see keyword search and semantic search agreeing or disagreeing.

---

## 6. Safety & Confirmation Flow

The Safety Agent reviews every plan **deterministically** (safety never depends on an SLM):
- Emergency tools: always allowed.
- Opening windows/sunroof in rain or snow → plan is **parked**, driver is asked
  *"Rain is currently detected… Do you still want to continue?"* A "yes" on the next
  turn resumes the exact parked plan; "no" cancels it.
- Sunroof above 120 km/h → blocked.
- Tool-level validation (temperature 16–30 °C, fan 0–5) backstops everything.

The Reflection Agent then checks the final response against the *actual* tool results
and repairs hallucinated success claims.

---

## 7. API

| Endpoint | Description |
|---|---|
| `POST /chat` | Full agentic pipeline; returns response + explainability + vehicle state |
| `POST /tool` | Direct tool execution (testing / UI buttons) |
| `GET /tools` | Tool catalog with schemas |
| `POST /memory/store` · `POST /memory/retrieve` · `GET /memory/all` | Long-term memory |
| `GET /vehicle/status` · `POST /vehicle/action` | Vehicle state + simulator controls |
| `GET /agents/state` | Agent catalog + last execution trace |
| `GET /health` | Liveness |

---

## 8. Setup

### Prerequisites
- Python 3.11+, Node 18+, [Ollama](https://ollama.com) installed and running.

### 1) Pull the model
```bash
ollama pull phi3:mini        # or: tinyllama / gemma:2b — change ollama_model in config.py
```

### 2) Backend
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate                     # Windows
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
First startup downloads the BGE embedding model (~130 MB) and ingests the knowledge
base automatically. API docs: http://localhost:8000/docs

### 3) Frontend
```bash
cd frontend
npm install
npm run dev                                 # http://localhost:5173
```

---

## 9. Demo Script (what to show)

1. **Context-aware reasoning** — open a window from the dashboard-side, then say
   *"It's really hot in here"* → watch the plan: close windows → AC on at your
   preferred temperature, with the reasoning shown in the panel.
2. **Safety + confirmation** — set weather to *rain* on the dashboard, say
   *"Open the windows"* → safety verdict `confirm`, then answer *"yes"* → the parked
   plan resumes and executes.
3. **Personalization** — say *"I prefer the cabin at 21 degrees"*, later say
   *"it's hot"* → it cools to 21, citing the retrieved memory.
4. **Hybrid RAG** — ask *"What does the TPMS warning light mean?"* → see BM25 and
   dense ranks fused with RRF, with source attribution.
5. **Query rewriting** — follow up with *"how do I fix it?"* → the rewritten
   standalone query appears in the panel.
6. **Sentiment** — *"this is so annoying, the AC is STILL not working"* → frustrated
   tone detected, response style adapts.

---

## 10. Development Plan (how this was built, step by step)

| Phase | Deliverable |
|---|---|
| 1 | Config, SQLite schema, defensive Ollama client (fallback-first design) |
| 2 | Vehicle simulator + rule-based intent/sentiment services |
| 3 | Tool layer + registry with logging |
| 4 | BGE embeddings singleton; ChromaDB long-term memory with dedup |
| 5 | RAG ingestion (markdown-aware chunking) + hybrid retriever (BM25/dense/RRF) |
| 6 | Specialized agents (commander → reflection) |
| 7 | LangGraph state, nodes, conditional edges, confirmation flow |
| 8 | FastAPI surface |
| 9 | React dashboard with live explainability |
| 10 | Knowledge base authoring, demo script, docs |

### Ideas for extension
- WebSocket streaming of node-by-node graph progress
- LangGraph checkpointing (SqliteSaver) for durable graph state
- Retrieval evaluation harness (recall@k for BM25 vs dense vs hybrid)
- Voice I/O via Whisper.cpp + Piper, multi-user profiles, weather API integration

---

## 11. Tech Stack

FastAPI · LangChain · LangGraph · Ollama (Phi-3 Mini) · ChromaDB ·
BAAI bge-small-en-v1.5 · rank-bm25 (RRF fusion) · SQLite · React · TailwindCSS · Vite
