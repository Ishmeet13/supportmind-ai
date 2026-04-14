import json
from langchain_core.tools import tool
from vectorstore import manager as vs


@tool
def search_policy_documents(query: str, top_k: int = 5) -> str:
    """Search company policy documents for answers about refund policies, return procedures,
    warranty terms, shipping, SLA, privacy policy, or any other policy content.
    Always cite the source document and page number in your response.

    Args:
        query: The policy question or search phrase.
        top_k: Number of results to return (default 5).
    """
    results = vs.search_documents(query, k=top_k)
    if not results:
        return "No relevant policy documents found. Make sure PDFs have been uploaded to the knowledge base."
    chunks = []
    for i, r in enumerate(results, 1):
        chunks.append(f"[Result {i}] Source: {r['source']} | Page: {r['page']}\n{r['content']}")
    return "\n\n---\n\n".join(chunks)


@tool
def list_knowledge_base_documents() -> str:
    """List all policy documents currently in the knowledge base with their chunk counts.
    Use this to check what documents are available before searching.
    """
    docs = vs.list_documents()
    if not docs:
        return "The knowledge base is empty. Upload PDF or TXT policy documents to get started."
    lines = [f"- {d['source']} ({d['chunks']} chunks)" for d in docs]
    return f"Knowledge base has {len(docs)} document(s):\n" + "\n".join(lines)


@tool
def get_knowledge_base_stats() -> str:
    """Return stats about the knowledge base: total documents, total chunks, and a per-document breakdown."""
    return json.dumps(vs.collection_stats(), indent=2)


RAG_TOOLS = [
    search_policy_documents,
    list_knowledge_base_documents,
    get_knowledge_base_stats,
]
