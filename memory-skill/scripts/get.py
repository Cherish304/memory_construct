"""
memory_get - Read specific memory file content
CLI entry point for memory retrieval
"""

import argparse
import json
import sys
import os
from pathlib import Path
from typing import Optional


def parse_args():
    parser = argparse.ArgumentParser(
        description="Read specific memory file content"
    )
    parser.add_argument(
        "path",
        help="Memory file path (e.g., memory/2026-03-19.md, MEMORY.md)"
    )
    parser.add_argument(
        "-s", "--start",
        type=int,
        default=1,
        help="Starting line number (default: 1)"
    )
    parser.add_argument(
        "-n", "--lines",
        type=int,
        help="Number of lines to read (default: all)"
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
        "--memory-dir",
        help="Memory directory path"
    )
    return parser.parse_args()


def resolve_path(path: str, memory_dir: str) -> str:
    """Resolve memory file path

    Args:
        path: Input path (relative or absolute)
        memory_dir: Base memory directory

    Returns:
        Resolved absolute path
    """
    path_obj = Path(path).expanduser()

    # If relative, resolve against memory dir
    if not path_obj.is_absolute():
        path_obj = Path(memory_dir) / path_obj

    return str(path_obj)


def read_file_lines(path: str, start_line: int = 1,
                    max_lines: Optional[int] = None) -> tuple[str, list[str]]:
    """Read lines from a file

    Args:
        path: File path
        start_line: Starting line number (1-indexed)
        max_lines: Maximum number of lines to read

    Returns:
        Tuple of (path, lines list)
    """
    try:
        with open(path, 'r', encoding='utf-8') as f:
            all_lines = f.readlines()

        # Adjust for 1-indexed start_line
        start_idx = max(0, start_line - 1)

        if max_lines is not None:
            end_idx = start_idx + max_lines
            lines = all_lines[start_idx:end_idx]
        else:
            lines = all_lines[start_idx:]

        return path, lines
    except FileNotFoundError:
        # Graceful degradation - return empty
        return path, []


def main():
    args = parse_args()

    # Get memory directory
    if args.memory_dir:
        memory_dir = os.path.expanduser(args.memory_dir)
    else:
        memory_dir = os.path.expanduser("~/.claude/memory/")

    # Resolve file path
    file_path = resolve_path(args.path, memory_dir)

    # Read file
    path, lines = read_file_lines(file_path, args.start, args.lines)

    # Output
    text = ''.join(lines)

    if args.json:
        output = {
            "path": args.path,
            "text": text
        }
        print(json.dumps(output, indent=2))
    else:
        print(text, end='')


if __name__ == "__main__":
    main()
