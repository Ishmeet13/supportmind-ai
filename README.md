# SupportMind AI

A multi-agent system that lets customer support teams query their data and policy documents using plain English. Built with LangGraph, LangChain, ChromaDB, SQLite, and a FastMCP server — all wired together behind a Streamlit interface.

**Demo:** [https://www.loom.com/share/9019919d2c704673ab6137972df0936c]

---

## The Problem It Solves

Picture John, a support exec juggling three browser tabs — one for the customer database, one for the ticket system, one for a PDF folder of company policies. A customer calls about a refund. John has to manually cross-reference who they are, what their history looks like, and what the policy actually says. Every answer takes 3-4 minutes of digging.

SupportMind collapses that into a single natural language question. John types *"Ema has a billing dispute about a cancelled order — what does our refund policy say and what are her open tickets?"* and gets a complete, grounded answer in under 20 seconds.

---

## What's Actually Built Here

This isn't a chatbot wrapper around a single API call. There are five distinct agents working together:

- A **classifier** that reads every incoming query and decides which agent(s) should handle it
- A **SQL agent** that translates natural language into database queries against real customer and ticket data
- A **RAG agent** that does semantic search over uploaded policy PDFs using ChromaDB
- An **analytics agent** that computes aggregate metrics — CSAT trends, agent performance, at-risk customers
- A **synthesizer** that takes whatever those agents returned and writes one coherent answer

For hybrid questions (like the Ema example above), the SQL and RAG agents both run, and the synthesizer merges their outputs.

On top of that there's a proper **MCP server** built with FastMCP — 12 tools exposed via the Model Context Protocol so any MCP-compatible client (Claude Desktop, Cursor, etc.) can use the same backend directly.

---

## Tech Stack

| Layer | Technology | Why |
|---|---|---|
| Agent orchestration | LangGraph | StateGraph gives explicit control over routing — cleaner than `AgentExecutor` for multi-agent flows |
| LLM | OpenAI GPT-4o-mini / Anthropic Claude | Configurable via `.env` |
| Embeddings | OpenAI text-embedding-3-small | Fast, cheap, good enough for policy docs |
| Structured data | SQLite + SQLAlchemy | Zero setup, portable, fits the problem size |
| Vector store | ChromaDB (persistent) | Local, no infra needed, good LangChain integration |
| Document loading | PyPDF | Handles real PDFs cleanly |
| MCP server | FastMCP (official Anthropic SDK) | Native MCP protocol, not a custom REST shim |
| UI | Streamlit | Gets out of the way and lets the agent logic be the interesting part |

---

## Project Structure

```
customer-support-ai/
├── config.py                   # Central config + LLM/embedding factory functions
├── setup.py                    # One-time init: DB tables, seed data, PDF ingestion
├── run.py                      # Launcher
├── generate_sample_pdfs.py     # Creates 4 realistic policy PDFs for demo
│
├── agents/
│   ├── state.py                # AgentState TypedDict — the shared state across all nodes
│   ├── nodes.py                # One function per agent node (classifier, sql, rag, analytics, synthesizer)
│   └── graph.py                # LangGraph StateGraph assembly + run_agent() public API
│
├── tools/
│   ├── sql_tools.py            # 7 LangChain @tools for customer/ticket queries
│   ├── rag_tools.py            # 3 tools for document search and KB management
│   └── analytics_tools.py     # 4 tools for metrics, trends, agent perf, churn risk
│
├── vectorstore/
│   └── manager.py              # ChromaDB wrapper: ingest, search, delete, stats
│
├── database/
│   ├── models.py               # SQLAlchemy ORM: Customer, SupportTicket, Interaction
│   └── seed.py                 # Synthetic dataset: 20 customers, ~80 tickets
│
├── mcp_server/
│   └── server.py               # FastMCP server exposing all tools + 1 resource
│
├── ui/
│   └── app.py                  # Streamlit frontend
│
├── docs/                       # System design diagrams (PNG)
│
├── README.md
├── ARCHITECTURE.md             # Deep technical design decisions
├── DEVELOPMENT.md              # Dev journal — bugs hit, how to extend the system
└── SYSTEM_DESIGN.md            # 7 architecture diagrams with explanations
```

---

## Getting Started

### Prerequisites

- Python 3.11+
- Conda or venv
- An OpenAI API key (or Anthropic — both supported)

### Setup

```bash
# 1. Clone the repo
git clone https://github.com/yourusername/customer-support-ai.git
cd customer-support-ai

# 2. Create environment
conda create -n supportmind python=3.11 -y
conda activate supportmind

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY
```

### .env Configuration

```env
# Required
OPENAI_API_KEY=sk-...

# Optional — defaults shown
LLM_MODEL=gpt-4o-mini
EMBEDDING_MODEL=text-embedding-3-small
LLM_PROVIDER=openai        # or "anthropic"
```

To use Anthropic instead:

```env
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
LLM_MODEL=claude-3-5-haiku-20241022
# Note: embeddings still use OpenAI, so keep OPENAI_API_KEY set
```

### Initialize

```bash
python setup.py
```

This creates the SQLite database, seeds it with 20 synthetic customers and ~80 tickets across 5 categories, generates 4 sample policy PDFs, and ingests them into ChromaDB. One command, everything ready.

### Run

```bash
streamlit run ui/app.py
```

App opens at `http://localhost:8501`.

---

## Features

### Chat with memory and trace visibility
The chat interface keeps the last 10 turns in context so follow-up questions work naturally — you can ask "what about Raj?" after asking about Ema and it knows what you mean. Every response has an expandable **Agent Trace** showing which agents ran, what they found, and how long each step took. Useful for demos, useful for debugging.

### Smart query routing
Before any tools run, a classifier reads the question and decides which agents should handle it:

| Query type | Example | What runs |
|---|---|---|
| `sql` | "Show me Ema Thompson's tickets" | SQL → Synthesizer |
| `rag` | "What's the return policy?" | RAG → Synthesizer |
| `hybrid` | "Does Ema qualify for a refund?" | SQL → RAG → Synthesizer |
| `analytics` | "How are our agents performing?" | Analytics → Synthesizer |
| `general` | "Thanks, that's helpful" | Synthesizer only |

Hybrid is the interesting one — it runs both SQL and RAG sequentially and merges the results. So "does Ema qualify for a refund?" actually pulls her ticket history from SQLite AND the relevant refund policy from ChromaDB before writing an answer.

### Knowledge base management
The Knowledge Base tab handles everything — upload PDFs or TXT files, see what's indexed, remove documents you no longer need, and test retrieval directly with a search box before querying. Documents are chunked at 800 tokens with 100-token overlap, embedded via OpenAI, and stored in ChromaDB. Uploading the same file twice is a no-op — MD5 hash deduplication handles it.

### Analytics dashboard
Six live Plotly charts on the Analytics tab: tickets by category, status, and priority; customer plan distribution; sentiment breakdown; and a recent customer table. All querying directly from SQLite so the numbers are always current.

### At-risk customer detection
The analytics agent has a tool that scores customers against three signals — multiple open high-priority tickets, low satisfaction average, inactive or suspended status. Useful for identifying who needs a proactive outreach before they churn.

### Export
The conversation history downloads as JSON from the sidebar — handy for sharing a session or keeping a record of what was looked up.

---

## MCP Server

The MCP server runs alongside the Streamlit app and exposes the same underlying tools via the Model Context Protocol. This means any MCP-compatible client can use SupportMind as a data source — not just the Streamlit UI.

**Tools exposed (12):**

| Tool | What it does |
|---|---|
| `find_customer` | Search by name or email |
| `customer_overview` | Full profile + ticket summary |
| `customer_tickets` | All tickets for a customer |
| `ticket_details` | Single ticket + full interaction history |
| `open_tickets` | List open tickets with priority/category filters |
| `search_tickets` | Keyword search across ticket titles and descriptions |
| `search_policies` | Semantic search over policy documents |
| `list_policies` | Show what's in the knowledge base |
| `support_analytics` | Full analytics snapshot |
| `ticket_trends` | Trends over configurable time window |
| `agent_performance` | Per-agent CSAT, resolution rate, time |
| `at_risk_customers` | Churn risk identification |

**Resource exposed:**
- `supportmind://stats` — live DB and knowledge base stats

### Connecting to Claude Desktop

Add this to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "supportmind": {
      "command": "/path/to/envs/supportmind/bin/python",
      "args": ["-m", "mcp_server.server"],
      "cwd": "/path/to/customer-support-ai",
      "env": {
        "PYTHONPATH": "/path/to/customer-support-ai"
      }
    }
  }
}
```

Replace the paths with your actual values (`which python` gives you the Python path). Restart Claude Desktop and SupportMind will appear under `+` → Connectors.

---

## Sample Queries to Try

**Customer lookups**
- `Give me a full overview of customer Ema Thompson`
- `Show me all open critical tickets`
- `Which customers are at risk of churning?`

**Policy questions**
- `What is the refund policy for digital products?`
- `How long does a customer have to return a physical product?`
- `What are our SLA response times for Premium customers?`

**Hybrid questions**
- `Ema wants a refund on her cancelled order — does she qualify?`
- `Raj Patel is asking about his account suspension — what does our policy say?`

**Analytics**
- `Give me a support performance summary`
- `How are ticket volumes trending over the last 30 days?`
- `Which support agent has the best resolution rate?`

---

## Data

The synthetic dataset was generated using Faker and includes:

- **20 customers** across Basic, Standard, and Premium plans with realistic profiles
- **~80 support tickets** across 5 categories: billing, technical, returns, account, general
- **Interaction history** on every ticket (inbound/outbound messages per channel)
- **4 policy documents**: Refund Policy, Return Policy, Privacy Policy, Service Level Agreement

Named customers like Ema Thompson, Alex Rivera, Raj Patel, and others are included for consistent demo queries.

---

## Running Tests

```bash
# Verify DB setup
python -c "from database.seed import seed_database; seed_database()"

