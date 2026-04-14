from langchain_core.messages import HumanMessage
from langgraph.graph import END, START, StateGraph

from agents.nodes import (
    analytics_agent_node,
    classify_query,
    rag_agent_node,
    sql_agent_node,
    synthesize_node,
)
from agents.state import AgentState


def _route_from_classifier(state: AgentState) -> str:
    qt = state.get("query_type", "general")
    if qt == "sql":       return "sql_agent"
    if qt == "rag":       return "rag_agent"
    if qt == "hybrid":    return "sql_agent"
    if qt == "analytics": return "analytics_agent"
    return "synthesizer"


def _route_after_sql(state: AgentState) -> str:
    return "rag_agent" if state.get("query_type") == "hybrid" else "synthesizer"


def build_graph():
    g = StateGraph(AgentState)

    g.add_node("classifier",      classify_query)
    g.add_node("sql_agent",       sql_agent_node)
    g.add_node("rag_agent",       rag_agent_node)
    g.add_node("analytics_agent", analytics_agent_node)
    g.add_node("synthesizer",     synthesize_node)

    g.add_edge(START, "classifier")

    g.add_conditional_edges("classifier", _route_from_classifier, {
        "sql_agent":       "sql_agent",
        "rag_agent":       "rag_agent",
        "analytics_agent": "analytics_agent",
        "synthesizer":     "synthesizer",
    })

    g.add_conditional_edges("sql_agent", _route_after_sql, {
        "rag_agent":   "rag_agent",
        "synthesizer": "synthesizer",
    })

    g.add_edge("rag_agent",       "synthesizer")
    g.add_edge("analytics_agent", "synthesizer")
    g.add_edge("synthesizer",     END)

    return g


_graph = build_graph().compile()


def run_agent(query: str, history: list = None):
    state = {
        "messages":         [*(history or []), HumanMessage(content=query)],
        "query":            query,
        "query_type":       "",
        "sql_result":       None,
        "rag_result":       None,
        "analytics_result": None,
        "final_response":   "",
        "agent_trace":      [],
    }
    result = _graph.invoke(state)
    return {
        "final_response": result.get("final_response", ""),
        "query_type":     result.get("query_type", "general"),
        "agent_trace":    result.get("agent_trace", []),
        "messages":       result.get("messages", []),
    }


def get_graph():
    return _graph
