import sqlite3
from contextlib import contextmanager
from config import DB_PATH, DATA_DIR, START_URLS

@contextmanager
def get_connection():
    """Abre la base, confirma los cambios al salir y SIEMPRE cierra la conexión."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db():
    with get_connection() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT NOT NULL UNIQUE,
            added_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_url TEXT NOT NULL,
            pdf_url TEXT NOT NULL UNIQUE,
            link_text TEXT NOT NULL,
            filename TEXT NOT NULL,
            local_path TEXT NOT NULL,
            sha256 TEXT,
            downloaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
            indexed INTEGER NOT NULL DEFAULT 0,
            extraction_error TEXT
        );

        CREATE TABLE IF NOT EXISTS chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER NOT NULL,
            page_number INTEGER,
            chunk_number INTEGER,
            original_text TEXT NOT NULL,
            normalized_text TEXT NOT NULL,
            FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE,
            UNIQUE(document_id, page_number, chunk_number)
        );
        """)
        for url in START_URLS:  # las URLs iniciales viven solo en config.py
            conn.execute("INSERT OR IGNORE INTO sources(url) VALUES (?)", (url,))

def add_source(url):
    with get_connection() as conn:
        cur = conn.execute("INSERT OR IGNORE INTO sources(url) VALUES (?)", (url,))
        return cur.rowcount > 0

def get_sources():
    with get_connection() as conn:
        return conn.execute("SELECT * FROM sources ORDER BY added_at DESC").fetchall()

def get_documents():
    with get_connection() as conn:
        return conn.execute("SELECT * FROM documents ORDER BY downloaded_at DESC").fetchall()

def get_document_by_url(pdf_url):
    with get_connection() as conn:
        return conn.execute("SELECT * FROM documents WHERE pdf_url=?", (pdf_url,)).fetchone()

def save_document(source_url, pdf_url, link_text, filename, local_path, sha256):
    with get_connection() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO documents
            (source_url, pdf_url, link_text, filename, local_path, sha256)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (source_url, pdf_url, link_text, filename, local_path, sha256))

def update_document_file(document_id, filename, local_path, sha256):
    """Se usa cuando el PDF estaba registrado pero su archivo ya no existía y se volvió a descargar."""
    with get_connection() as conn:
        conn.execute("""
            UPDATE documents
            SET filename=?, local_path=?, sha256=?, downloaded_at=CURRENT_TIMESTAMP,
                indexed=0, extraction_error=NULL
            WHERE id=?
        """, (filename, local_path, sha256, document_id))

def get_pending_documents():
    with get_connection() as conn:
        return conn.execute("""
            SELECT * FROM documents
            WHERE indexed=0 AND extraction_error IS NULL
            ORDER BY id
        """).fetchall()

def save_chunks(document_id, chunks):
    with get_connection() as conn:
        conn.execute("DELETE FROM chunks WHERE document_id=?", (document_id,))
        conn.executemany("""
            INSERT INTO chunks(document_id, page_number, chunk_number, original_text, normalized_text)
            VALUES (?, ?, ?, ?, ?)
        """, [
            (document_id, page, number, original, normalized)
            for page, number, original, normalized in chunks
        ])
        conn.execute("UPDATE documents SET indexed=1, extraction_error=NULL WHERE id=?", (document_id,))

def mark_extraction_error(document_id, message):
    with get_connection() as conn:
        conn.execute(
            "UPDATE documents SET extraction_error=? WHERE id=?",
            (message[:1000], document_id)
        )

def get_stats():
    with get_connection() as conn:
        docs = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        indexed = conn.execute("SELECT COUNT(*) FROM documents WHERE indexed=1").fetchone()[0]
        errors = conn.execute("SELECT COUNT(*) FROM documents WHERE extraction_error IS NOT NULL").fetchone()[0]
        chunks = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        return {"documents": docs, "indexed": indexed, "errors": errors, "chunks": chunks}
