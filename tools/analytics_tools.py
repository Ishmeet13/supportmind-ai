import json
from datetime import datetime, timedelta
from langchain_core.tools import tool
from sqlalchemy import func
from database.models import Customer, SessionLocal, SupportTicket


def _db():
    return SessionLocal()


def _json(obj):
    return json.dumps(obj, indent=2, default=str)


@tool
def get_support_analytics() -> str:
    """Return a full analytics snapshot: ticket volumes by status, priority, and category,
    average CSAT score, average resolution time, plan distribution, and top customers by ticket count.
    """
    db = _db()
    try:
        total_c = db.query(Customer).count()
        total_t = db.query(SupportTicket).count()

        by_status   = {r[0]: r[1] for r in db.query(SupportTicket.status,   func.count(SupportTicket.id)).group_by(SupportTicket.status).all()}
        by_priority = {r[0]: r[1] for r in db.query(SupportTicket.priority, func.count(SupportTicket.id)).group_by(SupportTicket.priority).all()}
        by_category = {r[0]: r[1] for r in db.query(SupportTicket.category, func.count(SupportTicket.id)).group_by(SupportTicket.category).all()}
        by_plan     = {r[0]: r[1] for r in db.query(Customer.plan,           func.count(Customer.id)).group_by(Customer.plan).all()}
        by_cstatus  = {r[0]: r[1] for r in db.query(Customer.status,         func.count(Customer.id)).group_by(Customer.status).all()}

        avg_csat = db.query(func.avg(SupportTicket.satisfaction_score)).scalar()

        resolved = db.query(SupportTicket).filter(SupportTicket.resolved_at.isnot(None)).all()
        times    = [(t.resolved_at - t.created_at).total_seconds() / 3600 for t in resolved if t.resolved_at and t.created_at]
        avg_res  = round(sum(times) / len(times), 1) if times else None

        top_customers = [
            {"name": r[0], "email": r[1], "ticket_count": r[2]}
            for r in db.query(Customer.name, Customer.email, func.count(SupportTicket.id).label("tc"))
            .join(SupportTicket, SupportTicket.customer_id == Customer.id)
            .group_by(Customer.id).order_by(func.count(SupportTicket.id).desc()).limit(5).all()
        ]

        return _json({
            "summary": {
                "total_customers": total_c, "total_tickets": total_t,
                "avg_csat": round(float(avg_csat), 2) if avg_csat else None,
                "avg_resolution_hours": avg_res,
            },
            "tickets_by_status":   by_status,
            "tickets_by_priority": by_priority,
            "tickets_by_category": by_category,
            "customer_plan_distribution":   by_plan,
            "customer_status_distribution": by_cstatus,
            "top_5_by_ticket_count":        top_customers,
        })
    finally:
        db.close()


@tool
def get_recent_ticket_trends(days: int = 30) -> str:
    """Analyse ticket creation trends over the past N days: daily volume, category mix, and sentiment breakdown.

    Args:
        days: Look-back window in days (default 30).
    """
    db = _db()
    try:
        cutoff  = datetime.utcnow() - timedelta(days=days)
        tickets = db.query(SupportTicket).filter(SupportTicket.created_at >= cutoff).all()
        if not tickets:
            return f"No tickets found in the past {days} days."

        daily    = {}
        cats     = {}
        sentiments = {}
        for t in tickets:
            day = t.created_at.strftime("%Y-%m-%d")
            daily[day]      = daily.get(day, 0) + 1
            cats[t.category] = cats.get(t.category, 0) + 1
            s = t.sentiment or "unknown"
            sentiments[s]   = sentiments.get(s, 0) + 1

        return _json({
            "period_days": days, "total_tickets": len(tickets),
            "daily_volume": dict(sorted(daily.items())),
            "by_category": cats, "sentiment_breakdown": sentiments,
        })
    finally:
        db.close()


@tool
def get_agent_performance() -> str:
    """Return per-agent performance metrics: tickets handled, resolution rate, average CSAT, and average resolution time."""
    db = _db()
    try:
        rows    = db.query(SupportTicket.agent_name, func.count(SupportTicket.id)).group_by(SupportTicket.agent_name).all()
        results = []
        for agent_name, total in rows:
            if not agent_name:
                continue
            resolved = db.query(SupportTicket).filter(
                SupportTicket.agent_name == agent_name,
                SupportTicket.status.in_(["resolved", "closed"])
            ).all()
            avg_csat = db.query(func.avg(SupportTicket.satisfaction_score)).filter(SupportTicket.agent_name == agent_name).scalar()
            times    = [(t.resolved_at - t.created_at).total_seconds() / 3600 for t in resolved if t.resolved_at and t.created_at]
            results.append({
                "agent":                agent_name,
                "tickets_handled":      total,
                "tickets_resolved":     len(resolved),
                "resolution_rate_pct":  round(len(resolved) / total * 100, 1) if total else 0,
                "avg_csat":             round(float(avg_csat), 2) if avg_csat else None,
                "avg_resolution_hours": round(sum(times) / len(times), 1) if times else None,
            })
        results.sort(key=lambda x: x["tickets_handled"], reverse=True)
        return _json(results)
    finally:
        db.close()


@tool
def identify_at_risk_customers() -> str:
    """Identify customers at risk of churning based on open high-priority tickets,
    low satisfaction scores, or inactive/suspended account status.
    Returns a prioritised list with specific risk signals per customer.
    """
    db = _db()
    try:
        at_risk = []
        for c in db.query(Customer).all():
            signals = []
            open_high = db.query(SupportTicket).filter(
                SupportTicket.customer_id == c.id,
                SupportTicket.status.in_(["open", "in_progress"]),
                SupportTicket.priority.in_(["high", "critical"])
            ).count()
            if open_high >= 2:
                signals.append(f"{open_high} open high/critical tickets")
            if c.satisfaction_avg and c.satisfaction_avg < 2.5:
                signals.append(f"Low avg CSAT: {c.satisfaction_avg}")
            if c.status in ("inactive", "suspended"):
                signals.append(f"Account status: {c.status}")
            if signals:
                at_risk.append({
                    "customer_id":  c.id,
                    "name":         c.name,
                    "email":        c.email,
                    "plan":         c.plan,
                    "risk_signals": signals,
                    "risk_score":   len(signals),
                })
        at_risk.sort(key=lambda x: x["risk_score"], reverse=True)
        if not at_risk:
            return "No at-risk customers identified right now."
        return _json({"total_at_risk": len(at_risk), "customers": at_risk})
    finally:
        db.close()


ANALYTICS_TOOLS = [
    get_support_analytics,
    get_recent_ticket_trends,
    get_agent_performance,
    identify_at_risk_customers,
]
