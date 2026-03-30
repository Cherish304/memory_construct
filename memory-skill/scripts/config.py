"""
Configuration loader for memory skill
Loads and merges configuration from YAML files
"""

import os
import yaml
from pathlib import Path
from typing import Any, Dict


DEFAULT_CONFIG = {
    "memoryDir": "~/.claude/memory/",
    "storage": {
        "path": "{memoryDir}/index.db",
        "vector": {
            "enabled": True,
            "extensionPath": None,
            "dimension": 1536
        }
    },
    "embedding": {
        "provider": "auto",
        "fallback": "mock",
        "remote": {
            "baseUrl": None,
            "headers": {},
            "batch": {
                "enabled": False,
                "concurrency": 2
            }
        },
        "local": {
            "modelPath": "hf:ggml-org/embeddinggemma-300m-qat-q8_0-GGUF/embeddinggemma-300m-qat-Q8_0.gguf",
            "modelCacheDir": None
        }
    },
    "search": {
        "defaultLimit": 5,
        "maxLimit": 20,
        "maxSnippetChars": 700,
        "hybrid": {
            "enabled": True,
            "vectorWeight": 0.7,
            "textWeight": 0.3,
            "candidateMultiplier": 4
        },
        "mmr": {
            "enabled": True,
            "lambda": 0.7
        },
        "temporalDecay": {
            "enabled": True,
            "halfLifeDays": 30
        }
    },
    "files": {
        "dailyFormat": "memory/{date}.md",
        "longTerm": [
            "MEMORY.md",
            "memory/preferences.md",
            "memory/decisions.md",
            "memory/learnings.md",
            "memory/projects.md",
            "memory/contacts.md"
        ],
        "extraPaths": [],
        "multimodal": {
            "enabled": False,
            "modalities": ["image", "audio"],
            "maxFileBytes": 10000000
        }
    },
    "indexing": {
        "chunkSize": 400,
        "chunkOverlap": 80,
        "watch": True,
        "watchDebounceMs": 1500,
        "cache": {
            "enabled": True,
            "maxEntries": 50000
        }
    },
    "sessions": {
        "enabled": False,
        "deltaBytes": 100000,
        "deltaMessages": 50,
        "retentionDays": 90
    },
    "citations": "auto",
    "write": {
        "timestamp": True,
        "timestampFormat": "%H:%M",
        "defaultTags": []
    }
}


def load_config(config_path: str = None) -> Dict[str, Any]:
    """Load configuration from file or use defaults

    Args:
        config_path: Path to config file (optional)

    Returns:
        Merged configuration dictionary
    """
    config = DEFAULT_CONFIG.copy()

    if config_path is None:
        # Try default locations
        default_paths = [
            "~/.claude/memory/config.yaml",
            os.path.join(os.path.dirname(__file__), "..", "config.yaml")
        ]
        for path in default_paths:
            expanded = os.path.expanduser(path)
            if os.path.exists(expanded):
                config_path = expanded
                break

    if config_path and os.path.exists(os.path.expanduser(config_path)):
        with open(os.path.expanduser(config_path), 'r') as f:
            user_config = yaml.safe_load(f)
            if user_config:
                config = _deep_merge(config, user_config)

    # Expand memory directory
    config["memoryDir"] = os.path.expanduser(config["memoryDir"])

    # Replace {memoryDir} token in storage path
    if "storage" in config and "path" in config["storage"]:
        config["storage"]["path"] = config["storage"]["path"].replace(
            "{memoryDir}", config["memoryDir"]
        )

    return config


def _deep_merge(base: Dict, update: Dict) -> Dict:
    """Deep merge two dictionaries

    Args:
        base: Base dictionary
        update: Dictionary to merge into base

    Returns:
        Merged dictionary
    """
    result = base.copy()
    for key, value in update.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result