# Verify all tools load
python -c "from tools.sql_tools import SQL_TOOLS; from tools.rag_tools import RAG_TOOLS; from tools.analytics_tools import ANALYTICS_TOOLS; print('All tools OK')"

# Verify graph compiles
python -c "from agents.graph import build_graph; build_graph().compile(); print('Graph OK')"

# Verify MCP server starts
python -m mcp_server.server  # Should hang waiting for a client — that's correct
```

---

---

## Troubleshooting

These are real issues that came up during development — not hypothetical ones.

**`ImportError: cannot import name 'func' from 'database.models'`**

`func` is a SQLAlchemy helper, not something exported from `database.models`. Fix the import in `ui/app.py`:

```python
# Wrong
from database.models import Customer, SessionLocal, SupportTicket, func

# Right
from database.models import Customer, SessionLocal, SupportTicket
from sqlalchemy import func
```

Or run this one-liner from the project root:

```bash
sed -i '' 's/from database.models import Customer, SessionLocal, SupportTicket, func/from database.models import Customer, SessionLocal, SupportTicket\nfrom sqlalchemy import func/' ui/app.py
```

---

**`TypeError: create_react_agent() got unexpected keyword arguments: {'state_modifier': ...}`**

The `state_modifier` parameter was renamed to `prompt` in newer versions of LangGraph. Fix all three agents at once:

```bash
sed -i '' 's/state_modifier=/prompt=/g' agents/nodes.py
```

---

**`ModuleNotFoundError: No module named 'mcp_server'` in Claude Desktop logs**

Claude Desktop spawns the MCP server as a subprocess without inheriting your shell's `PYTHONPATH`. Fix by adding `PYTHONPATH` explicitly to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "supportmind": {
      "command": "/opt/anaconda3/envs/supportmind/bin/python",
      "args": ["-m", "mcp_server.server"],
      "cwd": "/path/to/customer-support-ai",
      "env": {
        "PYTHONPATH": "/path/to/customer-support-ai"
      }
    }
  }
}
```

