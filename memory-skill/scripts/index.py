"""
memory index - Build and maintain the memory index
CLI entry point for indexing operations
"""

import argparse
import sys
import os
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).parent))

from storage import MemoryStorage, compute_hash, get_file_mtime, get_file_size
from embed import get_provider
from config import load_config


def parse_args():
    parser = argparse.ArgumentParser(
        description="Build and maintain the memory index"
    )
    parser.add_argument(
        "-c", "--config",
        help="Path to config file"
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Rebuild entire index from scratch"
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Show index status"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check for stale files"
    )
    parser.add_argument(
        "--memory-dir",
        help="Memory directory path"
    )
    parser.add_argument(
        "--provider",
        choices=["auto", "openai", "gemini", "ollama", "mock"],
        default="auto",
        help="Embedding provider"
    )
    return parser.parse_args()


def get_markdown_files(memory_dir: str, config: dict) -> List[str]:
    """Get all markdown files to index

    Args:
        memory_dir: Memory directory path
        config: Configuration dictionary

    Returns:
        List of file paths
    """
    files = []
    memory_path = Path(memory_dir).expanduser()

    # Default files
    default_patterns = [
        "MEMORY.md",
        "memory/*.md",
        "memory/**/*.md"
    ]

    # Extra paths from config
    extra_paths = config.get("files", {}).get("extraPaths", [])
    for extra in extra_paths:
        if os.path.isabs(extra):
            default_patterns.append(extra)
        else:
            default_patterns.append(os.path.join(memory_dir, extra))

    # Collect files
    for pattern in default_patterns:
        pattern_path = os.path.expanduser(os.path.expandvars(pattern))
        for match in Path(memory_path).glob(pattern.replace(memory_dir + "/", "")):
            if match.is_file() and match.suffix == ".md":
                files.append(str(match))

    # Also check direct paths
    for long_term in config.get("files", {}).get("longTerm", []):
        full_path = os.path.join(memory_dir, long_term)
        if os.path.exists(full_path) and full_path not in files:
            files.append(full_path)

    return sorted(set(files))


def chunk_text(text: str, chunk_size: int = 400,
               chunk_overlap: int = 80) -> List[Tuple[str, int, int]]:
    """Split text into overlapping chunks

    Args:
        text: Input text
        chunk_size: Target chunk size (tokens, approximately chars/4)
        chunk_overlap: Overlap between chunks

    Returns:
        List of (chunk_text, start_line, end_line) tuples
    """
    lines = text.split('\n')
    chunks = []
    chunk_start_idx = 0

    # Approximate token count (chars / 4)
    def token_count(s: str) -> int:
        return len(s) // 4

    current_chunk_lines = []
    current_tokens = 0

    for i, line in enumerate(lines):
        line_tokens = token_count(line) + 1  # +1 for newline

        if current_tokens + line_tokens > chunk_size and current_chunk_lines:
            # Save current chunk
            chunk_content = '\n'.join(current_chunk_lines)
            chunks.append((chunk_content, chunk_start_idx + 1, i + 1))

            # Start new chunk with overlap
            overlap_lines = max(1, int(chunk_overlap / 4))  # Convert to lines
            chunk_start_idx = max(0, i - overlap_lines + 1)
            current_chunk_lines = lines[chunk_start_idx:i]
            current_tokens = sum(token_count(l) + 1 for l in current_chunk_lines)

        current_chunk_lines.append(line)
        current_tokens += line_tokens

    # Add final chunk
    if current_chunk_lines:
        chunk_content = '\n'.join(current_chunk_lines)
        chunks.append((chunk_content, chunk_start_idx + 1, len(lines)))

    return chunks


def index_file(storage: MemoryStorage, file_path: str,
               embed_provider, config: dict) -> dict:
    """Index a single file

    Args:
        storage: Storage instance
        file_path: Path to file
        embed_provider: Embedding provider
        config: Configuration

    Returns:
        Indexing statistics
    """
    stats = {
        "file": file_path,
        "chunks": 0,
        "embedded": 0,
        "skipped": 0,
        "error": None
    }

    try:
        # Read file
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        if not content.strip():
            stats["skipped"] = 1
            return stats

        # Check if file needs re-indexing
        mtime = get_file_mtime(file_path)
        size = get_file_size(file_path)
        content_hash = compute_hash(content)

        existing_file = storage.get_file_id(file_path)
        if existing_file:
            # Check if file changed (simplified check)
            # In production, would compare stored mtime/hash
            pass

        # Register file
        file_id = storage.register_file(file_path, mtime, size, content_hash)

        # Delete old chunks
        storage.delete_file_chunks(file_id)

        # Chunk text
        chunk_size = config.get("indexing", {}).get("chunkSize", 400)
        chunk_overlap = config.get("indexing", {}).get("chunkOverlap", 80)
        chunks = chunk_text(content, chunk_size, chunk_overlap)

        # Embed and store chunks
        for chunk_text_content, start_line, end_line in chunks:
            chunk_hash = compute_hash(chunk_text_content)

            # Generate embedding
            try:
                result = embed_provider.embed(chunk_text_content)
                embedding = result.embedding
                stats["embedded"] += 1
            except Exception as e:
                # Fall back to no embedding
                embedding = None

            storage.add_chunk(
                file_id=file_id,
                start_line=start_line,
                end_line=end_line,
                text=chunk_text_content,
                chunk_hash=chunk_hash,
                embedding=embedding
            )
            stats["chunks"] += 1

    except Exception as e:
        stats["error"] = str(e)

    return stats


