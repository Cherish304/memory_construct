"""
memory write - Write memories to daily logs or long-term storage
CLI entry point for writing memories
"""

import argparse
import sys
import os
from pathlib import Path
from datetime import datetime
from typing import Optional, List


def parse_args():
    parser = argparse.ArgumentParser(
        description="Write memories to daily log or long-term storage"
    )
    parser.add_argument(
        "content",
        help="Memory content to write"
    )
    parser.add_argument(
        "-l", "--long-term",
        action="store_true",
        help="Write to long-term memory (MEMORY.md)"
    )
    parser.add_argument(
        "-c", "--category",
        choices=["preferences", "decisions", "learnings", "projects", "contacts"],
        help="Category for long-term memory (creates section in MEMORY.md or separate file)"
    )
    parser.add_argument(
        "-f", "--file",
        help="Specific file to write to (overrides defaults)"
    )
    parser.add_argument(
        "-t", "--tags",
        nargs="*",
        help="Tags to add (space-separated)"
    )
    parser.add_argument(
        "--no-timestamp",
        action="store_true",
        help="Don't add timestamp"
    )
    parser.add_argument(
        "-d", "--date",
        help="Date for daily log (YYYY-MM-DD format, default: today)"
    )
    parser.add_argument(
        "--memory-dir",
        default="~/.claude/memory/",
        help="Memory directory path"
    )
    return parser.parse_args()


def get_daily_log_path(memory_dir: str, date: Optional[str] = None) -> str:
    """Get path for daily log file

    Args:
        memory_dir: Base memory directory
        date: Date string (YYYY-MM-DD) or None for today

    Returns:
        Path to daily log file
    """
    if date is None:
        date = datetime.now().strftime("%Y-%m-%d")

    return os.path.join(memory_dir, "memory", f"{date}.md")


def get_long_term_path(memory_dir: str, category: Optional[str] = None) -> str:
    """Get path for long-term memory

    Args:
        memory_dir: Base memory directory
        category: Optional category for separate file

    Returns:
        Path to long-term memory file
    """
    if category:
        return os.path.join(memory_dir, "memory", f"{category}.md")
    return os.path.join(memory_dir, "MEMORY.md")


def format_content(content: str, tags: Optional[List[str]] = None,
                   add_timestamp: bool = True) -> str:
    """Format memory content with timestamp and tags

    Args:
        content: Raw content
        tags: Optional tags list
        add_timestamp: Whether to add timestamp

    Returns:
        Formatted content
    """
    lines = []

    # Add timestamp
    if add_timestamp:
        timestamp = datetime.now().strftime("%H:%M")
        lines.append(f"**[{timestamp}]**")

    # Add tags
    if tags:
        tag_str = " ".join(f"#{t}" for t in tags)
        lines.append(f"*{tag_str}*")

    # Add content
    lines.append(content)

    return " ".join(lines)


def find_section_in_file(content: str, section_name: str) -> tuple[int, int]:
    """Find a section in markdown content

    Args:
        content: File content
        section_name: Section name to find

    Returns:
        Tuple of (start_line, end_line) or (-1, -1) if not found
    """
    lines = content.split('\n')
    start_line = -1
    end_line = -1

    # Find section start
    for i, line in enumerate(lines):
        if line.strip().startswith(f"## {section_name}"):
            start_line = i
            break

    if start_line == -1:
        return -1, -1

    # Find next section or end of file
    for i in range(start_line + 1, len(lines)):
        if lines[i].strip().startswith("## "):
            end_line = i
            break
    else:
        end_line = len(lines)

    return start_line, end_line


def write_to_file(path: str, content: str, category: Optional[str] = None):
    """Write content to file, creating it if needed

    Args:
        path: File path
        content: Content to write
        category: Optional category for sectioned writing
    """
    # Ensure parent directory exists
    Path(path).parent.mkdir(parents=True, exist_ok=True)

    # Check if file exists
    if os.path.exists(path) and category:
        # For category-based writing, find and update section
        with open(path, 'r', encoding='utf-8') as f:
            file_content = f.read()

        start, end = find_section_in_file(file_content, category.capitalize())
        lines = file_content.split('\n')

        if start != -1:
            # Section exists, append to it
            lines.insert(end, f"- {content}")
            new_content = '\n'.join(lines)
        else:
            # Section doesn't exist, create it
            new_content = file_content.rstrip() + f"\n\n## {category.capitalize()}\n- {content}\n"

        with open(path, 'w', encoding='utf-8') as f:
            f.write(new_content)
    else:
        # Simple append
        with open(path, 'a', encoding='utf-8') as f:
            # Add newline if file is not empty
            if os.path.getsize(path) > 0:
                f.write('\n')
            f.write(content)


def main():
    args = parse_args()

    # Expand memory directory
    memory_dir = os.path.expanduser(args.memory_dir)

    # Determine target file
    if args.file:
        target_path = os.path.expanduser(args.file)
    elif args.long_term:
        target_path = get_long_term_path(memory_dir, args.category)
    else:
        target_path = get_daily_log_path(memory_dir, args.date)

    # Format content
    add_timestamp = not args.no_timestamp
    formatted = format_content(args.content, args.tags, add_timestamp)

    # Write to file
    write_to_file(target_path, formatted, args.category)

    print(f"Written to: {target_path}")


if __name__ == "__main__":
    main()
