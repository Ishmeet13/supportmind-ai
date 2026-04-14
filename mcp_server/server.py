import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mcp.server.fastmcp import FastMCP

from database.models import Customer, SessionLocal, SupportTicket
from sqlalchemy import func
from vectorstore import manager as vs
from tools.sql_tools import (
    get_customer_overview, get_customer_tickets, get_ticket_details,
    list_open_tickets, search_customers, search_tickets_by_keyword,
)
from tools.rag_tools import search_policy_documents, list_knowledge_base_documents
from tools.analytics_tools import (
    get_support_analytics, get_recent_ticket_trends,
    get_agent_performance, identify_at_risk_customers,
)

mcp = FastMCP(
    name="SupportMind",
    instructions=(
        "You are connected to SupportMind — a customer support intelligence platform. "
        "Use the tools to query customer profiles, support tickets, policy documents, and analytics."
    ),
)


@mcp.tool()
def find_customer(query: str) -> str:
    """Search for customers by name or email (partial match supported)."""
    return search_customers.invoke({"query": query})


@mcp.tool()
def customer_overview(customer_identifier: str) -> str:
    """Get a full overview of a customer: profile, tickets, open issues, and satisfaction score.
    Pass the customer's name, email, or numeric ID."""
    return get_customer_overview.invoke({"customer_identifier": customer_identifier})


@mcp.tool()
def customer_tickets(customer_identifier: str) -> str:
    """Get all support tickets for a customer by name, email, or ID."""
    return get_customer_tickets.invoke({"customer_identifier": customer_identifier})


@mcp.tool()
def ticket_details(ticket_id: int) -> str:
    """Get full details and interaction history for a specific ticket ID."""
    return get_ticket_details.invoke({"ticket_id": ticket_id})


@mcp.tool()
def open_tickets(priority: str = "", category: str = "") -> str:
    """List all open/in-progress tickets with optional priority and category filters."""
    args = {"limit": 20}
    if priority:
        args["priority"] = priority
    if category:
        args["category"] = category
    return list_open_tickets.invoke(args)


@mcp.tool()
def search_tickets(keyword: str) -> str:
    """Search tickets by keyword in title or description."""
    return search_tickets_by_keyword.invoke({"keyword": keyword, "limit": 10})


@mcp.tool()
def search_policies(query: str, top_k: int = 5) -> str:
    """Search company policy documents for refund, return, warranty, SLA, or privacy info."""
    return search_policy_documents.invoke({"query": query, "top_k": top_k})


@mcp.tool()
def list_policies() -> str:
    """List all policy documents currently in the knowledge base."""
    return list_knowledge_base_documents.invoke({})


@mcp.tool()
def support_analytics() -> str:
    """Return a full analytics snapshot: ticket volumes, CSAT, resolution times, plan distribution."""
    return get_support_analytics.invoke({})


@mcp.tool()
def ticket_trends(days: int = 30) -> str:
    """Analyse ticket creation trends over the past N days."""
    return get_recent_ticket_trends.invoke({"days": days})


@mcp.tool()
def agent_performance() -> str:
    """Get per-agent metrics: tickets handled, CSAT, and resolution rate."""
    return get_agent_performance.invoke({})


@mcp.tool()
def at_risk_customers() -> str:
    """Identify customers at risk of churning based on open issues and low satisfaction."""
    return identify_at_risk_customers.invoke({})


@mcp.resource("supportmind://stats")
def database_stats() -> str:
    """Live stats about the SupportMind database and knowledge base."""
    db = SessionLocal()
    try:
        n_customers = db.query(Customer).count()
        n_tickets   = db.query(SupportTicket).count()
        open_count  = db.query(SupportTicket).filter(SupportTicket.status.in_(["open", "in_progress"])).count()
    finally:
        db.close()
    kb = vs.collection_stats()
    return json.dumps({
        "customers":     n_customers,
        "total_tickets": n_tickets,
        "open_tickets":  open_count,
        "kb_documents":  kb["total_documents"],
        "kb_chunks":     kb["total_chunks"],
    }, indent=2)


if __name__ == "__main__":
    mcp.run(transport="stdio")
