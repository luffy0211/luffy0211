# Jvlang 定制化底座 8 小时长任务执行计划

日期：2026-06-05
执行分支：`refactor/customization-foundation`
生产策略：ECS 生产版本冻结，不部署、不重启、不替换线上文件
备份基线：`C:\Users\Administrator\Desktop\ecom-prod-backups\jvlang-prod-baseline-20260605-233340`

## 1. 目标

本次长任务的目标不是把所有未来定制一次性做完，而是先把“客户定制控制面”落到代码里，形成以后所有定制都可以复用的底座。

本轮必须完成的最小闭环：

1. 新增客户项目层：`Tenant`、`TenantMember`。
2. 给现有用户自动绑定默认 tenant，保持旧数据可用。
3. 新增统一应用配置：默认菜单、平台、功能开关、限制。
4. 新增 `/api/jvlang/app-config`。
5. 前端核心导航和平台入口能从 app-config 读取，失败时使用当前默认兜底。
6. 新增后端能力准入服务，至少接入关键任务入口。
7. 默认配置下，现有线上行为保持一致。

## 2. 非目标

本轮不做以下事项：

- 不部署 ECS。
- 不改 OSS exe/module 版本。
- 不改同事负责的 `crawler/`、`uploader/`、`login/`、`agent_main.py` 主流程。
- 不做完整插件系统。
- 不把商品模型彻底重构成多行业模型。
- 不把 Agent 一次性改成薄浏览器执行器。
- 不删除现有平台逻辑，只把入口和准入控制抽出来。

## 3. 长任务运行规则

### 3.1 不间断执行原则

执行过程中尽量不中断，按阶段循环：

1. 修改一小组相关文件。
2. 运行最小验证。
3. 修复失败。
4. 更新计划状态。
5. 进入下一阶段。

如果遇到上下文压缩、中断或进程超时，继续执行时以本文件和 `git diff` 为准恢复。

### 3.2 停止条件

只有出现以下情况才暂停并汇报：

- 需要生产写操作。
- 需要密钥或外部付费 API 写操作。
- 数据迁移会破坏旧数据且无法兼容。
- 同事负责文件必须改动，且不是可绕开的接口适配。
- 测试失败三轮后仍是同一根因。
- 用户发来新的冲突指令。

### 3.3 禁止动作

- 禁止部署 ECS。
- 禁止重启线上服务。
- 禁止上传 exe/module 到 OSS。
- 禁止 force push。
- 禁止回滚用户或同事已有改动。
- 禁止把 `.env`、db、密钥文件写进 Git。

## 4. 代码所有权边界

当前身份：`2EU55`。

可以直接修改：

- `frontend/src/`
- `backend/main.py`
- `backend/jvlang/router.py`
- `backend/jvlang/routers/`
- `backend/jvlang/models.py`
- `backend/jvlang/database.py`
- `backend/jvlang/services/`
- `docs/`
- `scripts/`

尽量不修改：

- `backend/jvlang/crawler/`
- `backend/jvlang/uploader/`
- `backend/jvlang/login/`
- `backend/jvlang/agent_main.py`

如果确实需要 Agent RPC 适配，优先只改 `backend/jvlang/agent_rpc/` 的 server-facing schema 或路由参数，不进入具体平台 uploader/login 实现。

## 5. 阶段计划

### Phase 0：执行准备和默认配置盘点

目标：把当前系统能力盘成默认配置，作为后续 app-config 的初始值。

动作：

- 记录当前 Git 基线和工作树状态。
- 读取前端导航、平台配置、监控平台、任务类型。
- 读取后端平台能力常量、任务限制、Agent 版本响应。
- 生成默认配置代码时，必须保证今天默认显示不变。

交付：

- 默认功能列表。
- 默认平台列表。
- 默认菜单结构。
- 默认限制清单。

验收：

- 没有业务代码改动时，状态清晰。
- 能从单一默认配置对象推导主要 UI 入口。

### Phase 1：客户项目底座

目标：新增 tenant 概念，但不改变旧用户行为。

动作：

- 在 `models.py` 新增：
  - `Tenant`
  - `TenantMember`
- 在 `User` 上新增 `default_tenant_id` 或通过 `TenantMember` 解析默认 tenant。
- 在 `database.py` 初始化时创建表。
- 新增默认 tenant 初始化逻辑：
  - 每个没有 tenant 的用户自动创建一个默认 tenant。
  - tenant 名称可用用户名派生。
  - admin 用户仍保持原角色。
- 新增服务：
  - `tenant_service.py`
  - `get_or_create_default_tenant`
  - `get_current_tenant`

验收：

- 旧用户可以登录。
- 旧用户可以解析到 tenant。
- 旧数据暂时仍按 user_id 读取，不强制迁移所有表。

### Phase 2：app-config 后端

目标：后端统一输出客户可用能力和 UI 配置。

动作：

