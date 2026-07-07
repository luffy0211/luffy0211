---
name: git-sync
description: |
  安全同步代码到 GitHub：暂存本地 → 拉取远程 → 合并冲突 → 推送。
  触发词: "同步" / "sync" / "推上去" / "推到github" / "推送到" / "git push" / "拉取" / "合并"
---

# Git 安全同步

两人协作场景：拉取远程最新代码，智能合并本地改动，保留双方修改，推回 GitHub。

## 流程

### 1. 检查状态

```bash
git remote -v
git status
git log --oneline -5
```

如果工作区干净（没有未提交的改动），直接 `git pull --ff-only && git push`。

### 2. 暂存本地改动

```bash
git stash push -m "sync-$(date +%m%d-%H%M)"
```

### 3. 拉取远程

```bash
git pull origin main
```

### 4. 恢复本地改动

```bash
git stash pop
```

### 5. 处理冲突（如有）

冲突文件会出现 `<<<<<<< Updated upstream` / `>>>>>>> Stashed changes` 标记。

**冲突解决原则：**

- **双方都改了同一个函数签名**（比如都加了参数）→ 保留两者，合并参数列表
- **双方都加了 import** → 保留两者，去重
- **一方加了新代码块，另一方改了同位置** → 两者都保留，新代码在前，修改在后
- **双方改了一样的变量名/逻辑** → 用更完整的版本（通常是 stashed changes，因为那是我们的增强版）
- **不确定时** → 保留双方改动，标记出来让用户确认

**不要做的：**
- 不要粗暴选某一方丢掉另一方
- 不要删除协作者新加的函数/端点
- 不要改动协作者引入的新 import 和依赖

### 6. 标记已解决

```bash
git add <conflict-file-1> <conflict-file-2> ...
```

### 7. 添加所有文件并提交

```bash
git add -A  # 或逐个添加
git status  # 确认变更清单
```

提交前必须运行泄密/保护文件检查：

```powershell
.\scripts\check-secrets.ps1
```

**提交信息格式：**
```
<type>: <简短描述>

- 我方改动要点1
- 我方改动要点2
- 合并协作者改动：<对方改了什么>

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
```

Type 选：`feat`（新功能）、`fix`（修bug）、`merge`（纯合并）、`chore`（杂项）。

### 8. 推送

```bash
git push origin main
```

推送前确认：
- 远端地址是 `https://github.com/2EU55/playwright-.git`
- 没有遗漏文件（检查 `git status`）
- 冲突已全部解决（搜索 `<<<<<<` 残留）

## 常见场景处理

### 场景A：本地无改动，直接快进

```bash
git pull --ff-only
```

### 场景B：stash pop 无冲突

自动合并成功，直接 `git add -A && git commit && git push`。

### 场景C：stash pop 有冲突

按步骤5手动解决，**优先保留双方改动**。解决后验证：

```bash
# 确保没有残留冲突标记
grep -rn "<<<<<<" backend/jvlang/
grep -rn ">>>>>>" backend/jvlang/

# 确保 Python 语法正确（可选）
cd backend && python -c "import py_compile; [py_compile.compile(f'$f', doraise=True) for f in __import__('glob').glob('jvlang/**/*.py', recursive=True)]"
```

### 场景D：GitHub 代理问题

国内网络需要先配代理：

```bash
git config http.proxy http://127.0.0.1:7897
```

### 场景E：push 失败 — 有人在你合并期间又推了新提交

```bash
git pull --rebase origin main
# 如有冲突，解决后
git push origin main
```

## 安全检查

提交前：

```powershell
.\scripts\check-secrets.ps1
```

推送后验证：

```bash
# 确认远程和本地一致
git log --oneline -3
git ls-remote origin main
```

## 注意事项

- **永远不要 force push** 到 main/master
- 不要在 commit message 中包含敏感信息（API key、密码等）
- `.env` 文件不会提交（已在 .gitignore 中）
- 如果协作者提交了数据库迁移，部署后需要重启后端
