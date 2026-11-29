"""Load the sample policy documents in docs/sample_policies/ into the knowledge base.

    python -m scripts.seed_policies

Idempotent: documents whose checksum already exists are skipped. Run `seed_dummy_users` first.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "sample_policies"


def main() -> None:
    from scripts._safety import refuse_remote_db

    refuse_remote_db("load sample policies")
    from app.database import SessionLocal
    from app.models.document import Document
    from app.models.user import User
    from app.services.rag_ingest import RAGIngestService

    db = SessionLocal()
    try:
        hr = db.query(User).filter(User.email == "hr1@mark.ai").first()
        service = RAGIngestService(db, user_id=hr.id if hr else None)
        files = sorted(p for p in SAMPLES.iterdir() if p.suffix.lower() in {".pdf", ".md", ".txt", ".docx"})
        for path in files:
            checksum = hashlib.sha256(path.read_bytes()).hexdigest()
            if db.query(Document).filter(Document.checksum_sha256 == checksum).first():
                print(f"skip   {path.name} (already loaded)")
                continue
            title = path.stem.replace("_", " ").strip().title()
            doc = service.process_document(str(path), title)
            print(f"loaded {path.name} -> {doc.title}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
