"""
Memory wrapper script for easy Agent integration
简化的记忆包装脚本，方便 Agent 调用

Usage:
    python mem.py "记住：我使用python熟练一点"
    python mem.py "remember: I prefer Vim mode"
"""

import argparse
import sys
import os
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from remember import call_llm_for_summary, format_structured_memory, write_to_file, get_target_file


def main():
    parser = argparse.ArgumentParser(description="Memory wrapper - simple记忆接口")
    parser.add_argument("content", help="要记住的内容")
    parser.add_argument("--memory-dir", default="~/.claude/memory/", help="记忆目录")
    args = parser.parse_args()

    # 简化输出（供 Agent 解析）
    try:
        # 调用 LLM 总结
        summary = call_llm_for_summary(args.content, provider="auto")

        # 确定目标文件
        target_path = get_target_file(args.memory_dir, summary["type"])

        # 格式化并写入
        formatted = format_structured_memory(summary)
        write_to_file(target_path, formatted)

        # 返回 JSON 格式结果（便于 Agent 解析）
        result = {
            "status": "success",
            "type": summary["type"],
            "tags": summary.get("tags", []),
            "topic": summary["topic"],
            "file": target_path,
            "content": summary["content"]
        }
        print(result)

    except Exception as e:
        error_result = {
            "status": "error",
            "message": str(e)
        }
        print(error_result)


if __name__ == "__main__":
    main()
