# Development Notes

A behind-the-scenes look at how this was built — decisions made, problems hit, and things worth knowing if you're extending it.

---

## Where to Start if You're New to This Codebase

Read the files in this order:

1. `agents/state.py` — tiny file, but it's the contract everything else is built around
2. `agents/graph.py` — shows the overall flow in ~60 lines
3. `agents/nodes.py` — the actual logic inside each node
4. `tools/sql_tools.py` — representative example of how tools are structured
5. `ui/app.py` — only after you understand the agents; the UI is just a shell

Don't start with `ui/app.py`. It's the biggest file and the least interesting one architecturally.

---

## Decisions worth explaining

### Why a classifier-first graph instead of one big agent

The first version of this used a single ReAct agent with all 14 tools dumped into it at once. It technically worked, but it was flaky — the same question phrased slightly differently would hit SQL one time, RAG the next, and occasionally both or neither. That kind of inconsistency is fine in a demo but unusable in practice.

Switching to an explicit classifier that runs first and sets `query_type` before any tools fire made the routing deterministic. You can read the graph code and know exactly which agents will run for a given query type — no surprises. The tradeoff is one extra LLM call per query, but that's a small price for predictability.

### Why pre-written SQL tools instead of NL-to-SQL

NL-to-SQL is one of those things that looks great in demos. In practice it hallucinates column names, makes up joins that don't exist, and fails silently in ways that are hard to catch. Not ideal when you're querying real customer data.

The approach here is different: 7 pre-written SQLAlchemy query functions, each doing one specific thing. The LLM picks which function to call and what arguments to pass — but the SQL itself is static code that you can read, test, and trust. More boring to build, much more reliable to run.

### Why a separate synthesizer node

It would have been simpler to have each agent write the final answer directly. The reason not to: how an answer should be worded is a completely separate concern from how the data was retrieved.

With a dedicated synthesizer node, you can change the tone, structure, and formatting of every response just by editing the synthesizer's system prompt — without touching any of the retrieval agents. You can also swap in a different model for the synthesizer independently. Separation of concerns, applied at the agent level.

---

## Problems and How They Were Solved

### `state_modifier` deprecated in newer LangGraph

`create_react_agent` removed the `state_modifier` parameter in a recent release. The fix is just renaming it to `prompt`. This broke silently at runtime — the error message was a generic TypeError, not obvious at all.

```python
# Before (broke with newer langgraph)
agent = create_react_agent(llm, tools, state_modifier=SYSTEM_PROMPT)

# After
agent = create_react_agent(llm, tools, prompt=SYSTEM_PROMPT)
```

If you upgrade LangGraph and things break, this is the first thing to check.

### ChromaDB negative relevance scores

`similarity_search_with_relevance_scores` returned negative values for `.txt` files. This is a known ChromaDB quirk — relevance scores are computed differently depending on the distance metric, and some configurations return values outside [0,1].

The practical impact was just cosmetic (the scores in the test search UI looked wrong). The actual retrieval was fine — the right chunks were returned in the right order. You could switch to `similarity_search_with_score` which returns raw distance values and interpret them accordingly.

### MCP server `No module named 'mcp_server'`

Claude Desktop launches the Python subprocess without inheriting your shell's PATH or PYTHONPATH. So even though `python -m mcp_server.server` works fine in your terminal, it fails when Claude Desktop tries the same thing.

The fix: set `PYTHONPATH` explicitly in the config so Python knows where to find the project modules:

```json
"env": {
  "PYTHONPATH": "/absolute/path/to/customer-support-ai"
}
```

This is a common gotcha with any MCP server that uses local modules.

### Streamlit `func` import

`func` (SQLAlchemy's function aggregate helper) was accidentally imported from `database.models` in `ui/app.py` — but `database.models` doesn't export it, SQLAlchemy does. Quick fix:

```python
# Wrong
from database.models import Customer, SessionLocal, SupportTicket, func

# Right
from database.models import Customer, SessionLocal, SupportTicket
from sqlalchemy import func
```

---

## Adding a New Agent

If you want to add a fourth agent (say, a "notifications agent" that drafts response emails), here's the pattern:

**1. Add tools in `tools/`**
```python
@tool
def draft_response_email(ticket_id: int, tone: str = "professional") -> str:
    """Draft a response email for a support ticket."""
    ...
```

**2. Add a node in `agents/nodes.py`**
```python
EMAIL_SYSTEM = "You are a support communication specialist..."

def email_agent_node(state: dict) -> dict:
    from langgraph.prebuilt import create_react_agent
    llm = config.get_llm(temperature=0.3)  # slightly higher temp for writing
    agent = create_react_agent(llm, EMAIL_TOOLS, prompt=EMAIL_SYSTEM)
    result = agent.invoke({"messages": [HumanMessage(content=state["query"])]})
    last_ai = next(
        (m.content for m in reversed(result["messages"]) if isinstance(m, AIMessage)),
        "No result.",
    )
    return {
        "email_result": last_ai,
        "agent_trace": ["✉️ Email Agent completed"],
    }
```

**3. Add the field to `AgentState` in `agents/state.py`**
```python
email_result: Optional[str]
```

**4. Register the node and edges in `agents/graph.py`**
```python
g.add_node("email_agent", email_agent_node)
# Add "email" to the classifier's output options
# Add conditional edge routing to it
# Add edge from email_agent to synthesizer
```

**5. Update the classifier prompt in `agents/nodes.py`** to include "email" as a valid category with a description.

**6. Expose via MCP in `mcp_server/server.py`** if you want it available in Claude Desktop too.

---

## Extending the Knowledge Base

The RAG pipeline supports any PDF or plain text file. Some document types that would work well:

- Shipping and delivery policies
- Terms of service
- Product FAQs
- Onboarding guides
- Escalation procedures

Chunk size (currently 800 tokens) might need tuning depending on your document structure. Longer, denser documents benefit from smaller chunks with more overlap. Short FAQ-style documents can use larger chunks.

---

## Swap OpenAI for Another Provider

Everything goes through `config.get_llm()` and `config.get_embeddings()`. To add a new provider:

```python
# In config.py
def get_llm(temperature=0.0, streaming=False):
    if LLM_PROVIDER == "anthropic":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(model=LLM_MODEL, ...)
    if LLM_PROVIDER == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(model=LLM_MODEL, temperature=temperature)
    # default: openai
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=LLM_MODEL, ...)
```

For a fully local setup: Ollama for the LLM + a local embedding model (e.g. `nomic-embed-text` via Ollama). ChromaDB and SQLite are already local, so you'd have a zero-cloud-dependency deployment. The only adjustment is that local models are slower and the quality of the classifier output drops with smaller models — you might need a more explicit classifier prompt.

---

## Performance Notes

On a MacBook Pro M2 with GPT-4o-mini:
- SQL queries: ~4-6 seconds (one LLM call for classification + 1-2 tool calls)
- RAG queries: ~5-8 seconds (classification + embedding + retrieval + synthesis)
- Hybrid queries: ~12-18 seconds (classification + SQL tools + RAG tools + synthesis)
- Analytics queries: ~8-12 seconds (classification + aggregate queries + synthesis)

The bottleneck is always the number of LLM calls, not the database or vector store. If you need faster responses, the most effective levers are:
1. Use a faster model (gpt-4o-mini is already pretty fast)
2. Reduce the number of tool calls by making individual tools return more data per call
3. Add streaming so the user sees tokens as they're generated rather than waiting for the full response
