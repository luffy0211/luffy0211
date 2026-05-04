---
name: ecom-status
description: |
  查看 Jvlang 商品分发系统运行状态、后端健康、Agent 连接、数据库信息。
  触发词: "状态" / "status" / "健康检查" / "health" / "agent状态"
---

# 系统状态

## 执行

```bash
# 后端健康检查
curl -s http://localhost:8000/api/health

# Jvlang 详细状态
curl -s http://localhost:8000/api/jvlang/health

# Agent 在线列表
curl -s http://localhost:8000/api/jvlang/agent/status
```

## 检查项

- 后端是否运行 (localhost:8000)
- Jvlang 模块是否正常 (/api/jvlang/*)
- 有多少 Agent 在线
- 数据库文件大小 (backend/jvlang/data.db)
