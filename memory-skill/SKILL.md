---
name: memory-skill
description: "OpenCLAW-style memory system with Markdown-as-Truth architecture. Use for: semantic search over memory files (memory_search), reading specific memory content (memory_get), writing memories to daily logs or long-term storage. Trigger whenever user mentions 'remember', 'recall', 'search memory', 'write to memory', or references MEMORY.md / memory/YYYY-MM-DD.md files. IMPORTANT: When user says 'remember' or 'note' with content, automatically call remember.py to summarize and structure the memory before writing."
license: MIT
---

# Memory Skill

OpenCLAW-inspired memory system using **Markdown as Truth** — memories are plain text files, fully transparent and controllable.

## Quick Reference

| Task               | Command/Function                                                                   |
| ------------------ | ---------------------------------------------------------------------------------- |
| **Smart Remember** | `python scripts/remember.py "content" --auto-detect --memory-dir ~/.claude/memory` |
| Search memories    | `python -m memory.scripts.search "query"`                                          |
| Read memory file   | `python -m memory.scripts.get memory/YYYY-MM-DD.md`                                |
| Write to daily log | `python -m memory.scripts.write "content"`                                         |
| Write to long-term | `python -m memory.scripts.write --long-term "content"`                             |
| Rebuild index      | `python -m memory.scripts.index --rebuild`                                         |

---

## Agent Integration

### Automatic Memory Trigger

When the user says any of the following, **automatically invoke** `remember.py`:

**Trigger phrases:**

- "remember: xxx"
- "remember, xxx"
- "note: xxx"
- "save to memory: xxx"
- "keep in mind: xxx"

### Processing Pipeline

```bash
# User input: "remember I use Python, please add module comments when writing code"
# Agent automatically executes:
python scripts/remember.py "remember I use Python, please add module comments when writing code" --auto-detect --memory-dir ~/.claude/memory
```

**Output:**

