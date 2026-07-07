#!/usr/bin/env python3
"""
sync_token.py — 修复 Agent 连接问题

当本地 .jvlang_token.json 中的 token 与服务器不一致时，
删除本地缓存 token，让 agent 在下次启动时重新配对。

用法:
    python sync_token.py
"""
import io
import json
import os
import sys

# Fix Windows console encoding
if sys.platform.startswith("win"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TOKEN_FILE = os.path.join(BASE_DIR, ".jvlang_token.json")


def main():
    print("=" * 50)
    print("  Jvlang Agent Token 修复工具")
    print("=" * 50)
    print()

    if not os.path.exists(TOKEN_FILE):
        print(f"[OK] 本地 token 文件不存在: {TOKEN_FILE}")
        print("     下次启动 agent 会自动进入配对流程")
        return

    # 显示当前 token 信息
    with open(TOKEN_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    agent_id = data.get("agent_id", "")
    agent_token = data.get("agent_token", "")
    code = data.get("code", "")

    print(f"当前本地 token:")
    print(f"  agent_id    = {agent_id}")
    print(f"  agent_token = {agent_token[:16]}...{agent_token[-8:]}")
    print(f"  code        = {code}")
    print()

    # 备份并删除
    backup = TOKEN_FILE + ".bak"
    os.rename(TOKEN_FILE, backup)
    print(f"[DONE] 已备份到: {backup}")
    print(f"[DONE] 已删除: {TOKEN_FILE}")
    print()
    print("下一步:")
    print("  1. 启动 jvlang-agent.exe (会显示新的 6 位配对码)")
    print("  2. 在前端页面 https://jvlangai.com/jvlang 输入配对码")
    print("  3. Agent 自动连接成功")
    print()
    print("如果需要恢复旧 token, 将 .jvlang_token.json.bak 改名回 .jvlang_token.json")


if __name__ == "__main__":
    main()
