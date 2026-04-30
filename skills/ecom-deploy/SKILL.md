---
name: ecom-deploy
description: |
  构建前端并部署 Luffy 到公网 jvlangai.com。
  触发词: "部署" / "deploy" / "构建" / "build" / "重启" / "上线"
---

# 部署到公网

## 本地构建

```bash
cd frontend && npm run build
```

## 打包上传

```bash
tar --exclude='.git' --exclude='__pycache__' --exclude='*.pyc' \
    --exclude='node_modules' --exclude='.next' --exclude='outputs' \
    --exclude='uploads' --exclude='*.db' --exclude='.env' \
    -czf /tmp/ecom-deploy.tar.gz .

scp -i ~/.ssh/ZS.pem /tmp/ecom-deploy.tar.gz root@47.118.16.115:/tmp/
```

## 服务器部署

```bash
ssh -i ~/.ssh/ZS.pem root@47.118.16.115 "
cd /opt/ecom-image-optimizer
tar -xzf /tmp/ecom-deploy.tar.gz --overwrite
chown -R ecom:ecom /opt/ecom-image-optimizer/
cd backend
.venv/bin/python -c '
import asyncio
from luffy.database import engine, Base
async def main():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
asyncio.run(main())
'
systemctl restart ecom-backend
sleep 2
curl -s http://127.0.0.1:8001/api/health
"
```

## 验证

```bash
curl -s https://jvlangai.com/api/health
# 应返回 {"status":"ok","service":"luffy-distribution"}
```