- LLM summarizes and extracts type (preference/decision/learning/other)
- Automatically adds tags (#python, #coding, #documentation)
- Removes conversational prefixes
- Auto-classifies and writes to the corresponding file (preferences.md / decisions.md / learnings.md / today's daily log)

### Memory Retrieval

In subsequent conversations, when memories need to be used:

```bash
# Automatically search for relevant memories
python -m memory.scripts.search "python code comments" --memory-dir ~/.claude/memory
```

Adjust code generation behavior based on search results.

---

## Architecture

```
~/.claude/memory/
├── MEMORY.md              # Long-term memory (curated)
├── memory/
│   ├── 2026-03-19.md      # Daily log (append-only)
│   └── 2026-03-18.md      # Yesterday
├── index.db               # SQLite index (FTS5 + vectors)
└── config.yaml            # Configuration
```

### Three-Tier Memory

| Tier           | File                   | Purpose                   | Load Timing                   |
| -------------- | ---------------------- | ------------------------- | ----------------------------- |
| **Short-term** | `memory/YYYY-MM-DD.md` | Daily append-only log     | Today + Yesterday auto-loaded |
| **Long-term**  | `MEMORY.md`            | Curated durable knowledge | Private chats only            |
| **Archive**    | `memory/*.md`          | Reference docs            | On-demand via `memory_get`    |

---

## Core Tools

### memory_search

Semantic + keyword hybrid search over all memory files.

```bash
python -m memory.scripts.search "what did I work on yesterday" --limit 5
```

**Returns:**

```json
[
  {
    "text": "Worked on PPTX skill implementation...",
    "path": "memory/2026-03-19.md",
    "lineRange": [12, 15],
    "score": 0.92
  }
]
```

**Features:**

- Vector similarity (semantic match)
- BM25 keyword matching (exact tokens like IDs, symbols)
- Weighted fusion: 70% vector + 30% BM25
- Optional MMR diversity ranking
- Optional temporal decay (recent memories boosted)

### memory_get

Read specific memory file content by path and line range.

```bash
python -m memory.scripts.get "memory/2026-03-19.md" --start 1 --lines 10
```

**Graceful degradation:** Returns empty text if file doesn't exist (no error).

---

## Writing Strategies

### When to Write

| Content Type       | Destination                            | Example                                  |
| ------------------ | -------------------------------------- | ---------------------------------------- |
| Stable preferences | `MEMORY.md` → `preferences.md` section | "I always use dark mode"                 |
| Decisions made     | `MEMORY.md` → `decisions.md` section   | "Chose SQLite over Postgres"             |
| Completed tasks    | `MEMORY.md` → `learnings.md` section   | "Solved: CORS issue was proxy config"    |
| Daily notes        | `memory/YYYY-MM-DD.md`                 | "Debugged auth flow, fixed token expiry" |
| Project status     | `memory/projects.md`                   | "Project X: phase 1 complete"            |

### Write API

```python
from memory.scripts.write import write_memory

# Write to daily log (default)
write_memory("Worked on memory skill implementation")

# Write to long-term with classification
write_memory("User prefers Vim over Emacs",
             category="preferences",
             long_term=True)

# Write with timestamp and tags
write_memory("Fixed bug in authentication flow",
             tags=["bugfix", "auth"],
             timestamp=True)
```

---

## Hybrid Retrieval

### Algorithm

```
1. Parallel retrieval:
   - Vector search (semantic similarity)
   - BM25 search (exact keyword matching)

2. Union candidates (NOT intersection)

3. Weighted fusion:
   score = 0.7 × vectorScore + 0.3 × (1 / (1 + bm25Rank))

4. Optional post-processing:
   - MMR diversity re-ranking
   - Temporal decay (recent memories boosted)
```

### Configuration

Edit `~/.claude/memory/config.yaml`:

```yaml
search:
  hybrid:
    enabled: true
    vectorWeight: 0.7
    textWeight: 0.3
    candidateMultiplier: 4

  mmr:
    enabled: true
    lambda: 0.7 # 0=max diversity, 1=max relevance

  temporalDecay:
    enabled: true
    halfLifeDays: 30 # Score halves every 30 days

storage:
  vector:
    enabled: true # Use sqlite-vec if available
    dimension: 1536
```

---

## Indexing

### Auto-Index

Memory files are automatically indexed when:

- Session starts
- File changes detected (debounced 1.5s)
- Before search (stale index check)

### Manual Rebuild

```bash
# Full rebuild
python -m memory.scripts.index --rebuild

# Check index status
python -m memory.scripts.index --status
```

### What Gets Indexed

- `MEMORY.md` (long-term)
- `memory/YYYY-MM-DD.md` (daily logs)
- `memory/*.md` (reference docs)
- Any `.md` file in configured `extraPaths`

---

## Embedding Providers

### Remote (Default)

Auto-selects based on available API keys:

| Provider | Key Required     | Model                    |
| -------- | ---------------- | ------------------------ |
| OpenAI   | `OPENAI_API_KEY` | `text-embedding-3-small` |
| Gemini   | `GEMINI_API_KEY` | `gemini-embedding-001`   |
| Voyage   | `VOYAGE_API_KEY` | `voyage-2`               |
| Ollama   | None             | `nomic-embed-text`       |

### Local

```yaml
# config.yaml
embedding:
  provider: local
  modelPath: "hf:ggml-org/embeddinggemma-300m-qat-q8_0-GGUF/..."
```

Requires: `pip install llama-cpp-python`

---

## Memory Sections

### MEMORY.md Template

```markdown
# Memory

## Preferences

<!-- Stable user preferences go here -->

## Decisions

<!-- Project decisions and rationale -->

## Learnings

<!-- Problems solved and solutions -->

## Projects

<!-- Project status and notes -->

## Contacts

<!-- People and roles -->
```

### Daily Log Template

```markdown
# 2026-03-19

## Morning

<!-- Tasks and notes -->

## Afternoon

<!-- Tasks and notes -->

## Evening

<!-- End-of-day summary -->
```

---

## Advanced Features

### MMR Diversity

Prevents redundant results when many similar notes exist.

Enable in `config.yaml`:

```yaml
search:
  mmr:
    enabled: true
    lambda: 0.7 # Balance relevance vs diversity
```

### Temporal Decay

Old memories automatically lose ranking weight.

- Today: 100%
- 7 days: ~84%
- 30 days: 50%
- 90 days: 12.5%

**Evergreen files exempt:** `MEMORY.md` and non-dated files in `memory/`

### Citations

Search results include source footers when enabled:

```yaml
citations: auto # auto | on | off
```

Result snippet format:

```
Worked on memory skill implementation

Source: memory/2026-03-19.md:12-15
```

---

## Dependencies

```bash
# Core
pip install sqlite3  # Built-in

# Vector search (optional, for acceleration)
pip install sqlite-vec

# Embeddings
pip install openai  # For OpenAI embeddings
# OR
pip install llama-cpp-python  # For local embeddings

# Full-text search
# SQLite FTS5 is built-in to Python's sqlite3
```

---

## Best Practices

### Writing Good Memories

1. **Be specific:** "Fixed CORS issue on API gateway" > "Fixed bug"
2. **Include context:** "Chose SQLite over Postgres because zero-ops needed"
3. **Use tags:** `#auth #bugfix #production`
4. **Date daily logs:** Always use `YYYY-MM-DD.md` format

### Searching Effectively

1. **Natural language for concepts:** "how did I solve the auth error"
2. **Exact tokens for specifics:** "a828e60 DB_PASSWORD"
3. **Use scope:** Limit search to specific files when needed

### Maintenance

```bash
# Monthly: review and prune MEMORY.md
# Weekly: check index size
# Daily: let the system auto-index
```

---

## Troubleshooting

### Search returns no results

```bash
# Check index status
python -m memory.scripts.index --status

# Rebuild if needed
python -m memory.scripts.index --rebuild
```

### Local embeddings fail

```bash
# Check model path
python -c "from memory.scripts.embed import check_model; check_model()"

# Fallback to remote
# Set in config.yaml: embedding.provider: openai
```

### File not found errors

`memory_get` gracefully returns empty text for missing files.
Check the file exists in `~/.claude/memory/`.
