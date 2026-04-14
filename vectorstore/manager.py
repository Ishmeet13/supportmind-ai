import hashlib
from pathlib import Path
import chromadb
from langchain_chroma import Chroma
from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
import config

_client = chromadb.PersistentClient(path=config.CHROMA_PERSIST_DIR)

_splitter = RecursiveCharacterTextSplitter(
    chunk_size=800,
    chunk_overlap=100,
    separators=["\n\n", "\n", ". ", " ", ""],
)


def _get_vs():
    return Chroma(
        client=_client,
        collection_name=config.COLLECTION_NAME,
        embedding_function=config.get_embeddings(),
    )


def ingest_pdf(file_path: str, source_name: str = None):
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    source    = source_name or path.name
    file_hash = hashlib.md5(path.read_bytes()).hexdigest()

    vs       = _get_vs()
    existing = vs._collection.get(where={"file_hash": file_hash})
    if existing["ids"]:
        return {"source": source, "status": "already_exists", "chunks": len(existing["ids"])}

    if path.suffix.lower() == ".pdf":
        pages  = PyPDFLoader(file_path).load()
        chunks = _splitter.split_documents(pages)
    else:
        content = path.read_text(errors="ignore")
        chunks  = _splitter.split_documents([
            Document(page_content=content, metadata={"source": source, "page": 0})
        ])

    for chunk in chunks:
        chunk.metadata["source"]    = source
        chunk.metadata["file_hash"] = file_hash

    if not chunks:
        return {"source": source, "status": "empty", "chunks": 0}

    vs.add_documents(chunks)
    return {"source": source, "status": "ingested", "chunks": len(chunks)}


def search_documents(query: str, k: int = 5):
    vs      = _get_vs()
    results = vs.similarity_search_with_score(query, k=k)
    return [
        {
            "content": doc.page_content,
            "source":  doc.metadata.get("source", "unknown"),
            "page":    doc.metadata.get("page", "?"),
            "score":   round(float(score), 4),
        }
        for doc, score in results
    ]


def list_documents():
    vs      = _get_vs()
    all_meta = vs._collection.get()["metadatas"]
    if not all_meta:
        return []
    seen = {}
    for m in all_meta:
        src = m.get("source", "unknown")
        fh  = m.get("file_hash", src)
        if fh not in seen:
            seen[fh] = {"source": src, "chunks": 0}
        seen[fh]["chunks"] += 1
    return list(seen.values())


def delete_document(source_name: str):
    vs       = _get_vs()
    existing = vs._collection.get(where={"source": source_name})
    ids      = existing["ids"]
    if ids:
        vs._collection.delete(ids=ids)
    return len(ids)


def collection_stats():
    vs   = _get_vs()
    docs = list_documents()
    return {
        "total_chunks":    vs._collection.count(),
        "total_documents": len(docs),
        "documents":       docs,
    }


def get_retriever(k=5):
    return _get_vs().as_retriever(search_type="similarity", search_kwargs={"k": k})
