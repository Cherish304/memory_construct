# Memory Skill

为 Claude Code 等编程 Agent 设计的记忆系统。灵感来自 [OpenCLAW](https://github.com/nicobailon/OpenCLAW)，核心理念是 **"Markdown 即真相"** — 所有记忆都以纯文本 Markdown 文件存储，完全透明、可审计、可控制。

---

## 设计思路

编程 Agent（如 Claude Code）能力强大，但每次会话都从零开始，没有跨会话的记忆。Memory Skill 解决了这个问题，为 Agent 提供持久化、可搜索的记忆能力。

### 为什么选择 "Markdown 即真相"？

大多数 AI 记忆系统依赖黑盒向量数据库，用户无法查看 Agent 到底"记住"了什么。本系统采用不同思路：

- **透明可控** — 每条记忆都是 `~/.claude/memory/` 下的可读 Markdown 文件
- **零依赖核心** — 基于 Python 内置的 `sqlite3`，无需额外安装
- **优雅降级** — 没有 API Key 也能工作（自动回退到 mock 嵌入）
- **混合检索** — 结合语义向量搜索（70%）和 BM25 关键词匹配（30%）
- **时间感知** — 近期记忆自然排名更高，旧记忆逐渐衰减

### 三级记忆架构

| 层级         | 存储位置               | 用途                     | 加载行为            |
| ------------ | ---------------------- | ------------------------ | ------------------- |
| **短期记忆** | `memory/YYYY-MM-DD.md` | 每日追加日志             | 自动加载今天 + 昨天 |
| **长期记忆** | `MEMORY.md`            | 精选的持久知识           | 在相关会话中加载    |
| **归档文档** | `memory/*.md`          | 参考资料（偏好、决策等） | 按需通过搜索加载    |

---

## 项目结构

```
memory-skill/
├── SKILL.md              # 技能定义文件 — Claude Code 加载此文件作为 Agent 指令
├── config.yaml           # 默认配置（搜索权重、嵌入、时间衰减等）
├── workspace/            # 部署脚手架 — 模板文件，初始化时复制到 ~/.claude/memory/
│   ├── MEMORY.md         #   长期记忆模板
│   └── memory/
│       └── .gitkeep      #   每日日志目录占位
├── test_memory/          # 测试夹具 — 开发用的模拟记忆数据
│   ├── MEMORY.md         #   示例长期记忆
│   └── memory/
│       ├── 2026-03-19.md #   示例每日日志
│       ├── 2026-03-21.md #   示例每日日志
│       └── preferences.md#   示例偏好记录
└── scripts/              # 核心 Python 模块
    ├── __init__.py       #   包初始化
    ├── __main__.py       #   CLI 入口（路由到 search、get、write、remember、index）
    ├── config.py         #   配置加载器（YAML + 默认值合并）
    ├── storage.py        #   SQLite 存储层（分块、嵌入、FTS5）
    ├── embed.py          #   嵌入提供商抽象（OpenAI、Gemini、Ollama、本地、Mock）
    ├── index.py          #   索引构建器（Markdown 分块 + 生成嵌入）
    ├── retrieval.py      #   混合检索引擎（向量 + BM25 + MMR + 时间衰减）
    ├── search.py         #   搜索 CLI（语义 + 关键词，支持 JSON 输出）
    ├── get.py            #   记忆读取 CLI（支持行范围，缺失文件不报错）
    ├── write.py          #   记忆写入（每日日志、长期记忆、标签、时间戳）
    ├── remember.py       #   智能记忆工具（LLM 总结 + 自动分类）
    └── mem.py            #   简化版 Agent 封装（返回 JSON，便于程序调用）
```

### 核心文件说明

#### `SKILL.md`

核心技能定义文件。Claude Code 在触发技能时将其作为系统指令加载，定义了：

- 触发短语（如 "remember"、"note"、"save to memory"）
- 可用命令及用法
- 自动记忆处理的流程

#### `scripts/storage.py`

数据库层。管理 SQLite 数据库（`index.db`），提供：

- FTS5 全文搜索表，用于关键词匹配
- 向量存储（安装 `sqlite-vec` 后可用），用于语义搜索
- 文件分块和索引

#### `scripts/embed.py`

嵌入提供商抽象层，根据可用的 API Key 自动选择：

- **OpenAI**（`text-embedding-3-small`）
- **Gemini**（`gemini-embedding-001`）
- **Ollama**（`nomic-embed-text`，本地运行）
- **本地模型**（通过 `llama-cpp-python` 加载 GGUF 模型）
- **Mock**（无 API Key 时的兜底方案）

#### `scripts/retrieval.py`

混合检索引擎，融合向量和 BM25 两种分数：

```
score = 0.7 × vectorScore + 0.3 × (1 / (1 + bm25Rank))
```

可选的后处理机制：

- **MMR 多样性排序** — 避免返回大量相似重复的结果
- **时间衰减** — 提升近期记忆的排名（半衰期：30 天）

#### `scripts/remember.py`

智能记忆工具，利用 LLM 实现：

1. 将口语化的输入总结为结构化记忆
2. 自动检测类型（偏好 / 决策 / 经验 / 任务）
3. 自动生成标签
4. 写入对应的记忆文件

#### `scripts/mem.py`

`remember.py` 的轻量封装，专为 Agent 集成设计，返回结构化 JSON 便于程序调用。

---

## 快速开始

### 1. 安装依赖

```bash
# 核心功能 — 无需额外安装（使用 Python 内置模块）

# 可选：向量搜索加速
pip install sqlite-vec

# 可选：真实嵌入（任选其一）
pip install openai              # OpenAI
pip install google-generativeai # Gemini

# 可选：本地嵌入
pip install llama-cpp-python
```

### 2. 初始化

```bash
# 创建记忆目录
mkdir -p ~/.claude/memory/memory

# 复制长期记忆模板
cp memory-skill/workspace/MEMORY.md ~/.claude/memory/

# 构建索引（使用 mock 嵌入，无需 API Key）
python -m memory.scripts.index --memory-dir ~/.claude/memory
```

### 3. 写入记忆

```bash
# 写入今日日志
python -m memory.scripts.write "修复了认证 bug，是 token 过期导致的" --memory-dir ~/.claude/memory

# 写入长期记忆并指定分类
python -m memory.scripts.write "用户偏好 Vim 而非 Emacs" --long-term --category preferences --memory-dir ~/.claude/memory
```

### 4. 搜索记忆

```bash
python -m memory.scripts.search "认证问题" --memory-dir ~/.claude/memory
```

---

## 在 Claude Code 中使用

### 安装为技能

将 `memory-skill/` 文件夹复制到 Claude Code 的技能目录：

```bash
cp -r memory-skill/ ~/.claude/skills/memory-skill/
```

Claude Code 会自动加载 `SKILL.md` 作为指令。触发后，Agent 可以调用 `scripts/` 下的任意脚本。

### 触发短语

当你输入以下内容时，Agent 会自动调用记忆系统：

```
remember: I prefer dark mode
note: fixed the auth bug
save to memory: use TypeScript for frontend
keep in mind: always add module comments
```

### 处理流程

```
用户: "remember I use Python, please add module comments when writing code"
  |
  v
Agent 检测到触发短语
  |
  v
调用: python scripts/remember.py "remember I use Python..." --auto-detect
  |
  v
LLM 总结: 提取类型、标签、核心内容
  |
  v
自动分类: 写入 preferences.md / decisions.md / learnings.md
  |
  v
返回: {"status": "success", "type": "preference", "file": "memory/preferences.md"}
```

### 自动检索

在后续对话中，Agent 会在生成代码前自动搜索记忆：

```
用户: "帮我写一个 Python 模块"
  |
  v
Agent: python -m memory.scripts.search "python coding comments" --memory-dir ~/.claude/memory
  |
  v
检索到: 用户偏好模块级注释
  |
  v
生成: 符合用户风格的带注释 Python 代码
```

---

## CLI 命令

### search — 搜索记忆

混合语义 + 关键词搜索所有记忆文件。

```bash
python -m memory.scripts.search "authentication bug" --memory-dir ~/.claude/memory
python -m memory.scripts.search "project status" --limit 3 --memory-dir ~/.claude/memory
python -m memory.scripts.search "DB_PASSWORD" --no-vector --memory-dir ~/.claude/memory
python -m memory.scripts.search "decisions" --json --memory-dir ~/.claude/memory
```

### get — 读取记忆

读取指定记忆文件内容。

```bash
python -m memory.scripts.get memory/2026-03-19.md --memory-dir ~/.claude/memory
python -m memory.scripts.get memory/2026-03-19.md --start 1 --lines 10 --memory-dir ~/.claude/memory
```

### write — 写入记忆

灵活的记忆写入选项。

```bash
# 写入每日日志（默认）
python -m memory.scripts.write "实现了搜索功能" --memory-dir ~/.claude/memory

# 写入长期记忆并指定分类
python -m memory.scripts.write "用户偏好深色模式" --long-term --category preferences --memory-dir ~/.claude/memory

# 带标签写入
python -m memory.scripts.write "修复了 CORS 问题" --tags bugfix api --memory-dir ~/.claude/memory

# 写入指定文件
python -m memory.scripts.write "里程碑达成" --file memory/projects.md --memory-dir ~/.claude/memory
```

### remember — 智能记忆

LLM 自动总结并分类写入。

```bash
python -m memory.scripts.remember "I prefer Vim mode when coding" --auto-detect --memory-dir ~/.claude/memory

# 仅预览，不实际写入
python -m memory.scripts.remember "I chose GraphQL over REST" --dry-run --memory-dir ~/.claude/memory
```

### index — 索引管理

构建和管理搜索索引。

```bash
python -m memory.scripts.index --status --memory-dir ~/.claude/memory
python -m memory.scripts.index --rebuild --memory-dir ~/.claude/memory
python -m memory.scripts.index --provider openai --memory-dir ~/.claude/memory
```

---

## 配置

编辑 `~/.claude/memory/config.yaml`：

```yaml
# 嵌入提供商（auto / openai / gemini / ollama / local / mock）
embedding:
  provider: auto
  fallback: mock

# 搜索设置
search:
  hybrid:
    enabled: true
    vectorWeight: 0.7 # 语义搜索权重
    textWeight: 0.3 # 关键词搜索权重
  mmr:
    enabled: true # 多样性重排序
    lambda: 0.7 # 0=最大多样性, 1=最大相关性
  temporalDecay:
    enabled: true # 提升近期记忆
    halfLifeDays: 30 # 每 30 天分数减半
```

### API Key（可选）

使用真实向量嵌入需要配置 API Key：

```bash
export OPENAI_API_KEY="your-key-here"
# 然后重建索引
python -m memory.scripts.index --rebuild --provider openai --memory-dir ~/.claude/memory
```

---

## Python API

```python
from memory.scripts.storage import MemoryStorage
from memory.scripts.retrieval import MemoryRetriever
from memory.scripts.embed import get_provider

# 初始化
storage = MemoryStorage("~/.claude/memory/index.db")
retriever = MemoryRetriever(
    storage,
    vector_weight=0.7,
    text_weight=0.3,
    mmr_enabled=True,
    temporal_decay_enabled=True
)

# 获取嵌入提供商
provider = get_provider("openai")

# 搜索
query = "what was I working on yesterday"
embedding = provider.embed(query).embedding
results = retriever.search(embedding, query, limit=5)

for result in results:
    print(f"{result.path}:{result.start_line}-{result.end_line}")
    print(f"Score: {result.score:.3f}")
    print(f"{result.text[:200]}...")
```

---

## License

MIT