- 新增 `backend/jvlang/services/app_config_service.py`。
- 新增 `backend/jvlang/schemas/app_config.py` 或放入 router 局部 schema。
- 新增 `backend/jvlang/routers/app_config.py`。
- 在主 router 注册 `/app-config`。
- 默认 app-config 包含：
  - tenant 信息
  - feature flags
  - nav groups
  - platforms
  - platform capabilities
  - limits
  - agent channel
  - brand

验收：

- `GET /api/jvlang/app-config` 登录后返回完整配置。
- 默认配置与当前系统入口一致。
- 接口失败不会影响其它接口。

### Phase 3：前端接入 app-config

目标：前端核心入口从服务端配置读取，并保留本地兜底。

动作：

- 在 API client 增加 `getAppConfig`。
- 新增前端类型 `AppConfig`。
- 新增 app-config hook 或 context。
- 顶部导航从 app-config 读取。
- 侧边栏从 app-config 读取。
- 平台账号页优先从 app-config 平台配置读取。
- app-config 加载失败时使用当前硬编码默认配置。

验收：

- 默认视觉和当前基本一致。
- 关闭某功能后，入口可以消失。
- app-config 请求失败时不白屏。
- `npm run build` 通过。

### Phase 4：后端能力准入

目标：前端隐藏不是唯一控制点，后端能拒绝未开通能力。

动作：

- 新增 `backend/jvlang/services/capability_service.py`。
- 提供：
  - `require_feature`
  - `require_platform`
  - `require_platform_capability`
  - `get_limit`
- 第一轮接入：
  - 批量生图
  - seedance
  - task 创建中的 upload/crawl
  - 平台登录入口
- 错误用 403 或 400，消息清晰。

验收：

- 默认 tenant 下不影响当前任务创建。
- 关闭 feature 后 API 拒绝。
- 关闭 platform 后 API 拒绝。
- 单元测试覆盖允许和拒绝路径。

### Phase 5：平台目录收口第一步

目标：先把平台目录变成一个可复用源，不要求一次替换所有散落常量。

动作：

- 在 app-config service 中定义平台目录。
- 后端能力校验读取同一目录。
- 前端平台页读取 app-config。
- 暂不强行改监控服务和 Agent RPC 的所有常量。

验收：

- 新增/关闭平台入口不需要同时改多个前端文件。
- 后端任务准入和前端入口基于同一份配置。

### Phase 6：验证和修复

目标：确认默认行为不破坏，形成可继续迭代的基线。

动作：

- `python -m py_compile` 关键新增/修改 Python 文件。
- 运行相关 pytest。
- 前端 `npm run build`。
- 必要时本地启动后端和前端，用 Playwright 检查：
  - 登录后页面不白屏
  - 顶部导航存在
  - 平台账号页可加载
  - 批量生图页可加载

验收：

- 默认配置下主要页面可用。
- 新增能力准入测试通过。
- 没有触碰 ECS。

## 6. 建议实现顺序

1. 写计划文档。
2. 建本地分支。
3. 盘点默认配置。
4. 新增 tenant 模型和服务。
5. 新增 app-config 后端。
6. 加后端测试。
7. 前端接入 app-config。
8. 新增 capability service。
9. 接入关键 API。
10. 跑验证。
11. 生成执行报告。

## 7. 验证命令

后端：

```powershell
cd backend
python -m pytest jvlang/tests/test_auth.py jvlang/tests/test_tasks.py
python -m py_compile jvlang/models.py jvlang/database.py
```

前端：

```powershell
cd frontend
npm run build
```

项目脚本：

```powershell
.\scripts\status.ps1 -BaseUrl https://jvlangai.com
.\scripts\check-secrets.ps1
```

注意：`status.ps1` 只用于确认线上仍健康，不代表把本地大改部署上线。

## 8. 回滚策略

本地回滚：

- 当前分支所有改动都在 `refactor/customization-foundation`。
- 生产 `main` 基线为 `78da6f1fc04a578d214ad62b5c1566aa1c99329d`。
- 如需放弃本地大改，切回 `main` 即可，不影响 ECS。

生产回滚：

- 本轮不部署，所以生产不需要回滚。
- 如未来部署失败，可使用备份目录里的 `FREEZE_SUMMARY.txt`、ECS 远程归档和数据库备份恢复。

## 9. 成功标准

本轮长任务完成时，应满足：

- 有明确 tenant 底座。
- 有统一 app-config API。
- 前端核心入口开始配置化。
- 后端关键任务入口有能力准入。
- 默认配置下系统表现与当前线上一致。
- 测试和构建结果有记录。
- ECS 仍保持原版本运行。

## 10. 后续延伸

本轮完成后，下一轮再做：

- Agent 版本按 tenant/channel 返回。
- module release manifest 支持客户通道。
- 平台监控服务完全读取平台目录。
- 商品字段 schema 化。
- Agent 薄执行器迁移。
