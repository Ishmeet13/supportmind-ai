import json
from typing import Optional
from langchain_core.tools import tool
from sqlalchemy import func
from database.models import Customer, Interaction, SessionLocal, SupportTicket


def _db():
    return SessionLocal()


def _json(obj):
    return json.dumps(obj, indent=2, default=str)


@tool
def search_customers(query: str) -> str:
    """Search for customers by name or email using a partial case-insensitive match.
    Returns matching customer profiles with plan, status, purchases, and satisfaction score.

    Args:
        query: Partial or full customer name or email address.
    """
    db = _db()
    try:
        q    = f"%{query.lower()}%"
        rows = (
            db.query(Customer)
            .filter(func.lower(Customer.name).like(q) | func.lower(Customer.email).like(q))
            .limit(10).all()
        )
        if not rows:
            return f"No customers found matching '{query}'."
        return _json([c.to_dict() for c in rows])
    finally:
        db.close()


@tool
def get_customer_by_id(customer_id: int) -> str:
    """Retrieve a customer's full profile by their numeric ID.

    Args:
        customer_id: The customer's integer ID.
    """
    db = _db()
    try:
        c = db.query(Customer).filter(Customer.id == customer_id).first()
        return _json(c.to_dict()) if c else f"Customer with ID {customer_id} not found."
    finally:
        db.close()


@tool
def get_customer_tickets(customer_identifier: str) -> str:
    """Retrieve all support tickets for a customer by their name, email, or numeric ID.
    Returns ticket list with status, priority, category, and resolution details.

    Args:
        customer_identifier: Customer name, email address, or string ID like "42".
    """
    db = _db()
    try:
        customer = None
        if customer_identifier.isdigit():
            customer = db.query(Customer).filter(Customer.id == int(customer_identifier)).first()
        if not customer:
            q        = f"%{customer_identifier.lower()}%"
            customer = (
                db.query(Customer)
                .filter(func.lower(Customer.name).like(q) | func.lower(Customer.email).like(q))
                .first()
            )
        if not customer:
            return f"Could not find customer '{customer_identifier}'."
        tickets = (
            db.query(SupportTicket)
            .filter(SupportTicket.customer_id == customer.id)
            .order_by(SupportTicket.created_at.desc()).all()
        )
        return _json({"customer": customer.to_dict(), "total_tickets": len(tickets), "tickets": [t.to_dict() for t in tickets]})
    finally:
        db.close()


@tool
def get_ticket_details(ticket_id: int) -> str:
    """Get full details for a specific support ticket including all message interactions.

    Args:
        ticket_id: The ticket's integer ID.
    """
    db = _db()
    try:
        ticket = db.query(SupportTicket).filter(SupportTicket.id == ticket_id).first()
        if not ticket:
            return f"Ticket #{ticket_id} not found."
        interactions = (
            db.query(Interaction)
            .filter(Interaction.ticket_id == ticket_id)
            .order_by(Interaction.timestamp.asc()).all()
        )
        return _json({
            "ticket":       ticket.to_dict(),
            "customer":     ticket.customer.to_dict() if ticket.customer else None,
            "interactions": [i.to_dict() for i in interactions],
        })
    finally:
        db.close()


@tool
def get_customer_overview(customer_identifier: str) -> str:
    """Generate a full overview of a customer: profile, ticket summary, open issues,
    high-priority tickets, and recent interactions. Best tool for a quick pre-call brief.

    Args:
        customer_identifier: Customer name, email address, or string ID.
    """
    db = _db()
    try:
        customer = None
        if customer_identifier.isdigit():
            customer = db.query(Customer).filter(Customer.id == int(customer_identifier)).first()
        if not customer:
            q        = f"%{customer_identifier.lower()}%"
            customer = (
                db.query(Customer)
                .filter(func.lower(Customer.name).like(q) | func.lower(Customer.email).like(q))
                .first()
            )
        if not customer:
            return f"Customer '{customer_identifier}' not found."

        tickets      = db.query(SupportTicket).filter(SupportTicket.customer_id == customer.id).all()
        open_tickets = [t for t in tickets if t.status in ("open", "in_progress")]
        closed       = [t for t in tickets if t.status in ("resolved", "closed")]
        high_pri     = [t for t in open_tickets if t.priority in ("high", "critical")]
        recent       = (
            db.query(Interaction)
            .filter(Interaction.customer_id == customer.id)
            .order_by(Interaction.timestamp.desc()).limit(5).all()
        )
        by_category = {}
        for t in tickets:
            by_category[t.category] = by_category.get(t.category, 0) + 1

        return _json({
            "profile": customer.to_dict(),
            "ticket_summary": {
                "total": len(tickets), "open": len(open_tickets),
                "resolved_closed": len(closed), "high_or_critical": len(high_pri),
                "by_category": by_category,
            },
            "open_tickets":          [t.to_dict() for t in open_tickets],
            "high_priority_tickets": [t.to_dict() for t in high_pri],
            "recent_interactions":   [i.to_dict() for i in recent],
        })
    finally:
        db.close()


@tool
def list_open_tickets(priority: Optional[str] = None, category: Optional[str] = None, limit: int = 20) -> str:
    """List all open or in-progress tickets. Optionally filter by priority
    (low/medium/high/critical) and/or category (billing/technical/returns/account/general).

    Args:
        priority: Optional priority filter.
        category: Optional category filter.
        limit: Max tickets to return (default 20).
    """
    db = _db()
    try:
        q = db.query(SupportTicket).filter(SupportTicket.status.in_(["open", "in_progress"]))
        if priority:
            q = q.filter(func.lower(SupportTicket.priority) == priority.lower())
        if category:
            q = q.filter(func.lower(SupportTicket.category) == category.lower())
        tickets = q.order_by(SupportTicket.created_at.desc()).limit(limit).all()
        if not tickets:
            return "No open tickets match those filters."
        return _json({
            "count":   len(tickets),
            "tickets": [{**t.to_dict(), "customer_name": t.customer.name if t.customer else "Unknown"} for t in tickets],
        })
    finally:
        db.close()


@tool
def search_tickets_by_keyword(keyword: str, limit: int = 10) -> str:
    """Search support tickets by keyword across titles and descriptions.

    Args:
        keyword: Word or phrase to search for.
        limit: Max results (default 10).
    """
    db = _db()
    try:
        q       = f"%{keyword.lower()}%"
        tickets = (
            db.query(SupportTicket)
            .filter(func.lower(SupportTicket.title).like(q) | func.lower(SupportTicket.description).like(q))
            .limit(limit).all()
        )
        if not tickets:
            return f"No tickets found containing '{keyword}'."
        return _json({
            "count":   len(tickets),
            "tickets": [{**t.to_dict(), "customer_name": t.customer.name if t.customer else "Unknown"} for t in tickets],
        })
    finally:
        db.close()


SQL_TOOLS = [
    search_customers,
    get_customer_by_id,
    get_customer_tickets,
    get_ticket_details,
    get_customer_overview,
    list_open_tickets,
    search_tickets_by_keyword,
]
