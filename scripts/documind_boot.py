"""Create the two already-defined tables if absent, then launch API."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.database.connection import Base, create_database_engine
from app.models.document import Document, DocumentChunk

if not os.getenv("DATABASE_URL"):
    raise SystemExit("DATABASE_URL is required")

engine = create_database_engine()
try:
    Base.metadata.create_all(engine)
finally:
    engine.dispose()

os.execvp(sys.executable, [sys.executable, "-m", "uvicorn", "app.main:app",
                          "--host", "0.0.0.0", "--port", "8002"])
