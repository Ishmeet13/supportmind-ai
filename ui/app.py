import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pandas as pd
import plotly.express as px
import streamlit as st
from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy import func

import config
from agents.graph import run_agent
from database.models import Customer, SessionLocal, SupportTicket
from vectorstore import manager as vs

st.set_page_config(
    page_title="SupportMind AI",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
[data-testid="stAppViewContainer"] { background: #0f1117; }
[data-testid="stSidebar"] { background: #1a1d27; border-right: 1px solid #2d3145; }
[data-testid="metric-container"] {
    background: #1e2130; border: 1px solid #2d3145;
    border-radius: 12px; padding: 12px 16px;
}
.user-bubble {
    background: linear-gradient(135deg, #3b5bdb, #5c7cfa);
    color: #fff; border-radius: 18px 18px 4px 18px;
    padding: 12px 16px; margin: 8px 0 8px 20%;
    line-height: 1.55; font-size: 0.95rem;
}
.ai-bubble {
    background: #1e2130; color: #e2e8f0;
    border: 1px solid #2d3145; border-radius: 18px 18px 18px 4px;
    padding: 14px 18px; margin: 8px 20% 8px 0;
    line-height: 1.65; font-size: 0.95rem;
}
.agent-badge {
    display: inline-block; background: #2d3145; color: #94a3b8;
    border-radius: 6px; padding: 2px 8px; font-size: 0.72rem;
    margin-bottom: 6px; font-family: monospace;
}
.section-label {
    color: #94a3b8; font-size: 0.7rem; font-weight: 700;
    text-transform: uppercase; letter-spacing: 0.1em; margin: 16px 0 6px;
}
</style>
""", unsafe_allow_html=True)

# session state
if "messages"    not in st.session_state: st.session_state.messages    = []
if "lc_history"  not in st.session_state: st.session_state.lc_history  = []
if "active_tab"  not in st.session_state: st.session_state.active_tab  = "Chat"


def get_db():
    return SessionLocal()


def ingest_file(uploaded_file):
    save_path = Path(config.UPLOAD_DIR) / uploaded_file.name
    save_path.write_bytes(uploaded_file.read())
    return vs.ingest_pdf(str(save_path), source_name=uploaded_file.name)


@st.cache_data(ttl=60)
def db_stats():
    db = get_db()
    try:
        n_c  = db.query(Customer).count()
        n_t  = db.query(SupportTicket).count()
        n_o  = db.query(SupportTicket).filter(SupportTicket.status.in_(["open", "in_progress"])).count()
        csat = db.query(func.avg(SupportTicket.satisfaction_score)).scalar()
        return {"customers": n_c, "tickets": n_t, "open": n_o, "csat": round(float(csat), 2) if csat else 0.0}
    finally:
        db.close()


@st.cache_data(ttl=60)
def chart_data():
    db = get_db()
    try:
        cat  = db.query(SupportTicket.category, func.count(SupportTicket.id)).group_by(SupportTicket.category).all()
        sta  = db.query(SupportTicket.status,   func.count(SupportTicket.id)).group_by(SupportTicket.status).all()
        pri  = db.query(SupportTicket.priority, func.count(SupportTicket.id)).group_by(SupportTicket.priority).all()
        plan = db.query(Customer.plan,           func.count(Customer.id)).group_by(Customer.plan).all()
        sent = db.query(SupportTicket.sentiment, func.count(SupportTicket.id)).group_by(SupportTicket.sentiment).all()
        return {
            "by_category":  [{"category":  r[0], "count": r[1]} for r in cat  if r[0]],
            "by_status":    [{"status":    r[0], "count": r[1]} for r in sta  if r[0]],
            "by_priority":  [{"priority":  r[0], "count": r[1]} for r in pri  if r[0]],
            "by_plan":      [{"plan":      r[0], "count": r[1]} for r in plan if r[0]],
            "by_sentiment": [{"sentiment": r[0], "count": r[1]} for r in sent if r[0]],
        }
    finally:
        db.close()


# ── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 🤖 SupportMind AI")
    st.caption("Multi-Agent Customer Support Intelligence")
    st.divider()

    stats = db_stats()
    c1, c2 = st.columns(2)
    c1.metric("Customers",    stats["customers"])
    c2.metric("Open Tickets", stats["open"])
    c1.metric("All Tickets",  stats["tickets"])
    c2.metric("Avg CSAT",     f"{stats['csat']}/5")
    st.divider()

    st.markdown('<p class="section-label">Navigation</p>', unsafe_allow_html=True)
    for label in ["💬 Chat", "📊 Analytics", "📚 Knowledge Base", "⚙️ Settings"]:
        name = label.split(" ", 1)[1]
        if st.button(label, use_container_width=True, key=f"nav_{name}"):
            st.session_state.active_tab = name

    st.divider()

    st.markdown('<p class="section-label">Quick Upload</p>', unsafe_allow_html=True)
    quick_upload = st.file_uploader("PDF or TXT", type=["pdf", "txt"], label_visibility="collapsed")
    if quick_upload:
        with st.spinner(f"Ingesting {quick_upload.name}…"):
            result = ingest_file(quick_upload)
        if result["status"] == "ingested":
            st.success(f"✅ {result['chunks']} chunks added")
            st.cache_data.clear()
        elif result["status"] == "already_exists":
            st.info("ℹ️ Already in knowledge base")
        else:
            st.warning(f"⚠️ {result['status']}")

    kb_docs = vs.list_documents()
    if kb_docs:
        st.markdown('<p class="section-label">Knowledge Base</p>', unsafe_allow_html=True)
        for doc in kb_docs:
            ca, cb = st.columns([3, 1])
            ca.caption(f"📄 {doc['source']}")
            cb.caption(f"{doc['chunks']}c")

    st.divider()

    if st.button("🗑️ Clear Chat", use_container_width=True):
        st.session_state.messages   = []
        st.session_state.lc_history = []
        st.rerun()

    if st.session_state.messages:
        export = json.dumps(
            [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages],
            indent=2,
        )
        st.download_button(
            "⬇️ Export Chat", data=export,
            file_name=f"supportmind_{datetime.now():%Y%m%d_%H%M}.json",
            mime="application/json", use_container_width=True,
        )


# ── Main ─────────────────────────────────────────────────────────────────────
active = st.session_state.active_tab

BADGE = {
    "sql":       "🗃️ SQL Agent",
    "rag":       "📄 RAG Agent",
    "hybrid":    "🔀 SQL + RAG",
    "analytics": "📊 Analytics Agent",
    "general":   "💬 General",
}

# ──────────────────────────────────────────────────────────────────────────────
if active == "Chat":
    st.markdown("## 💬 Chat with SupportMind")
    st.caption("Ask about customers, tickets, policies, or analytics — anything support-related.")

    st.markdown('<p class="section-label">Try one of these</p>', unsafe_allow_html=True)
    suggestions = [
        "Give me an overview of customer Ema Thompson",
        "What is the refund policy for digital products?",
        "Show me all open high-priority tickets",
        "Which customers are at risk of churning?",
        "Ema has a billing dispute — what does the refund policy say and what are her open tickets?",
        "How are our support agents performing?",
        "What is our SLA for Premium customers?",
        "Show me support analytics",
    ]
    cols = st.columns(4)
    for i, s in enumerate(suggestions):
        if cols[i % 4].button(s, key=f"sug_{i}", use_container_width=True):
            st.session_state._pending = s

    st.divider()

    for msg in st.session_state.messages:
        if msg["role"] == "user":
            st.markdown(f'<div class="user-bubble">👤 {msg["content"]}</div>', unsafe_allow_html=True)
        else:
            badge = BADGE.get(msg.get("query_type", ""), "🤖 AI")
            st.markdown(
                f'<div class="ai-bubble"><span class="agent-badge">{badge}</span><br>{msg["content"]}</div>',
                unsafe_allow_html=True,
            )
            trace = msg.get("trace", [])
            if trace:
                with st.expander("🔍 Agent Trace", expanded=False):
                    for step in trace:
                        st.markdown(f"&nbsp;&nbsp;{step}")

    pending    = st.session_state.pop("_pending", None)
    user_input = st.chat_input("Ask about a customer, policy, or analytics…")
    query      = pending or user_input

    if query:
        st.session_state.messages.append({"role": "user", "content": query})

        with st.spinner("Thinking…"):
            t0     = time.time()
            result = run_agent(query, history=st.session_state.lc_history)
            elapsed = round(time.time() - t0, 1)

        st.session_state.lc_history.extend([HumanMessage(content=query), AIMessage(content=result["final_response"])])
        if len(st.session_state.lc_history) > 20:
            st.session_state.lc_history = st.session_state.lc_history[-20:]

        st.session_state.messages.append({
            "role":       "assistant",
            "content":    result["final_response"],
            "query_type": result["query_type"],
            "trace":      result["agent_trace"] + [f"⏱️ {elapsed}s"],
        })
        st.rerun()

# ──────────────────────────────────────────────────────────────────────────────
elif active == "Analytics":
    st.markdown("## 📊 Analytics Dashboard")
    st.caption("Live metrics from the customer support database.")

    data  = chart_data()
    stats = db_stats()

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Customers",      stats["customers"])
    k2.metric("Total Tickets",  stats["tickets"])
    k3.metric("Open Tickets",   stats["open"])
    k4.metric("Avg CSAT",       f"{stats['csat']} / 5 ⭐")
    st.divider()

    DARK = {"plot_bgcolor": "#1e2130", "paper_bgcolor": "#1e2130", "margin": {"t": 20}}

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("By Category")
        df = pd.DataFrame(data["by_category"])
        if not df.empty:
            fig = px.bar(df, x="category", y="count", color="category",
                         color_discrete_sequence=px.colors.qualitative.Pastel, template="plotly_dark")
            fig.update_layout(showlegend=False, **DARK)
            st.plotly_chart(fig, use_container_width=True)

    with col2:
        st.subheader("By Status")
        df = pd.DataFrame(data["by_status"])
        if not df.empty:
            cmap = {"open": "#ef4444", "in_progress": "#f59e0b", "resolved": "#22c55e", "closed": "#64748b"}
            fig  = px.pie(df, values="count", names="status", color="status",
                          color_discrete_map=cmap, template="plotly_dark", hole=0.4)
            fig.update_layout(**DARK)
            st.plotly_chart(fig, use_container_width=True)

    col3, col4 = st.columns(2)
    with col3:
        st.subheader("By Priority")
        df = pd.DataFrame(data["by_priority"])
        if not df.empty:
            order = ["critical", "high", "medium", "low"]
            df["priority"] = pd.Categorical(df["priority"], categories=order, ordered=True)
            df = df.sort_values("priority")
            cmap = {"critical": "#ef4444", "high": "#f97316", "medium": "#eab308", "low": "#22c55e"}
            fig  = px.bar(df, x="priority", y="count", color="priority",
                          color_discrete_map=cmap, template="plotly_dark")
            fig.update_layout(showlegend=False, **DARK)
            st.plotly_chart(fig, use_container_width=True)

    with col4:
        st.subheader("Plan Distribution")
        df = pd.DataFrame(data["by_plan"])
        if not df.empty:
            cmap = {"premium": "#a78bfa", "standard": "#38bdf8", "basic": "#94a3b8"}
            fig  = px.pie(df, values="count", names="plan", color="plan",
                          color_discrete_map=cmap, template="plotly_dark", hole=0.4)
            fig.update_layout(**DARK)
            st.plotly_chart(fig, use_container_width=True)

    col5, col6 = st.columns(2)
    with col5:
        st.subheader("Ticket Sentiment")
        df = pd.DataFrame(data["by_sentiment"])
        if not df.empty:
            cmap = {"positive": "#22c55e", "neutral": "#94a3b8", "negative": "#ef4444", "unknown": "#475569"}
            fig  = px.bar(df, x="sentiment", y="count", color="sentiment",
                          color_discrete_map=cmap, template="plotly_dark")
            fig.update_layout(showlegend=False, **DARK)
            st.plotly_chart(fig, use_container_width=True)

    with col6:
        st.subheader("Recent Customers")
        db = get_db()
        try:
            recent = db.query(Customer).order_by(Customer.joined_date.desc()).limit(8).all()
        finally:
            db.close()
        if recent:
            df = pd.DataFrame([{
                "Name":      c.name,
                "Plan":      c.plan.capitalize(),
                "Status":    c.status.capitalize(),
                "Purchases": f"${c.total_purchases:,.2f}",
                "CSAT":      f"{c.satisfaction_avg:.1f} ⭐" if c.satisfaction_avg else "N/A",
            } for c in recent])
            st.dataframe(df, use_container_width=True, hide_index=True)

# ──────────────────────────────────────────────────────────────────────────────
elif active == "Knowledge Base":
    st.markdown("## 📚 Knowledge Base")
    st.caption("Upload policy documents and manage what's in the ChromaDB vector store.")

    st.subheader("⬆️ Upload Documents")
    st.markdown("Supports **PDF** and **TXT**. Upload multiple files at once.")

    uploads = st.file_uploader(
        "Drop files here or click Browse",
        type=["pdf", "txt"], accept_multiple_files=True, key="kb_uploader",
    )
    if uploads:
        for f in uploads:
            with st.spinner(f"Ingesting {f.name}…"):
                result = ingest_file(f)
            if result["status"] == "ingested":
                st.success(f"✅ **{f.name}** — {result['chunks']} chunks added")
                st.cache_data.clear()
            elif result["status"] == "already_exists":
                st.info(f"ℹ️ **{f.name}** — already indexed ({result['chunks']} chunks)")
            else:
                st.warning(f"⚠️ **{f.name}** — {result['status']}")

    st.divider()

    kb   = vs.collection_stats()
    m1, m2 = st.columns(2)
    m1.metric("Documents", kb["total_documents"])
    m2.metric("Chunks",    kb["total_chunks"])
    st.divider()

    docs = kb["documents"]
    if not docs:
        st.info("📭 No documents yet. Upload a PDF or TXT above.")
    else:
        st.subheader(f"Indexed Documents ({len(docs)})")
        for doc in docs:
            ca, cb, cc = st.columns([4, 1, 1])
            ca.markdown(f"📄 **{doc['source']}**")
            cb.caption(f"{doc['chunks']} chunks")
            if cc.button("🗑️", key=f"del_{doc['source']}"):
                n = vs.delete_document(doc["source"])
                st.success(f"Removed {n} chunks for '{doc['source']}'")
                st.rerun()

    st.divider()

    st.subheader("🔍 Test Retrieval")
    st.caption("Check that your documents are being retrieved correctly before querying.")
    test_q = st.text_input("Search query:", placeholder="What is the refund policy for digital products?")
    if test_q:
        with st.spinner("Searching…"):
            results = vs.search_documents(test_q, k=3)
        if results:
            st.success(f"Found {len(results)} relevant chunks")
            for i, r in enumerate(results, 1):
                with st.expander(f"Result {i} — {r['source']} | Score: {r['score']:.4f}", expanded=i == 1):
                    st.text(r["content"])
        else:
            st.warning("No results. Make sure documents are uploaded first.")

# ──────────────────────────────────────────────────────────────────────────────
elif active == "Settings":
    st.markdown("## ⚙️ Settings")

    st.subheader("Current Configuration")
    for k, v in {
        "LLM Provider":    config.LLM_PROVIDER,
        "LLM Model":       config.LLM_MODEL,
        "Embedding Model": config.EMBEDDING_MODEL,
        "Database":        config.DATABASE_URL,
        "ChromaDB":        config.CHROMA_PERSIST_DIR,
        "Uploads":         config.UPLOAD_DIR,
    }.items():
        c1, c2 = st.columns([2, 3])
        c1.markdown(f"**{k}**")
        c2.code(str(v))

    st.divider()
    st.subheader("MCP Server — Claude Desktop Config")
    st.markdown("""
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
Run `which python` (with the conda env active) to get the exact Python path.
""")

    st.divider()
    st.subheader("Database")
    c1, c2 = st.columns(2)
    if c1.button("🔄 Re-seed Database", type="secondary"):
        with st.spinner("Seeding…"):
            from database.seed import seed_database
            seed_database(verbose=False)
            st.cache_data.clear()
        st.success("✅ Database re-seeded")
        st.rerun()
    if c2.button("🔄 Refresh Cache", type="secondary"):
        st.cache_data.clear()
        st.success("✅ Cache cleared")
        st.rerun()
