import json
import logging

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

import config
from tools.analytics_tools import ANALYTICS_TOOLS
from tools.rag_tools import RAG_TOOLS
from tools.sql_tools import SQL_TOOLS

logger = logging.getLogger(__name__)

CLASSIFY_PROMPT = """You are a query router for a customer support AI system.

Classify the user query into exactly one of these categories:
- "sql"        — needs customer profiles, ticket data, or interaction history
- "rag"        — needs information from policy documents (refund, returns, warranty, SLA, privacy, etc.)
- "hybrid"     — needs BOTH customer data AND policy documents
- "analytics"  — needs aggregate stats, trends, or performance metrics
- "general"    — conversational, greetings, or unrelated questions

Respond with ONLY valid JSON in this format (no markdown, no extra text):
{"query_type": "<category>", "reasoning": "<one sentence>"}"""


def classify_query(state: dict) -> dict:
    llm      = config.get_llm(temperature=0.0)
    response = llm.invoke([SystemMessage(content=CLASSIFY_PROMPT), HumanMessage(content=state["query"])])
    try:
        raw = response.content.strip().lstrip("```json").rstrip("```").strip()
        parsed     = json.loads(raw)
        query_type = parsed.get("query_type", "general")
        reasoning  = parsed.get("reasoning", "")
    except (json.JSONDecodeError, AttributeError):
        query_type = "general"
        reasoning  = "Classification failed, defaulting to general."
    return {
        "query_type":  query_type,
        "agent_trace": [f"🔍 Classifier → **{query_type.upper()}** | {reasoning}"],
    }


SQL_SYSTEM = """You are a customer support data specialist with access to a customer database.
Use the available tools to answer questions about customers, tickets, and interactions.
Always retrieve the data first, then provide a clear and helpful summary."""


def sql_agent_node(state: dict) -> dict:
    from langgraph.prebuilt import create_react_agent
    llm    = config.get_llm(temperature=0.0)
    agent  = create_react_agent(llm, SQL_TOOLS, prompt=SQL_SYSTEM)
    result = agent.invoke({"messages": [HumanMessage(content=state["query"])]})
    answer = next((m.content for m in reversed(result["messages"]) if isinstance(m, AIMessage)), "No result.")
    return {"sql_result": answer, "agent_trace": ["🗃️ SQL Agent completed"]}


RAG_SYSTEM = """You are a policy knowledge specialist. Use the document search tools to find
accurate information from company policy documents. Always cite the source document and page number."""


def rag_agent_node(state: dict) -> dict:
    from langgraph.prebuilt import create_react_agent
    llm    = config.get_llm(temperature=0.0)
    agent  = create_react_agent(llm, RAG_TOOLS, prompt=RAG_SYSTEM)
    result = agent.invoke({"messages": [HumanMessage(content=state["query"])]})
    answer = next((m.content for m in reversed(result["messages"]) if isinstance(m, AIMessage)), "No result.")
    return {"rag_result": answer, "agent_trace": ["📄 RAG Agent completed"]}


ANALYTICS_SYSTEM = """You are a business intelligence specialist for a customer support team.
Use the analytics tools to compute metrics and insights. Present data clearly with key takeaways."""


def analytics_agent_node(state: dict) -> dict:
    from langgraph.prebuilt import create_react_agent
    llm    = config.get_llm(temperature=0.0)
    agent  = create_react_agent(llm, ANALYTICS_TOOLS, prompt=ANALYTICS_SYSTEM)
    result = agent.invoke({"messages": [HumanMessage(content=state["query"])]})
    answer = next((m.content for m in reversed(result["messages"]) if isinstance(m, AIMessage)), "No result.")
    return {"analytics_result": answer, "agent_trace": ["📊 Analytics Agent completed"]}


SYNTH_SYSTEM = """You are a helpful customer support AI assistant. Synthesise the available context
into a single clear and actionable response. Start with a direct answer, integrate all context naturally,
highlight urgent matters, and keep a professional but friendly tone."""


def synthesize_node(state: dict) -> dict:
    llm   = config.get_llm(temperature=0.0)
    parts = []
    if state.get("sql_result"):
        parts.append(f"Customer/Ticket Data:\n{state['sql_result']}")
    if state.get("rag_result"):
        parts.append(f"Policy Information:\n{state['rag_result']}")
    if state.get("analytics_result"):
        parts.append(f"Analytics:\n{state['analytics_result']}")

    if not parts:
        messages = [SystemMessage(content=SYNTH_SYSTEM), *state.get("messages", []), HumanMessage(content=state["query"])]
    else:
        combined = "\n\n".join(parts)
        prompt   = f"User question: {state['query']}\n\nAvailable context:\n{combined}\n\nPlease write a complete, helpful answer."
        messages = [SystemMessage(content=SYNTH_SYSTEM), HumanMessage(content=prompt)]

    response = llm.invoke(messages)
    final    = response.content
    return {
        "final_response": final,
        "messages":       [AIMessage(content=final)],
        "agent_trace":    ["✅ Synthesizer done"],
    }
