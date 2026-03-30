"""
智能记忆写入工具
使用 LLM 将口语化输入总结为结构化记忆
"""

import argparse
import json
import sys
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from write import write_to_file, get_long_term_path, get_daily_log_path, format_content
from config import load_config


# 总结提示模板
SUMMARY_PROMPT = """你是一个记忆整理助手。将用户的口语化输入总结为简洁、结构化的记忆。

分析以下输入，提取：
1. **类型** (type): preference(偏好) / decision(决策) / learning(经验) / task(任务) / other(其他)
2. **主题** (topic): 简短描述
3. **核心内容** (content): 去除冗余，保留关键信息的简洁描述
4. **标签** (tags): 3-5个相关标签

用户输入:
"{user_input}"

请以JSON格式回复（不要使用markdown代码块）:
{{"type": "...", "topic": "...", "content": "...", "tags": ["...", "..."]}}
"""


def parse_args():
    parser = argparse.ArgumentParser(
        description="智能记忆写入 - 使用 LLM 总结后写入"
    )
    parser.add_argument(
        "input",
        help="要记住的内容（口语化输入）"
    )
    parser.add_argument(
        "--memory-dir",
        default="~/.claude/memory/",
        help="记忆目录路径"
    )
    parser.add_argument(
        "--auto-detect",
        action="store_true",
        help="自动检测类型并写入对应文件"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只显示总结结果，不实际写入"
    )
    return parser.parse_args()


def call_llm_for_summary(user_input: str, provider: str = "auto") -> dict:
    """调用 LLM 进行总结

    Args:
        user_input: 用户输入
        provider: 模型提供商

    Returns:
        结构化的总结结果
    """
    # 尝试使用可用的 LLM
    try:
        # 优先使用 OpenAI
        if provider == "auto" or provider == "openai":
            try:
                import openai
                client = openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
                response = client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[
                        {"role": "system", "content": "你是一个记忆整理助手，擅长提取和总结信息。回复必须是纯JSON格式，不要使用markdown代码块。"},
                        {"role": "user", "content": SUMMARY_PROMPT.replace("{user_input}", user_input)}
                    ],
                    temperature=0.3
                )
                result = response.choices[0].message.content.strip()
                # 移除可能的 markdown 代码块
                if result.startswith("```"):
                    result = result.split("```")[1]
                    if result.startswith("json"):
                        result = result[4:]
                return json.loads(result)
            except Exception as e:
                if provider == "openai":
                    raise
                pass

        # 备用：使用 Gemini
        if provider == "auto" or provider == "gemini":
            try:
                import google.generativeai as genai
                genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
                model = genai.GenerativeModel('gemini-2.0-flash-exp')
                response = model.generate_content(
                    SUMMARY_PROMPT.replace("{user_input}", user_input)
                )
                result = response.text.strip()
                if result.startswith("```"):
                    result = result.split("```")[1]
                    if result.startswith("json"):
                        result = result[4:]
                return json.loads(result)
            except Exception as e:
                if provider == "gemini":
                    raise
                pass

    except ImportError:
        pass

    # 如果没有可用的 LLM，使用简单的规则总结
    return simple_summarize(user_input)


