# 协作开发指南

> 两个人交替开发同一个项目，避免互相覆盖。谁改谁负责同步。

## 仓库

- **GitHub**: https://github.com/2EU55/ecom-image-optimizer
- **公网**: https://jvlangai.com
- **服务器**: 47.118.16.115 (SSH key: `~/.ssh/ZS.pem`)

## 开发流程

### 每天开始前

```bash
# 拉最新代码
git pull origin master
```

### 改完代码后

```bash
# 1. 看自己改了什么
git status
git diff

# 2. 提交
git add -A
git commit -m "feat/fix/refactor: 简短描述"

# 3. 先拉再推（防止冲突）
git pull --rebase origin master
git push origin master
```

### 如果 git pull 冲突了

**不要慌，冲突很正常。就是两人改了同一个文件的同一行。**

冲突文件会长这样：

```
router.include_router(users.router, prefix="/users", tags=["luffy-users"])
<<<<<<< HEAD
# 我是 B，在 router.py 末尾加了数据统计路由
=======
# 我是 A，在 router.py 末尾加了 agent 状态检查
>>>>>>> master
```

- `<<<<<<< HEAD` 到 `=======` 之间 = **你自己的代码**
- `=======` 到 `>>>>>>> master` 之间 = **别人已经合入的代码**
- 你决定保留哪一个，或者俩都留

```bash
# 1. 看哪些文件冲突了
git status

# 2. 打开冲突文件，搜 <<<<<< 找到冲突位置
#    手动编辑，删掉 <<<<<<< / ======= / >>>>>>> 这三行标记
#    保留你想留的代码

# 3. 改完后
git add .
git commit -m "merge: 解决冲突，两人的改动都保留"
git push origin master
```

**如果不想自己解决，把冲突文件发给我，我帮你合并。**

## 目录结构（记住什么东西在哪）

```
ecom-image-optimizer/
├── backend/
│   ├── main.py              # FastAPI 入口
│   └── luffy/               # 商品分发核心代码
│       ├── routers/          # API 路由
│       ├── services/         # 业务逻辑
│       ├── crawler/          # 爬虫（淘宝/天猫/3e3e）
│       ├── uploader/         # 上架器（微信/视频号/小红书/抖店/千牛）
│       ├── login/            # 各平台登录
│       └── agent_main.py     # 本地 Agent 主程序
├── frontend/
│   └── src/
│       ├── app/luffy/        # 页面
│       ├── components/luffy/ # 组件
│       └── lib/luffy-api.ts  # API 客户端
```

## 部署到公网

**只有确认代码没问题了才部署。**

```bash
# 本地构建前端
cd frontend && npm run build

# 打包代码
cd ..
tar --exclude='.git' --exclude='__pycache__' --exclude='*.pyc' \
    --exclude='node_modules' --exclude='.next' --exclude='outputs' \
    --exclude='uploads' --exclude='*.db' --exclude='.env' \
    -czf /tmp/ecom-deploy.tar.gz .

# 上传到服务器
scp -i ~/.ssh/ZS.pem /tmp/ecom-deploy.tar.gz root@47.118.16.115:/tmp/

# SSH 到服务器部署
ssh -i ~/.ssh/ZS.pem root@47.118.16.115

# --- 在服务器上 ---
cd /opt/ecom-image-optimizer
tar -xzf /tmp/ecom-deploy.tar.gz --overwrite
chown -R ecom:ecom /opt/ecom-image-optimizer/

# 创建/更新数据库表
cd backend
.venv/bin/python -c "
import asyncio
from luffy.database import engine, Base
async def main():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
asyncio.run(main())
"

# 重启服务
systemctl restart ecom-backend

# 检查
curl -s http://127.0.0.1:8001/api/health
# 应该返回 {"status":"ok","service":"luffy-distribution"}

# 退出服务器
exit
```

```bash
# 本地验证
curl -s https://jvlangai.com/api/health
```

## 规则

1. **提交前先拉**：`git pull --rebase` 再 `push`，冲突最少
2. **别提交这些**：`.env`（密钥）、`*.db`（数据库）、`__pycache__/`、`node_modules/`、`outputs/`、`uploads/`
3. **每次提交只改一个东西**：方便另一个人看懂
4. **commit message 用中文**：简短说清楚改了什么
5. **部署完要验证**：打开 https://jvlangai.com/luffy 看一眼
6. **出问题了别慌**：服务器有备份，跑 `systemctl restart ecom-backend` 通常能恢复

## 快速排查

| 问题 | 检查 |
|------|------|
| 网站打不开 | `ssh root@47.118.16.115 "systemctl is-active ecom-backend"` |
| 502 错误 | `ssh root@47.118.16.115 "systemctl restart ecom-backend"` |
| 前端显示不对 | 重新 `npm run build` 然后部署 |
| 登录不了 | 检查数据库 `luffy_users` 表是否存在 |
| Agent 连不上 | 确保 agent 的 `LUFFY_SERVER_URL=https://jvlangai.com` |
