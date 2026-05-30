# ECS 蓝绿发布方案

## 目标

把后端发布从“覆盖代码后直接 `systemctl restart ecom-backend`”升级为单台 ECS 蓝绿发布，降低正在使用的用户、Agent WebSocket 和后台任务被突然中断的概率。

## 当前线上基线

- ECS：`root@47.118.16.115`
- 项目目录：`/opt/ecom-image-optimizer`
- Nginx 站点：`/etc/nginx/sites-enabled/ecom`
- 当前后端：`ecom-backend`，监听 `127.0.0.1:8001`
- 蓝绿端口：
  - blue：`127.0.0.1:8001`
  - green：`127.0.0.1:8002`

## 推荐命令

第一次只安装双服务单元，不切流量：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\deploy-ecs-bluegreen.ps1 -SetupOnly
```

完整蓝绿发布：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\deploy-ecs-bluegreen.ps1
```

只演练本地检查和打包，不上传、不切流：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\deploy-ecs-bluegreen.ps1 -DryRun
```

回滚到另一个健康端口：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\deploy-ecs-bluegreen.ps1 -Rollback
```

回滚脚本会先启动目标端口并做健康检查，再切回 Nginx。

如果没有在线 Agent，切流后默认保留旧端口作为回滚窗口。确认新版本稳定后，如果希望发布脚本自动停止旧端口：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\deploy-ecs-bluegreen.ps1 -StopOldAfterSwitch
```

## 发布流程

1. 确认当前 `HEAD == origin/main` 且工作树干净。
2. 运行 `scripts/check-secrets.ps1 -All`，阻止 env、db、token、secret 混入包。
3. 查询 ECS `backend/data.db`，如果存在 `running`、`crawling`、`scoring`、`fetching` 任务则默认拒绝发布。
4. 构建前端并创建部署包，排除 `.env`、`*.db`、`node_modules`、`.venv`、日志、state、token 等保护路径。
5. 判断 Nginx 当前 upstream 指向端口，例如 `8001`。
6. 把新版本启动在另一个端口，例如 `8002`。
7. 新端口通过 `/api/health`、`/api/jvlang/health`、`/api/jvlang/agent/version` 后，修改 Nginx upstream 并 `nginx -t && systemctl reload nginx`。
8. 公网健康检查通过后，如果切流前有在线 Agent，先停止旧端口，强制旧 WebSocket 断开。
9. Agent 按已有自动重连逻辑重新经过 Nginx 连接到新端口。
10. 如果 Agent 没有在等待窗口内恢复，脚本会启动旧端口、把 Nginx 切回旧端口、停止新端口并报错。
11. 如果没有在线 Agent，脚本默认保留旧端口作为回滚窗口；只有显式 `-StopOldAfterSwitch` 才停止旧端口。

## 风险边界

- Nginx reload 是平滑的，但有在线 Agent 时脚本会主动停止旧端口，让 Agent WebSocket 断开一次并重连到新端口。
- 如果切流后 Agent 没有迁移到新端口，新端口会显示 `agents=0`；脚本会自动回滚，不能把这种状态当作发布成功。
- 数据库 metadata 同步仍然发生在切流前；涉及不兼容 schema 的变更必须先单独评估。
- `-Force` 会绕过运行中任务保护，只能在人工确认任务可中断或可恢复时使用。
- 默认保留旧端口会多占用一份后端进程资源；下一次蓝绿发布会先停止非当前流量端口再启动新版本。
- 脚本不会上传 `.env`、数据库、token、登录态、`.venv`、`node_modules`。

## 验证

发布后至少验证：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\verify-deploy.ps1 -RemoteHost root@47.118.16.115 -RemoteKey C:/Users/Administrator/.ssh/ZS.pem -RemotePort 8001
curl.exe -fsS https://jvlangai.com/api/health
curl.exe -fsS https://jvlangai.com/api/jvlang/health
```

如果当前 Nginx 指向 `8002`，`verify-deploy.ps1` 的 `-RemotePort` 改成 `8002`。
