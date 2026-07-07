---
name: ecom-tunnel
description: |
  管理 cpolar 公网隧道，用于本地开发时暴露服务。
  触发词: "隧道" / "tunnel" / "cpolar" / "公网"
---

# cpolar 隧道

## 启动隧道

```bash
# 启动 cpolar（映射本地 8000）
cpolar http 8000
```

## 获取公网 URL

```bash
curl -s http://localhost:4040/api/tunnels | python -c "
import json, sys
tunnels = json.load(sys.stdin).get('tunnels', [])
for t in tunnels:
    print(t['public_url'])
"
```

## 注意事项

- cpolar 免费版 URL 每次重启会变
- 免费版有上传大小限制（约 1MB）
- 需要更新 `CORS_ORIGINS` 包含 cpolar 域名
