"""
One-time setup script.
Run: python setup.py

What it does:
  1. Creates SQLite tables
  2. Seeds synthetic customer and ticket data
  3. Generates sample policy PDFs
  4. Ingests those PDFs into ChromaDB
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))


def main():
    print("\n╔══════════════════════════════════════╗")
    print("║      SupportMind AI — Setup          ║")
    print("╚══════════════════════════════════════╝\n")

    print("  [1/4] Creating database tables…", end="", flush=True)
    from database.models import create_tables
    create_tables()
    print(" ✅")

    print("  [2/4] Seeding customer and ticket data…", end="", flush=True)
    from database.seed import seed_database
    seed_database(verbose=False)
    print(" ✅")

    print("  [3/4] Generating sample policy documents…", end="", flush=True)
    from generate_sample_pdfs import generate
    policy_files = generate()
    print(f" ✅ ({len(policy_files)} files)")

    print("  [4/4] Ingesting policy documents into ChromaDB…", flush=True)
    from vectorstore.manager import ingest_pdf
    ingested = 0
    for filepath in policy_files:
        try:
            result = ingest_pdf(filepath, source_name=Path(filepath).name)
            status = result["status"]
            chunks = result.get("chunks", 0)
            icon   = "✅" if status == "ingested" else "ℹ️"
            print(f"       {icon} {Path(filepath).name} — {status} ({chunks} chunks)")
            if status == "ingested":
                ingested += 1
        except Exception as e:
            print(f"       ⚠️  {Path(filepath).name} — {e}")

    print(f"\n  ✅  Setup complete! ({ingested} new documents ingested)\n")
    print("  To start the app:")
    print("    streamlit run ui/app.py\n")
    print("  To start the MCP server (separate terminal):")
    print("    python -m mcp_server.server\n")


if __name__ == "__main__":
    main()