def show_status(storage: MemoryStorage, config: dict):
    """Display index status

    Args:
        storage: Storage instance
        config: Configuration
    """
    print("Memory Index Status")
    print("=" * 40)

    # File count
    files = storage.conn.execute(
        "SELECT COUNT(*) FROM files"
    ).fetchone()[0]
    print(f"Indexed files: {files}")

    # Chunk count
    chunks = storage.conn.execute(
        "SELECT COUNT(*) FROM chunks"
    ).fetchone()[0]
    print(f"Total chunks: {chunks}")

    # Embedded chunks
    embedded = storage.conn.execute(
        "SELECT COUNT(*) FROM chunks WHERE embedding IS NOT NULL"
    ).fetchone()[0]
    print(f"Embedded chunks: {embedded}")

    # Index metadata
    index_version = storage.get_metadata("index_version", "unknown")
    last_update = storage.get_metadata("last_update", "never")
    provider = storage.get_metadata("embedding_provider", "unknown")

    print(f"\nIndex version: {index_version}")
    print(f"Last update: {last_update}")
    print(f"Embedding provider: {provider}")


def check_stale(storage: MemoryStorage, memory_dir: str, config: dict):
    """Check for files that need re-indexing

    Args:
        storage: Storage instance
        memory_dir: Memory directory
        config: Configuration
    """
    print("Checking for stale files...")

    files = get_markdown_files(memory_dir, config)
    indexed_paths = set(
        row[0] for row in storage.conn.execute(
            "SELECT path FROM files"
        ).fetchall()
    )

    # Find unindexed files
    unindexed = set(files) - indexed_paths
    if unindexed:
        print(f"\nUnindexed files ({len(unindexed)}):")
        for f in sorted(unindexed):
            print(f"  - {f}")

    # Find modified files
    modified = []
    for path in indexed_paths:
        if os.path.exists(path):
            stored_mtime = storage.conn.execute(
                "SELECT mtime FROM files WHERE path = ?",
                (path,)
            ).fetchone()
            if stored_mtime:
                current_mtime = get_file_mtime(path)
                if current_mtime > stored_mtime[0]:
                    modified.append(path)

    if modified:
        print(f"\nModified files ({len(modified)}):")
        for f in modified:
            print(f"  - {f}")

    if not unindexed and not modified:
        print("All files up to date.")


def main():
    args = parse_args()

    # Load config
    config = load_config(args.config)
    memory_dir = os.path.expanduser(args.memory_dir or config["memoryDir"])

    # Initialize storage
    storage_path = config["storage"]["path"].replace("{memoryDir}", memory_dir)
    storage = MemoryStorage(storage_path)

    try:
        if args.status:
            show_status(storage, config)
        elif args.check:
            check_stale(storage, memory_dir, config)
        else:
            # Index files
            if args.rebuild:
                print("Rebuilding index...")
                storage.conn.execute("DELETE FROM chunks")
                storage.conn.execute("DELETE FROM files")
                storage.conn.commit()

            # Get files to index
            files = get_markdown_files(memory_dir, config)
            print(f"Found {len(files)} files to index")

            # Initialize embedding provider
            embed_provider = get_provider(
                provider=args.provider,
                fallback=config["embedding"].get("fallback", "mock")
            )

            # Index each file
            total_chunks = 0
            total_embedded = 0
            errors = []

            for i, file_path in enumerate(files, 1):
                print(f"[{i}/{len(files)}] {file_path}...", end=" ")
                stats = index_file(storage, file_path, embed_provider, config)

                if stats["error"]:
                    print(f"ERROR: {stats['error']}")
                    errors.append((file_path, stats["error"]))
                else:
                    print(f"OK ({stats['chunks']} chunks, {stats['embedded']} embedded)")
                    total_chunks += stats["chunks"]
                    total_embedded += stats["embedded"]

            # Update metadata
            storage.set_metadata("last_update", datetime.now().isoformat())
            storage.set_metadata("embedding_provider", args.provider)
            storage.set_metadata("index_version", "1.0")

            print(f"\nIndexing complete!")
            print(f"Total chunks: {total_chunks}")
            print(f"Total embedded: {total_embedded}")

            if errors:
                print(f"\nErrors: {len(errors)}")
                for path, error in errors:
                    print(f"  {path}: {error}")

    finally:
        storage.close()


if __name__ == "__main__":
    main()
