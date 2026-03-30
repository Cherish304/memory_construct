"""
Memory Skill - CLI entry point
Run with: python -m memory.scripts <command>
"""

import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))


def main():
    if len(sys.argv) < 2:
        print("Memory Skill - OpenCLAW-inspired memory system")
        print()
        print("Commands:")
        print("  search <query>    - Search memory files")
        print("  get <path>        - Read memory file content")
        print("  write <content>   - Write to memory")
        print("  remember <input>  - Smart memory with LLM summary")
        print("  index             - Build/maintain index")
        print()
        print("Examples:")
        print("  python -m memory.scripts search 'what did I work on'")
        print("  python -m memory.scripts get memory/2026-03-19.md")
        print("  python -m memory.scripts write 'Fixed the authentication bug'")
        print("  python -m memory.scripts.remember 'I prefer Vim mode'")
        print("  python -m memory.scripts index --status")
        sys.exit(1)

    command = sys.argv[1]

    if command == "search":
        from scripts import search
        # Remove 'search' from args
        sys.argv = [sys.argv[0]] + sys.argv[2:]
        search.main()
    elif command == "get":
        from scripts import get
        sys.argv = [sys.argv[0]] + sys.argv[2:]
        get.main()
    elif command == "write":
        from scripts import write
        sys.argv = [sys.argv[0]] + sys.argv[2:]
        write.main()
    elif command == "remember":
        from scripts import remember
        sys.argv = [sys.argv[0]] + sys.argv[2:]
        remember.main()
    elif command == "index":
        from scripts import index
        sys.argv = [sys.argv[0]] + sys.argv[2:]
        index.main()
    else:
        print(f"Unknown command: {command}")
        print("Available commands: search, get, write, remember, index")
        sys.exit(1)


if __name__ == "__main__":
    main()