Check logs at `~/Library/Logs/Claude/mcp-server-supportmind.log` if the connector still does not appear after restarting Claude Desktop.

---

**MCP server hangs when run from terminal**

Expected behaviour — the stdio transport waits for a client to connect. It is not frozen, it is running correctly. Press `Ctrl+C` to stop it. In normal use it is always launched by Claude Desktop, not run manually.

---

**ChromaDB relevance scores are negative**

`similarity_search_with_relevance_scores` can return negative values when documents are ingested as `.txt` files. This is a ChromaDB cosine distance quirk and does not affect retrieval quality — the right chunks are still returned in the right order. You will see a `UserWarning` in the terminal but the RAG agent works correctly.

---

**`chromadb` installation fails on Mac ARM**

```bash
pip install chromadb --no-binary chromadb
```

---

**`sqlite3` version error with ChromaDB on Mac**

```bash
pip install pysqlite3-binary
```

Then add to the very top of `config.py`:

```python
__import__('pysqlite3')
import sys
sys.modules['sqlite3'] = sys.modules.pop('pysqlite3')
```

---

**Port 8501 already in use**

```bash
streamlit run ui/app.py --server.port 8502
```

---

**`openai.AuthenticationError`**

Your `.env` file either has no `OPENAI_API_KEY` set or the key has extra spaces around the `=`. It should look exactly like:

```env
OPENAI_API_KEY=sk-proj-abc123...
```

No quotes, no spaces around `=`.

---

## Documentation

| File | Contents |
|---|---|
| `README.md` | Project setup, features, usage instructions |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | Why each technical decision was made |
| [`DEVELOPMENT.md`](DEVELOPMENT.md) | Dev journal — bugs hit, how to extend the system |
| [`SYSTEM_DESIGN.md`](SYSTEM_DESIGN.md) | 7 architecture diagrams with detailed explanations |

---

## System Design

For detailed architecture diagrams — system context, container diagram, component diagram, ER diagram, sequence diagram, state machine, and deployment topology — see **[SYSTEM_DESIGN.md](SYSTEM_DESIGN.md)**.

---

## License

MIT
