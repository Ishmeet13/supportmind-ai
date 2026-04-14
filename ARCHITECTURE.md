# Architecture

This document explains the technical decisions behind SupportMind — not just what was built but why each piece was designed the way it was.

---

## The Core Problem with Simple RAG Chatbots

Most "AI chatbot for support" demos do one thing: take a user question, embed it, find similar chunks from a document, stuff them into a prompt, and return an answer. That works fine if your entire world is PDFs.

But real support work spans two completely different data types:

1. **Structured data** — customer records, ticket history, satisfaction scores. This lives in a database and is best accessed with precise queries, not fuzzy semantic search.
2. **Unstructured data** — policy documents, knowledge base articles, FAQs. This is where RAG belongs.

A single-pipeline system forces you to pick one approach. A multi-agent system lets each data type be handled by the right tool.

---

## Why LangGraph

The short answer: explicit control over agent routing.

The longer answer: LangChain's `AgentExecutor` and similar abstractions treat the agent loop as a black box — the model decides what tool to call next, you get the final answer. That's fine for simple single-agent setups. But when you have multiple specialised agents and need to decide *which agents run* and *in what order* based on the query type, you want a directed graph where the routing logic is code you wrote, not something the LLM figured out on its own.

LangGraph gives you that. The graph looks like this:

```
                    ┌─────────────┐
                    │    START    │
                    └──────┬──────┘
                           │
                    ┌──────▼──────┐
                    │  Classifier │  ← LLM call that returns query_type
                    └──────┬──────┘
                           │
           ┌───────────────┼───────────────┬──────────────┐
           │               │               │              │
    ┌──────▼──────┐  ┌─────▼──────┐  ┌────▼──────┐  ┌───▼────────┐
    │  SQL Agent  │  │  RAG Agent │  │ Analytics │  │ Synthesizer│
    └──────┬──────┘  └─────┬──────┘  │   Agent   │  │  (general) │
           │               │         └────┬──────┘  └───┬────────┘
           │               │              │              │
           │   (hybrid)    │              │              │
           └────► RAG ─────┘              │              │
                           │              │              │
                    ┌──────▼──────────────▼──────────────▼──┐
                    │              Synthesizer               │
                    └──────────────────┬────────────────────┘
                                       │
                                    ┌──▼──┐
                                    │ END │
                                    └─────┘
```

The classifier runs first on every query and produces a `query_type` string. Conditional edges in the graph then route to the appropriate node(s). For hybrid queries, the SQL agent runs first, then hands off to the RAG agent, then both results go to the synthesizer. This is deterministic — not "hope the LLM decides to call both tools."

---

## Agent Design

### Classifier Node

A single LLM call with a strict system prompt that returns JSON:

```json
{"query_type": "hybrid", "reasoning": "Query asks about customer data and policy"}
```

The reasoning field isn't used programmatically — it's just for the agent trace display. The query_type drives the conditional edge.

Five categories: `sql`, `rag`, `hybrid`, `analytics`, `general`. General means skip straight to the synthesizer — no tools needed for conversational replies.

### SQL Agent Node

Uses `create_react_agent` (LangGraph prebuilt) with the 7 SQL tools. The ReAct loop means the agent can chain tool calls — for example, `search_customers` to find the customer ID, then `get_customer_tickets` using that ID. The tools themselves are plain SQLAlchemy queries, not NL-to-SQL translation — this gives better reliability and no hallucinated column names.

**Tools:**
- `search_customers` — fuzzy name/email match
- `get_customer_by_id` — exact lookup
- `get_customer_tickets` — all tickets for a customer
- `get_ticket_details` — single ticket + interaction history
- `get_customer_overview` — full profile + ticket summary in one call (reduces round trips)
- `list_open_tickets` — filterable by priority and category
- `search_tickets_by_keyword` — full-text search across title and description

### RAG Agent Node

Also uses `create_react_agent` with the 3 RAG tools. The main tool — `search_policy_documents` — calls ChromaDB's `similarity_search_with_score` with k=5, returns chunks with their source document and page number. The agent is prompted to always cite its source.

**Why not a simple retrieval chain?** Because the agent can reason about what it finds. If the first search doesn't return useful results, it can reformulate the query. A static retrieval chain can't do that.

### Analytics Agent Node

The analytics tools don't use ChromaDB or LLM-generated SQL — they're precomputed SQLAlchemy aggregations. The agent's job is to pick the right tool and then interpret the numbers in context.

`identify_at_risk_customers` is the most interesting one — it applies a simple multi-signal scoring function: open high-priority tickets + low CSAT + account status, weighted by count. Not ML, just logic. Fast and explainable.

