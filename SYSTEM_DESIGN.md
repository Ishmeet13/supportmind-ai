# System Design

Seven diagrams that cover SupportMind from every angle that matters — who uses it, how it's structured internally, how the database is laid out, what happens during a complex query, how the state machine works, and how everything runs on a real machine.

The first three follow the C4 model (context → containers → components). After that it's an ERD, a sequence diagram for the most interesting query type, a state machine for the LangGraph graph, and a deployment view.

---

## 1. System Context

> *Zoom out as far as possible — who uses this, and what does it touch outside itself.*

![System Context Diagram](docs/01_system_context.png)

Two kinds of people use SupportMind. John, the support executive, uses the Streamlit UI and just types questions in plain English. A developer or power user can connect via Claude Desktop and call the same tools directly through the MCP protocol — useful if you want to build automations on top of it or pipe results somewhere else.

The only thing SupportMind reaches out to is the OpenAI API — for LLM calls when agents are reasoning, and for embeddings when documents are ingested or searched. Everything else — the database, the vector store, uploaded PDFs — stays on the local machine. No cloud infrastructure, no data leaving your machine except what goes to OpenAI.

---

## 2. Container Diagram

> *What are the major moving pieces, and how do they talk to each other.*

![Container Diagram](docs/02_container.png)

Two processes, same machine, same conda environment:

| Process | Technology | How it runs |
|---|---|---|
| Streamlit UI | Python / Streamlit | HTTP on `localhost:8501` |
| MCP Server | Python / FastMCP | stdio — Claude Desktop spawns it as a subprocess |

The LangGraph pipeline isn't a separate process — it's a library that runs inside the Streamlit process, invoked every time a user sends a message. The Vector Store Manager is the same deal — just a module that wraps ChromaDB, called directly from within Streamlit.

The two processes share the same files on disk. Streamlit is the only one that writes to the database, so there are no conflicts in practice.

---

## 3. Component Diagram

> *Inside the agent pipeline — which modules exist and how they depend on each other.*

![Component Diagram](docs/03_component.png)

The codebase is split into four directories that each own a distinct layer:

- `agents/` — the graph, the node functions, and the state definition. This is the orchestration layer.
- `tools/` — 14 LangChain `@tool` functions, split across three files by concern. The agents call these; the tools don't know anything about the agents.
- `vectorstore/` — a thin wrapper around ChromaDB. Handles ingestion, chunking, search, and deletion.
- `database/` — SQLAlchemy ORM models and the data seeder. The tools query through these models.

The deliberate choice here was to keep each layer ignorant of the layers above it. `sql_tools.py` only knows about SQLAlchemy models — it has no idea it's being called from a LangGraph node. `nodes.py` knows about tools but nothing about the database directly. Nothing is tangled, which makes the whole thing easy to test and extend.

---

## 4. Entity Relationship Diagram

> *The SQLite schema — what's stored, what type it is, and how the tables relate.*

![ER Diagram](docs/04_er_diagram.png)

Three tables in SQLite, plus ChromaDB for the documents:

**CUSTOMERS** holds one row per customer. `satisfaction_avg` is denormalised — computed from resolved ticket scores at seed time rather than being a live aggregation. This is a deliberate tradeoff: it means the data is slightly stale, but it avoids running a subquery on every single customer lookup.

**SUPPORT_TICKETS** is the busiest table. The `sentiment` column (positive / neutral / negative) is seeded with synthetic values here, but in a real deployment this would come from an NLP classifier running on new ticket descriptions as they arrive. Same goes for `satisfaction_score` — it's populated at resolution time, so open tickets have a null there.

**INTERACTIONS** stores the message thread for each ticket — one row per exchange. `direction` tells you whether it was the customer talking (`inbound`) or the agent (`outbound`). `ticket_id` is nullable because some interactions happen at the account level, not tied to any specific ticket.

Policy documents live in **ChromaDB**, not SQLite. Each document is split into chunks and stored with `source`, `page`, `file_hash`, and the embedded content vector. The `file_hash` (MD5 of the raw bytes) is what prevents a document from being re-ingested if you upload it a second time.

Relationships: one customer has many tickets, one customer has many interactions, one ticket has many interactions.

---

## 5. Sequence Diagram — Hybrid Query

> *The most interesting flow — a question that needs both customer data and policy information at the same time.*

![Sequence Diagram](docs/05_sequence_hybrid.png)

This is the flow that justifies the multi-agent architecture. When John asks *"Does Ema qualify for a refund on her cancelled order?"*, a single RAG agent can't answer it — you need Ema's actual ticket data AND the refund policy, and you need them combined into one coherent answer.

Here's what actually happens step by step:

