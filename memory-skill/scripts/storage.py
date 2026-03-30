"""
Storage layer for memory system
Handles SQLite database operations for files, chunks, and embeddings
"""

import os
import sqlite3
import hashlib
import json
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime


class MemoryStorage:
    """SQLite-based storage for memory chunks and embeddings"""

    def __init__(self, db_path: str):
        """Initialize storage with database path

        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = db_path
        self._conn: Optional[sqlite3.Connection] = None
        self._init_db()

    @property
    def conn(self) -> sqlite3.Connection:
        """Get or create database connection"""
        if self._conn is None:
            self._conn = sqlite3.connect(self.db_path)
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def _init_db(self):
        """Initialize database schema"""
        # Ensure parent directory exists
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        with self.conn as conn:
            # Files table - track indexed files
            conn.execute("""
                CREATE TABLE IF NOT EXISTS files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT UNIQUE NOT NULL,
                    mtime INTEGER NOT NULL,
                    size INTEGER NOT NULL,
                    hash TEXT NOT NULL,
                    indexed_at INTEGER DEFAULT (strftime('%s', 'now')),
                    CONSTRAINT unique_path UNIQUE (path)
                )
            """)

            # Chunks table - store text chunks with embeddings
            conn.execute("""
                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_id INTEGER NOT NULL,
                    start_line INTEGER NOT NULL,
                    end_line INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    hash TEXT UNIQUE NOT NULL,
                    embedding TEXT,
                    created_at INTEGER DEFAULT (strftime('%s', 'now')),
                    FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE,
                    CONSTRAINT unique_chunk UNIQUE (hash)
                )
            """)

            # FTS5 virtual table for BM25 full-text search
            conn.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    text,
                    content=chunks,
                    content_rowid=id
                )
            """)

            # Metadata table for index state
            conn.execute("""
                CREATE TABLE IF NOT EXISTS metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)

            # Create indexes
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_chunks_file_id
                ON chunks(file_id)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_chunks_hash
                ON chunks(hash)
            """)

            conn.commit()

    def get_file_id(self, path: str) -> Optional[int]:
        """Get file ID by path"""
        row = self.conn.execute(
            "SELECT id FROM files WHERE path = ?",
            (path,)
        ).fetchone()
        return row[0] if row else None

    def register_file(self, path: str, mtime: int, size: int, file_hash: str) -> int:
        """Register or update a file in the index

        Args:
            path: File path
            mtime: File modification time
            size: File size in bytes
            file_hash: SHA256 hash of file contents

        Returns:
            File ID
        """
        cursor = self.conn.execute("""
            INSERT OR REPLACE INTO files (path, mtime, size, hash)
            VALUES (?, ?, ?, ?)
        """, (path, mtime, size, file_hash))
        self.conn.commit()
        return cursor.lastrowid

    def add_chunk(self, file_id: int, start_line: int, end_line: int,
                  text: str, chunk_hash: str, embedding: Optional[List[float]] = None) -> int:
        """Add a text chunk with optional embedding

        Args:
            file_id: Parent file ID
            start_line: Starting line number
            end_line: Ending line number
            text: Chunk text content
            chunk_hash: SHA256 hash of chunk content
            embedding: Vector embedding (optional)

        Returns:
            Chunk ID
        """
        embedding_json = json.dumps(embedding) if embedding else None

        cursor = self.conn.execute("""
            INSERT OR REPLACE INTO chunks (file_id, start_line, end_line, text, hash, embedding)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (file_id, start_line, end_line, text, chunk_hash, embedding_json))
        self.conn.commit()

        # Also insert into FTS5
        chunk_id = cursor.lastrowid
        self.conn.execute("""
            INSERT INTO chunks_fts(rowid, text)
            VALUES (?, ?)
        """, (chunk_id, text))
        self.conn.commit()

        return chunk_id

    def get_chunk(self, chunk_id: int) -> Optional[Dict[str, Any]]:
        """Get chunk by ID"""
        row = self.conn.execute("""
            SELECT c.id, c.file_id, f.path, c.start_line, c.end_line,
                   c.text, c.embedding
            FROM chunks c
            JOIN files f ON c.file_id = f.id
            WHERE c.id = ?
        """, (chunk_id,)).fetchone()

        if not row:
            return None

        return {
            "id": row[0],
            "file_id": row[1],
            "path": row[2],
            "start_line": row[3],
            "end_line": row[4],
            "text": row[5],
            "embedding": json.loads(row[6]) if row[6] else None
        }

    def get_chunks_by_file(self, file_id: int) -> List[Dict[str, Any]]:
        """Get all chunks for a file"""
        rows = self.conn.execute("""
            SELECT id, start_line, end_line, text, embedding
            FROM chunks
            WHERE file_id = ?
            ORDER BY start_line
        """, (file_id,)).fetchall()

        return [
            {
                "id": row[0],
                "start_line": row[1],
                "end_line": row[2],
                "text": row[3],
                "embedding": json.loads(row[4]) if row[4] else None
            }
            for row in rows
        ]

    def bm25_search(self, query: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Search using BM25 full-text search

        Args:
            query: Search query
            limit: Maximum results to return

        Returns:
            List of {id, rank, text}
        """
        rows = self.conn.execute("""
            SELECT c.id, chunks_fts.rank, c.text, f.path, c.start_line, c.end_line
            FROM chunks_fts
            JOIN chunks c ON chunks_fts.rowid = c.id
            JOIN files f ON c.file_id = f.id
            WHERE chunks_fts MATCH ?
            ORDER BY chunks_fts.rank
            LIMIT ?
        """, (query, limit)).fetchall()

        return [
            {
                "id": row[0],
                "rank": row[1],
                "text": row[2],
                "path": row[3],
                "start_line": row[4],
                "end_line": row[5]
            }
            for row in rows
        ]

    def get_all_chunks_with_embeddings(self) -> List[Dict[str, Any]]:
        """Get all chunks that have embeddings for vector search"""
        rows = self.conn.execute("""
            SELECT c.id, c.text, c.embedding, f.path, c.start_line, c.end_line
            FROM chunks c
            JOIN files f ON c.file_id = f.id
            WHERE c.embedding IS NOT NULL
        """).fetchall()

        return [
            {
                "id": row[0],
                "text": row[1],
                "embedding": json.loads(row[2]),
                "path": row[3],
                "start_line": row[4],
                "end_line": row[5]
            }
            for row in rows
        ]

    def delete_file_chunks(self, file_id: int):
        """Delete all chunks for a file"""
        self.conn.execute("DELETE FROM chunks WHERE file_id = ?", (file_id,))
        self.conn.commit()

    def delete_file(self, file_id: int):
        """Delete a file and all its chunks"""
        self.delete_file_chunks(file_id)
        self.conn.execute("DELETE FROM files WHERE id = ?", (file_id,))
        self.conn.commit()

    def get_metadata(self, key: str, default: Any = None) -> Any:
        """Get metadata value"""
        row = self.conn.execute(
            "SELECT value FROM metadata WHERE key = ?",
            (key,)
        ).fetchone()
        if row:
            try:
                return json.loads(row[0])
            except:
                return row[0]
        return default

    def set_metadata(self, key: str, value: Any):
        """Set metadata value"""
        self.conn.execute("""
            INSERT OR REPLACE INTO metadata (key, value)
            VALUES (?, ?)
        """, (key, json.dumps(value) if not isinstance(value, str) else value))
        self.conn.commit()

    def close(self):
        """Close database connection"""
        if self._conn:
            self._conn.close()
            self._conn = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


def compute_hash(content: str) -> str:
    """Compute SHA256 hash of content"""
    return hashlib.sha256(content.encode('utf-8')).hexdigest()


def get_file_mtime(path: str) -> int:
    """Get file modification time as timestamp"""
    return int(os.path.getmtime(path))


def get_file_size(path: str) -> int:
    """Get file size in bytes"""
    return os.path.getsize(path)
