# 定制化底座当前状态与后续开发顺序

日期：2026-06-06  
当前基线：`main` @ `9c134d0`  
状态：已合并到 main，未部署 ECS，未推 OSS，未更新 Agent exe。

## 当前已完成

### PR #185：定制化底座第一阶段

Merge commit：`98836c0`

已完成范围：

- 新增 `Tenant` / `TenantMember` 多租户基础模型。
- 新增 `/api/jvlang/app-config`，支持租户级功能开关、平台能力、导航、品牌和 Agent channel 配置。
- 新增后端 `require_feature`、`require_platform`、`require_platforms` 能力 gate。
- 将任务、选品、笔记、监控、店铺账号、平台登录/登出等关键副作用入口接入 gate。
- 前端接入 app-config，导航、侧边栏、账号页、auth 缓存按租户配置生效。
- 默认隐藏淘宝/天猫，保留采集兼容，不允许默认上架。
- 修复默认租户初始化和老用户坏数据修复路径。

验证结果：

- 后端全量测试通过。
- 前端测试通过。
- 前端 build 通过。
- GitHub CI backend/frontend 通过。

### PR #186：权限 gate follow-up 加固

Merge commit：`9c134d0`

已完成范围：

- `GET /api/jvlang/platforms?codes=...` 默认不能绕过 `visible=false`。
- `include_hidden=true` 诊断入口仅允许 admin / tenant owner，且后续修正为允许隐藏内容业务平台只读状态查询，保证 notes 页面能查 `xhs_note`。
- 淘宝/天猫仍保持 hidden + collect-only，不重新暴露上架、登录或监控能力。
- Agent RPC 参数限制为最终允许返回的平台集合，避免被过滤平台继续传给 Agent。
- app-config 平台 capability 加白名单，后端拒绝未知 capability，前端 normalize 也会丢弃未知 capability。

验证结果：

- PR CI backend/frontend 通过。
- main CI backend/frontend 通过。
- 后端全量测试：`450 passed`。
- 前端测试：`26 passed`。
- 前端 build 通过。

## 当前不能做的事

- 不直接部署 ECS。
- 不推 OSS。
- 不更新 Agent exe。
- 不让客户环境直接使用 main 新版本。
- 不把本轮定制化底座当成已完成的企业级 SaaS 权限体系。

原因：这轮只完成了定制化底座和关键 gate，线上仍应保持当前稳定版本，等本地全平台回归和定制化管理流程明确后再安排部署窗口。

## 当前仍需注意的风险

- 前端全量 `npm run lint` 仍有历史债，PR #186 已确认本次改动文件 targeted eslint 通过，但全仓 lint 尚未清零。
- app-config 默认值目前前后端仍各有一份，已加白名单降低漂移风险，但长期应继续收敛。
- hidden read 策略当前是“隐藏内容业务平台可按 code 只读查状态”，不是只写死 `xhs_note`。如果未来产品要求更严格，需要单独小 PR 收窄。
- 默认租户修复策略偏向兼容老用户。如果未来引入真正的 tenant/member 禁用语义，要把 legacy repair 和 deliberate disable 分开。
- 仍缺少正式审计日志、配置变更记录、细粒度角色权限、租户配置导入导出和可视化定制后台。

## 后续开发顺序

### 1. 本地全平台回归，不部署

目标：确认 main 的定制化底座没有破坏当前核心业务流。

范围：

- 登录态管理。
- 采集任务。
- 小红书上架。
- 抖店上架。
- 账号管理。
- notes 内容发布。
- 平台监控页面。
- 批量生图。

验证：

- 本地后端和前端启动。
- Playwright 浏览器检查核心页面。
- 手动触发至少一条采集、一条上架、一条内容/监控相关只读请求。
- 记录失败日志，不直接部署修复。

### 2. 定制化配置管理最小后台

目标：让未来客户定制不靠手改 JSON。

范围：

- app-config 只读查看页。
- owner/admin 修改功能开关。
- 平台 visible/enabled/capability 的受控编辑。
- 配置保存前校验和预览。

验证：

- 普通 member 不能编辑。
- owner/admin 能编辑。
- 关闭功能后对应前端入口隐藏，后端 API 返回 403。
- 错误 capability 无法保存。

### 3. 配置变更审计

目标：企业级定制服务必须知道谁改了什么、什么时候改、改前改后是什么。

范围：

- 新增配置变更审计表。
- `/app-config` 更新时写审计日志。
- 审计记录避免写入 token、cookie、登录态等敏感信息。

验证：

- 每次配置更新都有审计记录。
- 普通用户不能查看审计。
- admin/owner 能查看当前租户审计。

### 4. 前后端默认配置收敛

目标：降低长期维护时前后端默认 app-config 漂移风险。

范围：

- 后端作为默认配置权威来源。
- 前端 fallback 只保留安全空配置或由脚本生成。
- 增加默认配置一致性测试或生成脚本。

验证：

- 前端离线 fallback 不暴露隐藏平台。
- 后端默认配置变更时，前端测试能发现漂移。

### 5. 部署前专项检查

目标：决定是否把定制化底座推到 ECS。

前置条件：

- 本地全平台回归通过。
- 至少一轮同事 review 通过。
- 数据库迁移策略确认。
- 回滚方案确认。
- 当前线上任务窗口确认。

验证：

- `scripts/check-secrets.ps1` 通过。
- `scripts/verify-deploy.ps1` 预检查通过。
- 部署只在明确窗口执行，不自动触发。

## 当前结论

定制化底座已经可以作为后续开发基线，但还不应该直接上线客户环境。

现在最合理的状态是：

- `main` 保存已验证的底座能力。
- ECS 继续运行当前稳定版本。
- 后续所有增强继续走小 PR、review、CI、再决定是否部署。