1. The classifier looks at the question and returns `query_type = "hybrid"` — it recognises both a customer reference and a policy question.
2. The SQL agent runs its ReAct loop: searches for Ema by name, pulls her customer record, fetches her open tickets, produces a structured summary.
3. That summary gets stored in `sql_result` on the shared state, and the graph routes to the RAG agent next.
4. The RAG agent embeds the query, pulls the most relevant chunks from the refund policy document, and produces a policy summary with source citations.
5. The synthesizer receives both `sql_result` and `rag_result`, and writes one answer that references Ema's specific situation against what the policy actually says.

The routing between SQL → RAG → Synthesizer is deterministic — it's conditional edges in the LangGraph StateGraph, not the LLM deciding what to do on its own. That's the whole point of building a graph rather than letting a single agent loose with all 14 tools.

---

## 6. LangGraph State Machine

> *How the graph actually transitions — every path a query can take from start to finish.*

![State Machine Diagram](docs/06_state_machine.png)

Every query enters at the Classifier and exits at the Synthesizer. The path in between depends entirely on what `query_type` the classifier returns:

| query_type | Path |
|---|---|
| `sql` | Classifier → SQL Agent → Synthesizer |
| `rag` | Classifier → RAG Agent → Synthesizer |
| `hybrid` | Classifier → SQL Agent → RAG Agent → Synthesizer |
| `analytics` | Classifier → Analytics Agent → Synthesizer |
| `general` | Classifier → Synthesizer (skips all agents) |

The `AgentState` TypedDict is what gets passed between nodes. `sql_result`, `rag_result`, and `analytics_result` all start as `None` — each agent fills in its own field, and the Synthesizer checks which ones are populated before deciding how to structure the response. The `agent_trace` list accumulates a log entry from every node, which is what powers the expandable trace panel in the UI.

Inside the SQL and RAG nodes, there's a second loop happening — the ReAct loop inside `create_react_agent`. That's the Thought → Action → Observation cycle that lets the agent make multiple tool calls before producing a final answer. The outer LangGraph graph doesn't see any of that — it just receives the final `sql_result` or `rag_result` string.

---

## 7. Deployment Diagram

> *How everything lands on an actual machine — processes, files, ports, and what calls what.*

![Deployment Diagram](docs/07_deployment.png)

Everything runs on one machine, inside one conda environment called `supportmind`. Two processes, both started from the terminal:

**Streamlit** (`streamlit run ui/app.py`, port 8501) is the main process. It serves the browser UI, runs the LangGraph pipeline when users send messages, handles PDF uploads, and makes HTTPS calls to OpenAI. It's also the only process that writes to the SQLite database.

**MCP Server** (`python -m mcp_server.server`) runs on stdio transport. Claude Desktop spawns it as a child process and communicates through stdin/stdout — there's no port, no HTTP, no auth. It exposes 12 tools and 1 resource, and also calls OpenAI when those tools involve LLM reasoning.

Both processes read from the same files in `data/` — the SQLite database, the ChromaDB directory, and the uploads folder. This works fine because they're not trying to write at the same time.

The one thing that trips people up with the MCP server: Claude Desktop launches it without your shell's environment, so `PYTHONPATH` isn't set and Python can't find the project modules. The fix is to set it explicitly in `claude_desktop_config.json` — see the README for the exact config.

---

## Why These Decisions Were Made

Rather than a dry table, here's the actual reasoning behind the non-obvious choices:

**LangGraph over a single ReAct agent** — the early prototype used one agent with all 14 tools. It worked but was inconsistent: the same question phrased slightly differently would sometimes hit SQL, sometimes RAG, sometimes both. Moving to a classifier-first graph made routing deterministic and auditable.

**Pre-written SQL queries over NL-to-SQL** — NL-to-SQL is impressive but unreliable. It hallucinates column names and joins in ways that are hard to debug. Having 7 pre-written tool functions means the SQL never changes — the LLM just picks which function to call and what arguments to pass.

**Separate synthesizer node** — it would have been simpler to have each agent write the final answer. The reason not to: tone and formatting are a different concern from data retrieval. Having a dedicated synthesizer means you can tune how responses are written without touching any agent or tool code.

**MD5 for deduplication** — the alternative was tracking ingested files in a separate metadata table. MD5 on the raw bytes is simpler and handles the case where someone renames a file before re-uploading — same content, same hash, skip it.

**ChromaDB locally over a managed vector service** — Pinecone or Weaviate Cloud would work fine here too, but they'd introduce an external dependency and require API keys. Local ChromaDB means the whole system runs air-gapped except for OpenAI.

**stdio for MCP transport** — the alternative is HTTP/SSE transport, which needs a running server on a port. stdio is simpler: Claude Desktop manages the process lifecycle, there's nothing to keep running in the background, and there's no port to conflict with.
