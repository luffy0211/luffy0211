# 巨浪商品分发 (Luffy)

电商商品采集与多平台分发系统。

## 功能

- **商品采集**：从 TMall、淘宝、3e3e 等平台爬取商品信息
- **商品管理**：商品列表、批量操作、Excel 导入导出
- **多平台分发**：微信小店、视频号、小红书、抖店、千牛
- **设备管理**：Playwright 浏览器 Agent 绑定
- **定时任务**：APScheduler 驱动的定时采集/分发

## 开发

```bash
cd backend
pip install -r requirements.prod.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000

cd frontend
npm install
npm run dev
```

## 部署

本地模式：FastAPI 直接服务 `frontend/out` 静态文件，访问 `http://localhost:8000`。

公网模式：Nginx 反代到 FastAPI + 服务静态文件。
