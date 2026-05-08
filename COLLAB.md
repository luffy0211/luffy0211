# 协作开发指南

> 两个人交替开发同一个项目，避免互相覆盖。谁改谁负责同步。

## 仓库

- **GitHub**: https://github.com/2EU55/ecom-image-optimizer
- **公网**: https://jvlangai.com
- **服务器**: 47.118.16.115 (SSH key: `~/.ssh/ZS.pem`)

## 文件所有权

**详细的文件归属规则在 CLAUDE.md 里。Claude Code 每次启动都会读，AI 会自动遵守。**

快速记忆：
- **2EU55**：frontend/ + backend/jvlang/routers/ + models.py + database.py + services/（除 crawler_service.py）
- **jvlang0211**：backend/jvlang/crawler/ + uploader/ + login/ + agent_main.py
- **共享文件（改前必须在群里说）**：config.py、crawler_service.py、utils/browser.py

你也可以运行 pre-commit hook 检查是否越界：`git config core.hooksPath .githooks`

## 开发流程

### 每天开始前

```bash
# 拉最新代码
git pull origin master
# 开分支隔离工作
git checkout -b feat/your-change
```

### 改完代码后

```bash
# 1. 看自己改了什么
git status
git diff

# 2. 提交（指定文件，不要用 git add -A）
git add <你改的具体文件>
git commit -m "feat/fix/refactor: 简短描述"

# 3. 合并回 master 并推送
git checkout master
git pull origin master
git merge feat/your-change
git push origin master
git branch -d feat/your-change
```

### 如果 git pull 冲突了

**不要慌，冲突很正常。就是两人改了同一个文件的同一行。**

冲突文件会长这样：

```
router.include_router(users.router, prefix="/users", tags=["jvlang-users"])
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
git add <冲突文件>
git commit -m "merge: 解决冲突，两人的改动都保留"
git push origin master
```

**如果不想自己解决，把冲突文件发给我，我帮你合并。**

## 怎么避免冲突

### 第一招：各改各的目录（最管用）

文件所有权在 CLAUDE.md 里有完整定义。原则：**开工前在群里说一句"我改 xxx 模块"，另一个人就不碰那里。**

### 第二招：开分支（标准做法）

不要直接在 master 上改。每次做新功能开一个分支：

```bash
# 开工
git pull origin master            # 拉最新
git checkout -b feat/my-change    # 开分支

# 在分支上随便改、随便提交，不影响别人
git add <你改的文件>
git commit -m "feat: 做了xxx"

# 做完了，合并回 master
git checkout master
git pull origin master
git merge feat/my-change
git push origin master
git branch -d feat/my-change      # 删掉用完的分支
```

分支的好处：**你的代码没写完之前，你的改动对 master 完全不可见。** 他部署公网、他继续开发，都不受你影响。只有你主动合并了，代码才进入 master。

### 第三招：高频小步提交

一天之内多次 `pull → commit → push`，不要攒三天不改然后一次提交 50 个文件。改得越少、冲突越小。

### 那冲突到底什么时候会发生

只有一种情况：**两人同时改了同一个文件，且改的位置很近。** 如果是不同目录/不同文件/同一文件但完全不同的函数，git 会自动合并，不会有冲突。

### 工作流总结

```
每天开工 → git pull origin master
         → 切分支 git checkout -b feat/xxx
         → 改代码、提交
         → 做完了 → 合并回 master → push
         → 通知另一个人 "我推了，你拉一下"
```

```
ecom-image-optimizer/
├── backend/
│   ├── main.py              # FastAPI 入口
│   └── jvlang/               # 商品分发核心代码
│       ├── routers/          # API 路由
│       ├── services/         # 业务逻辑
│       ├── crawler/          # 爬虫（淘宝/天猫/3e3e）
│       ├── uploader/         # 上架器（微信/视频号/小红书/抖店/千牛）
│       ├── login/            # 各平台登录
│       └── agent_main.py     # 本地 Agent 主程序
├── frontend/
│   └── src/
│       ├── app/jvlang/        # 页面
│       ├── components/jvlang/ # 组件
│       └── lib/jvlang-api.ts  # API 客户端
```

## 部署到公网

**只有确认代码没问题了才部署。**

```bash
# 本地构建前端
cd frontend && npm run build

# 打包代码
cd ..
tar -czf /tmp/ecom-deploy.tar.gz \
    --exclude='.git' --exclude='.claude' \
    --exclude='.venv' --exclude='venv' \
    --exclude='node_modules' --exclude='.next' \
    --exclude='dist' --exclude='build' \
    --exclude='__pycache__' --exclude='*.pyc' --exclude='*.py[cod]' \
    --exclude='*.egg-info' --exclude='*.exe' \
    --exclude='outputs' --exclude='uploads' --exclude='data' \
    --exclude='*.db' --exclude='.env' \
    -czf /tmp/ecom-deploy.tar.gz .

# 上传到服务器
scp -i ~/.ssh/ZS.pem /tmp/ecom-deploy.tar.gz root@47.118.16.115:/tmp/

# SSH 到服务器部署
ssh -i ~/.ssh/ZS.pem root@47.118.16.115

# --- 在服务器上 ---
cd /opt/ecom-image-optimizer
tar -xzf /tmp/ecom-deploy.tar.gz --overwrite

# 创建/更新数据库表
cd backend
.venv/bin/python -c "
import asyncio
from jvlang.database import engine, Base
async def main():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
asyncio.run(main())
"

# 重启服务
systemctl restart jvlang-server

# 检查
curl -s http://127.0.0.1:8000/api/health
# 应该返回 {"status":"ok","service":"jvlang-distribution"}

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
5. **部署完要验证**：打开 https://jvlangai.com/jvlang 看一眼
6. **出问题了别慌**：服务器有备份，跑 `systemctl restart jvlang-server` 通常能恢复

## 快速排查

| 问题 | 检查 |
|------|------|
| 网站打不开 | `ssh root@47.118.16.115 "systemctl is-active jvlang-server"` |
| 502 错误 | `ssh root@47.118.16.115 "systemctl restart jvlang-server"` |
| 前端显示不对 | 重新 `npm run build` 然后部署 |
| 登录不了 | 检查数据库 `jvlang_users` 表是否存在 |
| Agent 连不上 | 确保 agent 的 `JVLANG_SERVER_URL=https://jvlangai.com` |