### Synthesizer Node

Receives whatever the upstream agents produced (`sql_result`, `rag_result`, `analytics_result` — any combination) and writes one answer. For hybrid queries it gets two filled fields and has to interleave them coherently. For general queries it gets nothing and just does conversational response.

The synthesizer has its own system prompt focused on formatting and tone — this separation means you can tune the response style without touching agent logic.

---

## State Design

The state is a TypedDict that every node reads from and writes to. It's the shared contract that holds everything together:

```python
class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], operator.add]  # full conversation history
    query: str                                             # current user query
    query_type: str                                        # set by classifier
    sql_result: Optional[str]                              # set by SQL agent
    rag_result: Optional[str]                              # set by RAG agent
    analytics_result: Optional[str]                        # set by analytics agent
    final_response: str                                    # set by synthesizer
    agent_trace: Annotated[list[str], operator.add]        # accumulates across nodes
```

The `Annotated[list, operator.add]` on `messages` and `agent_trace` tells LangGraph to merge those lists rather than overwrite them — so when the SQL agent adds a trace entry and then the RAG agent adds another, both entries survive. Each node appends without caring what others have already written.

The three result fields (`sql_result`, `rag_result`, `analytics_result`) start as `None` and only get filled in if the relevant agent actually runs. The synthesizer checks which ones are populated — that's how it decides whether it's merging two sources of context or just formatting one.

---

## Vector Store Design

ChromaDB runs in persistent mode — the collection survives restarts and grows as documents are added. Each chunk gets three pieces of metadata:

- `source` — the filename (used for display and deletion)
- `page` — the page number from PyPDF
- `file_hash` — MD5 of the file bytes (used to skip re-ingestion)

Chunking uses `RecursiveCharacterTextSplitter` at 800 tokens with 100-token overlap. The overlap is important for policy documents because key terms like "within 30 days" often appear at the boundary between chunks. Without overlap you'd miss them.

Document deletion works by querying ChromaDB for all chunks where `source == filename` and deleting by ID. Clean and atomic.

---

## MCP Server Design

The MCP server (`mcp_server/server.py`) uses FastMCP — Anthropic's high-level Python SDK for building MCP servers. It wraps the same underlying tool functions used by the LangGraph agents, so there's no duplicated logic.

The server runs on stdio transport, which means Claude Desktop spawns it as a subprocess and communicates via stdin/stdout. This is the standard MCP pattern — no port binding, no HTTP, no auth complexity.

One resource is also exposed: `supportmind://stats` returns a JSON snapshot of DB and KB stats. Resources in MCP are read-only data endpoints — useful for giving a client context about what's available before it starts calling tools.

The key config that makes it work is `PYTHONPATH` — without it, the subprocess can't find the project's modules because it's launched from a different working directory than your terminal.

---

## Database Schema

Three tables in SQLite — simple by design, nothing exotic:

```
customers
  id, name, email, phone, plan, status, joined_date,
  last_activity, total_purchases, country, city, satisfaction_avg

support_tickets
  id, customer_id (FK), title, description, status, priority,
  category, created_at, updated_at, resolved_at, agent_name,
  resolution_notes, satisfaction_score, sentiment

interactions
  id, customer_id (FK), ticket_id (FK), channel, message,
  direction, timestamp, agent_name
```

A couple of fields worth explaining: `satisfaction_avg` on customers is denormalised — computed from resolved ticket scores and stored directly on the row rather than being a live aggregate. Means slightly stale data, but avoids running a subquery every time you look up a customer. In production you'd update it with a background job whenever a ticket closes.

`sentiment` on tickets (positive / neutral / negative) is seeded synthetically here. In a real system it would come from an NLP classifier that runs on the ticket description at creation time — not something you'd populate manually.

---

## What This Would Look Like in Production

A few things were simplified for the scope of this project:

**Authentication** — the Streamlit app has no auth. A real deployment would need SSO in front of it, and the MCP server would need API key validation.

**Database** — SQLite works fine here but wouldn't scale past ~10k tickets with heavy concurrent load. Postgres would be a straightforward swap since the ORM layer abstracts the dialect.

**Embeddings** — documents are re-embedded on every fresh install. Production would persist embeddings and only re-embed changed documents.

**Streaming** — the Streamlit UI waits for the full response before displaying. LangGraph supports streaming token-by-token which would make the UI feel significantly faster — this would be the first UX improvement to make.

**Evaluation** — there's no automated evaluation of retrieval quality or response accuracy. Adding a small eval suite (RAGAS for RAG, SQL accuracy checks) would be important before trusting this for real support decisions.