def simple_summarize(user_input: str) -> dict:
    """简单的规则总结（无 LLM 时使用）"""
    input_lower = user_input.lower()

    # 检测类型
    if any(word in input_lower for word in ["偏好", "喜欢", "习惯", "prefer", "like"]):
        mem_type = "preference"
    elif any(word in input_lower for word in ["决定", "选择", "采用", "decide", "choice"]):
        mem_type = "decision"
    elif any(word in input_lower for word in ["学会", "发现", "解决", "learn", "solve", "fix"]):
        mem_type = "learning"
    elif any(word in input_lower for word in ["任务", "要做", "todo", "task"]):
        mem_type = "task"
    else:
        mem_type = "other"

    # 简单提取标签
    tags = []
    if "python" in input_lower:
        tags.append("python")
    if "代码" in input_lower or "code" in input_lower:
        tags.append("coding")
    if "注释" in input_lower or "comment" in input_lower:
        tags.append("documentation")

    # 简化内容 - 移除口语化前缀（按长度降序，先匹配长的）
    content = user_input
    prefixes = [
        "帮我记住：",
        "帮我记住,",
        "帮我记住，",
        "帮我记住",
        "记住：",
        "记住,",
        "记住，",
        "记忆：",
        "记忆,",
        "记忆，",
        "笔记：",
        "笔记,",
        "笔记，",
        "note:",
        "note,",
        "remember:",
        "remember,",
        "记住",
        "记忆",
        "笔记",
        "note",
        "remember"
    ]
    for prefix in prefixes:
        if content.startswith(prefix):
            content = content[len(prefix):].strip()
            break

    # 清理开头的标点符号
    while content and content[0] in "，。,，！！?？：:":
        content = content[1:].strip()

    return {
        "type": mem_type,
        "topic": content[:30] + "..." if len(content) > 30 else content,
        "content": content,
        "tags": tags if tags else ["general"]
    }


def get_target_file(memory_dir: str, mem_type: str, category: str = None) -> str:
    """根据类型获取目标文件

    Args:
        memory_dir: 记忆目录
        mem_type: 记忆类型
        category: 指定分类

    Returns:
        目标文件路径
    """
    memory_dir = os.path.expanduser(memory_dir)

    type_to_file = {
        "preference": "memory/preferences.md",
        "decision": "memory/decisions.md",
        "learning": "memory/learnings.md",
        "task": None,  # 任务写入今日日志
        "project": "memory/projects.md",
        "contact": "memory/contacts.md"
    }

    if category:
        return os.path.join(memory_dir, "memory", f"{category}.md")

    file_path = type_to_file.get(mem_type)
    if file_path:
        return os.path.join(memory_dir, file_path)

    # 默认：每日日志
    return get_daily_log_path(memory_dir)


def format_structured_memory(summary: dict) -> str:
    """格式化结构化记忆为 Markdown

    Args:
        summary: 总结结果字典

    Returns:
        格式化的 Markdown 字符串
    """
    # 使用简单的类型标识符代替 emoji
    type_label = {
        "preference": "[PREF]",
        "decision": "[DECISION]",
        "learning": "[LEARNING]",
        "task": "[TASK]",
        "project": "[PROJECT]",
        "contact": "[CONTACT]",
        "other": "[NOTE]"
    }

    label = type_label.get(summary["type"], "[NOTE]")
    tags_str = " ".join(f"#{t}" for t in summary.get("tags", []))

    # 简洁格式：标签 + 类型 + 内容
    parts = []
    if tags_str:
        parts.append(f"*{tags_str}*")
    parts.append(f"{label} {summary['content']}")

    return " ".join(parts)


def main():
    args = parse_args()

    print(f"[INFO] Input: {args.input}")
    print("[INFO] Summarizing...")

    # 调用 LLM 总结
    summary = call_llm_for_summary(args.input, provider="auto")

    print(f"[OK] Summary complete:")
    print(f"   Type: {summary['type']}")
    print(f"   Topic: {summary['topic']}")
    print(f"   Tags: {', '.join(summary.get('tags', []))}")
    print(f"   Content: {summary['content'][:50]}...")

    if args.dry_run:
        print("\n[INFO] [Dry Run] Not writing to file")
        return

    # 确定目标文件
    if args.auto_detect:
        target_path = get_target_file(args.memory_dir, summary["type"])
        category = summary["type"] if summary["type"] in ["preference", "decision", "learning"] else None
    else:
        target_path = get_daily_log_path(args.memory_dir)
        category = None

    # 格式化并写入
    formatted = format_structured_memory(summary)

    try:
        write_to_file(
            target_path,
            formatted,
            category=category if args.auto_detect else None
        )
        print(f"\n[OK] Written to: {target_path}")
    except Exception as e:
        print(f"\n[ERROR] Write failed: {e}")


if __name__ == "__main__":
    main()
