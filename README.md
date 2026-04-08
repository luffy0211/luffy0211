# 电商 SKU 图片优化工具

AI 驱动的电商商品图片批量处理工具。上传 SKU 商品图，自动生成白底图、模特上身图、场景主图。

## 功能

- **去背景** — 基于 rembg (U2Net) 自动抠图，生成透明 PNG
- **虚拟试穿** — 接入 Kling Kolors API，将商品穿到模特身上
- **AI 背景生成** — 基于 Flux 模型，文字描述生成场景背景
- **图片合成** — 自动生成白底图、渐变背景图、场景主图
- **批量处理** — 支持多 SKU 队列处理
- **一键下载** — ZIP 打包下载所有生成图片

## 架构

```
├── backend/          # FastAPI 后端
│   ├── routers/      # API 路由（upload, remove_bg, try_on, generate_bg, compose）
│   ├── services/     # 业务逻辑（rembg, flux, kling, image_compose）
│   ├── uploads/      # 上传文件存储
│   └── outputs/      # 生成结果存储
├── frontend/         # Next.js 16 前端
│   └── src/
│       ├── app/          # 页面
│       ├── components/   # UI 组件
│       ├── lib/          # API 客户端 & 状态管理 (Zustand)
│       └── types/        # TypeScript 类型定义
└── docker-compose.yml
```

## 环境要求

- Python 3.11+
- Node.js 20+
- NVIDIA GPU（推荐，用于 rembg 和 Flux 模型加速）
- Kling API 密钥（虚拟试穿功能）

## 快速开始

### 方式一：Docker Compose（推荐）

```bash
# 1. 配置环境变量
cp .env.example .env
# 编辑 .env，填入 Kling API 密钥

# 2. 启动服务
docker compose up --build
```

前端访问: http://localhost:3000
后端 API: http://localhost:8000

### 方式二：本地开发

```bash
# 后端
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# 前端（新终端）
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

## 使用流程

1. **上传 SKU 图片** — 拖拽或点击上传商品原图
2. **上传模特照片** — 在左侧模特库上传并选择模特
3. **选择背景** — 选择预设背景、上传自定义背景或 AI 生成
4. **开始生成** — 点击"开始生成"按钮，系统自动处理
5. **下载结果** — 预览生成图片，一键 ZIP 下载
