# 定制化底座 PR 说明

日期：2026-06-06
分支：`refactor/customization-foundation`
生产策略：仅本地改动，不部署 ECS，不上传 OSS，不重启线上服务

## 目标

把当前 Jvlang 系统从“单一固定产品形态”推进到“可按客户项目配置入口、平台、功能和限制”的底座，为后续对外定制服务做准备。

## 主要改动

- 新增 `Tenant` / `TenantMember`，给每个旧用户自动创建默认客户项目。
- 新增 `/api/jvlang/app-config`，输出和更新客户项目配置。
- 新增统一默认配置：品牌、导航、平台目录、功能开关、任务限制、Agent channel。
- 新增后端 capability gate：功能、平台、平台能力和租户限制校验。
- 接入关键入口：批量生图、Seedance、采集任务、上架任务、物流导出、售后查询、平台登录。
- 前端顶栏、侧栏、账号页改为读取 app-config。
- 账号页不再使用硬编码平台兜底；显式空平台不会回退全平台。
- 隐藏的淘宝/天猫不会显示，也不会请求账号接口。
- 登录切换账号时清理 app-config cache，避免客户配置串号闪现。

## 权限和安全边界

- `PUT /app-config` 只允许系统 admin 或当前 tenant owner。
- 普通 member 不能修改客户项目配置。
- app-config 更新会校验平台、导航和限制结构，避免坏配置写入后导致 500。
- 默认租户迁移只修复 `user-{id}` 旧默认租户 owner，不在运行时把普通 member 自动提权。
- 新增配置不包含密钥，不写入 `.env`、数据库备份或 OSS 文件。

## 验证

- `python -m pytest backend\jvlang\tests`
- `python -m py_compile ...`
- `npm run test`
- `npm run build`
- 本次改动前端文件 `npx eslint ...`
- `.\scripts\check-secrets.ps1`
- `git diff --check`
- Playwright：默认配置、自定义配置、空配置三组账号页验证

## 已知非阻塞项

- 全仓 `npm run lint` 仍存在既有 lint 债务，非本次改动引入。本次改动过的前端文件单独 eslint 已通过。
- 当前数据仍以 `user_id` 为主隔离；tenant 本轮作为客户配置边界。多成员共享商品/任务需要后续单独迁移。
- Agent 版本按 tenant/channel 返回仍是下一阶段，不在本 PR 强行改旧 exe 更新协议。

## 不包含

- 不部署 ECS。
- 不上传或替换 Agent exe/module。
- 不迁移 crawler/uploader/login 主流程。
- 不删除现有淘宝/天猫采集代码，只隐藏默认入口并通过配置控制能力。
