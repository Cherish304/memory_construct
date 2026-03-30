"""
memory_search - Semantic search over memory files
CLI entry point for memory search functionality
"""

import argparse
import json
import sys
import os
from pathlib import Path
from typing import Optional

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from storage import MemoryStorage
from retrieval import MemoryRetriever
from embed import get_provider
from config import load_config


def parse_args():
    parser = argparse.ArgumentParser(
        description="Search memory files using semantic + keyword hybrid search"
    )
    parser.add_argument(
        "query",
        help="Search query text"
    )
    parser.add_argument(
        "--memory-dir",
        help="Memory directory path"
    )
    parser.add_argument(
        "-l", "--limit",
        type=int,
        default=5,
        help="Maximum results (default: 5)"
    )
    parser.add_argument(
        "-c", "--config",
        help="Path to config file (default: ~/.claude/memory/config.yaml)"
    )
    parser.add_argument(
        "-j", "--json",
        action="store_true",
        help="Output as JSON"
    )
    parser.add_argument(
        "--no-vector",
        action="store_true",
        help="Disable vector search (BM25 only)"
    )
    parser.add_argument(
        "--provider",
        choices=["auto", "openai", "gemini", "ollama", "mock"],
        default="auto",
        help="Embedding provider"
    )
    return parser.parse_args()


def format_result(result, show_citation: bool = True) -> str:
    """Format a search result for display

    Args:
        result: SearchResult instance
        show_citation: Whether to include source citation

    Returns:
        Formatted string
    """
    output = result.text[:700]  # Limit snippet length
    if len(result.text) > 700:
        output += "..."

    if show_citation:
        output += f"\n\nSource: {result.path}:{result.start_line}-{result.end_line}"

    return output


def main():
    args = parse_args()

    # Load configuration
    config = load_config(args.config)

    # Override memory dir if specified
    if args.memory_dir:
        config["memoryDir"] = os.path.expanduser(args.memory_dir)

    # Initialize storage
    storage_path = config["storage"]["path"].replace("{memoryDir}", config["memoryDir"])
    storage = MemoryStorage(storage_path)

    # Initialize retriever
    search_config = config.get("search", {})
    retriever = MemoryRetriever(
        storage=storage,
        vector_weight=search_config.get("hybrid", {}).get("vectorWeight", 0.7),
        text_weight=search_config.get("hybrid", {}).get("textWeight", 0.3),
        mmr_enabled=search_config.get("mmr", {}).get("enabled", False),
        mmr_lambda=search_config.get("mmr", {}).get("lambda", 0.7),
        temporal_decay_enabled=search_config.get("temporalDecay", {}).get("enabled", False),
        half_life_days=search_config.get("temporalDecay", {}).get("halfLifeDays", 30)
    )

    # Generate query embedding
    query_embedding = None
    if not args.no_vector:
        provider = get_provider(
            provider=args.provider,
            fallback=config["embedding"].get("fallback", "mock")
        )
        result = provider.embed(args.query)
        query_embedding = result.embedding

    # Perform search
    results = retriever.search(
        query_embedding=query_embedding,
        query_text=args.query,
        limit=min(args.limit, config["search"].get("maxLimit", 20))
    )

    # Output results
    if args.json:
        output = {
            "query": args.query,
            "count": len(results),
            "results": [r.to_dict() for r in results]
        }
        print(json.dumps(output, indent=2))
    else:
        print(f"Found {len(results)} results for: {args.query}\n")
        for i, result in enumerate(results, 1):
            print(f"## Result {i} (score: {result.score:.3f})")
            print(format_result(result))
            print()

    storage.close()


if __name__ == "__main__":
    main()
