# 电商 SKU 图片 & 视频 AI 工具

AI 驱动的电商服装内容生产平台。上传服装 SKU 图，自动生成模特上身图、场景主图、白底图、文字模板，并支持 **AI 跳舞视频生成**。

---

## 功能总览

| 功能 | 说明 | AI 引擎 |
|------|------|---------|
| 虚拟试穿 | 上传服装图 + 选择模特 → 生成模特上身图 | Gemini (Nano Banana Pro) |
| 场景合成 | 试穿图 + 背景 → 自然场景主图 | Gemini |
| 白底图生成 | 高精度去背景 → 纯白底商品图 | BiRefNet (GPU 加速) |
| AI 文字模板 | 52 种预设风格，AI 生成透明文字图层 | Gemini |
| **跳舞视频** | 换装图 + 舞蹈模板 + 配乐 → AI 跳舞视频 | **Seedance 2.0** |
| 批量处理 | 多 SKU 并发处理，一键 ZIP 下载 | - |

---

## 系统截图

### 图片优化 Tab
```
┌──────────────────────────────────────────────────────────┐
│ [图片优化]  [跳舞视频]                                     │
├──────────┬──────────────────────────┬─────────────────────┤
│ 背景库    │  SKU 上传区               │ 文字模板生成器       │
│ 模特选择  │  SKU 列表                 │ 52种风格             │
│ 品类选择  │  生成结果画廊              │ 拖拽定位             │
│ 开始生成  │  (试穿图/场景图/白底图)     │                     │
└──────────┴──────────────────────────┴─────────────────────┘
```

### 跳舞视频 Tab
```
┌──────────────────────────────────────────────────────────┐
│ [图片优化]  [跳舞视频]                                     │
├──────────┬───────────────────────────────────────────────┤
│ 换装图片  │  当前任务 (进度条/视频播放器)                    │
│ 舞蹈模板  │                                               │
│ 配乐选择  │  生成历史                                      │
│ 参数设置  │  (视频缩略图网格 + 下载)                        │
│ 生成按钮  │                                               │
└──────────┴───────────────────────────────────────────────┘
```

---

## 技术架构

```
                    ┌─────────────────────┐
                    │    用户浏览器         │
                    │  (Next.js 16 静态导出) │
                    └──────────┬──────────┘
                               │ HTTP
                    ┌──────────▼──────────┐
                    │  FastAPI 后端 (:8000) │
                    │  (API + 静态文件服务)  │
                    └──────────┬──────────┘
                               │
              ┌────────────────┼────────────────┐
              ▼                ▼                ▼
     ┌─────────────┐  ┌──────────────┐  ┌──────────────┐
     │ Gemini API   │  │ BiRefNet     │  │ Seedance 2.0 │
     │ (图片生成)    │  │ (本地 GPU)   │  │ (MuAPI)      │
     │ - 虚拟试穿   │  │ - 去背景     │  │ - 跳舞视频    │
     │ - 场景合成   │  │              │  │ - Omni-Ref   │
     │ - 文字模板   │  │              │  │              │
     └─────────────┘  └──────────────┘  └──────────────┘
```

### 后端

| 组件 | 技术 | 说明 |
|------|------|------|
| Web 框架 | FastAPI 0.115 | 异步 API + 静态文件服务 |
| 图片处理 | Pillow 11 | 裁剪、合成、格式转换 |
| 去背景 | BiRefNet + PyTorch | 94% 边缘准确度，GPU 加速 5 秒 |
| 图片生成 | Gemini API (Nano Banana Pro) | 虚拟试穿 + 场景合成 + 文字模板 |
| 视频生成 | seedance-2-api (MuAPI) | Seedance 2.0 Omni-Reference |
| 部署 | uvicorn + cpolar | 本地运行 + 公网隧道 |

### 前端

| 组件 | 技术 | 说明 |
|------|------|------|
| 框架 | Next.js 16.2 (Turbopack) | 静态导出模式 |
| UI 库 | shadcn/ui + Tailwind CSS 4 | 组件化 UI |
| 状态管理 | Zustand 5 | 图片优化 store + 跳舞视频 store |
| 图标 | lucide-react | 统一图标风格 |
| 拖拽上传 | react-dropzone | SKU 图片批量上传 |

---

## 项目结构

```
ecom-image-optimizer/
├── backend/
│   ├── main.py                        # FastAPI 入口，路由注册，静态文件服务
│   ├── requirements.txt               # Python 依赖
│   ├── .env                           # 环境变量 (不入库)
│   ├── routers/
│   │   ├── upload.py                  # 文件上传
│   │   ├── remove_bg.py              # BiRefNet 去背景
│   │   ├── try_on.py                 # Gemini 虚拟试穿
│   │   ├── jimeng.py                 # Gemini 场景合成 + 白底图 + 主图
│   │   ├── compose.py                # 图片合成 (传统方式)
│   │   ├── text_template.py          # AI 文字模板生成 + 应用
│   │   ├── metrics.py                # 性能监控指标
│   │   └── dance_video.py            # 跳舞视频生成 API
│   ├── services/
│   │   ├── gemini_service.py         # Gemini API 封装
│   │   ├── jimeng_service.py         # 场景合成逻辑
│   │   ├── rembg_service.py          # BiRefNet 去背景服务
│   │   ├── image_compose.py          # 图片合成逻辑
│   │   ├── seedance_service.py       # Seedance 2.0 视频生成服务
│   │   └── scene_splitter.py         # 场景图自动裁切
│   ├── models/
│   │   └── dance_schemas.py          # 跳舞视频 Pydantic 模型
│   ├── utils/
│   │   ├── logging_utils.py          # 日志 + 性能监控
│   │   └── image_utils.py            # 图片工具函数
│   ├── assets/
│   │   ├── dances/                   # 舞蹈模板视频 (.mp4)
│   │   └── music/                    # 配乐文件 (.mp3/.wav)
│   ├── uploads/                      # 用户上传文件 (运行时)
│   └── outputs/                      # 生成结果文件 (运行时)
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── layout.tsx            # 根布局
│   │   │   ├── page.tsx              # 主页 (Tab切换: 图片优化/跳舞视频)
│   │   │   └── globals.css           # 全局样式
│   │   ├── components/
│   │   │   ├── DanceVideoPanel.tsx   # 跳舞视频生成面板
│   │   │   ├── GenerationPanel.tsx   # 图片生成控制面板
│   │   │   ├── ResultGallery.tsx     # 结果展示画廊
│   │   │   ├── BackgroundLibrary.tsx # 背景库
│   │   │   ├── SkuUploader.tsx       # SKU 上传组件
│   │   │   ├── SkuCard.tsx           # SKU 卡片
│   │   │   ├── TextTemplateGenerator.tsx  # 文字模板生成器
│   │   │   ├── TextOverlayEditor.tsx     # 文字叠加编辑器
│   │   │   └── ui/                   # shadcn/ui 基础组件
│   │   ├── lib/
│   │   │   ├── api.ts                # API 客户端 (所有后端接口)
│   │   │   ├── store.ts              # 图片优化 Zustand store
│   │   │   ├── dance-store.ts        # 跳舞视频 Zustand store
│   │   │   ├── toast.ts              # 消息提示
│   │   │   └── utils.ts              # 工具函数
│   │   └── types/
│   │       ├── index.ts              # 核心类型定义
│   │       └── api.ts                # API 响应类型
│   ├── package.json
│   ├── next.config.ts
│   └── tsconfig.json
├── docker-compose.yml                 # Docker 部署配置
├── .gitignore
└── README.md
```

---

## 快速开始

### 环境要求

- **Python 3.11+**
- **Node.js 20+**
- **NVIDIA GPU** (推荐，BiRefNet 去背景加速)

### 1. 克隆项目

```bash
git clone https://github.com/2EU55/ecom-image-optimizer.git
cd ecom-image-optimizer
```

### 2. 后端配置

```bash
cd backend
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
```

编辑 `backend/.env`：

```bash
# Gemini API (虚拟试穿 + 场景合成 + 文字模板)
GEMINI_API_KEY=your_gemini_api_key
GEMINI_BASE_URL=https://your-api-endpoint.com
GEMINI_MODEL=your_model_name

# Seedance 2.0 (跳舞视频生成)
# 注册 https://muapi.ai/ 获取 API Key
MUAPI_API_KEY=your_muapi_api_key
```

### 3. GPU 加速 (可选但推荐)

```bash
# 安装 PyTorch with CUDA (根据你的 GPU 和 CUDA 版本选择)
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu130

# BiRefNet 依赖
pip install transformers einops timm
```

### 4. 前端构建

```bash
cd frontend
npm install
npm run build    # 构建静态文件到 out/ 目录
```

### 5. 启动

```bash
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000
```

访问 **http://localhost:8000** 即可使用。

### 6. 公网部署 (可选)

使用 cpolar 隧道映射到公网：

```bash
cpolar http 8000
```

---

## API 端点

### 文件管理

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/upload` | 上传图片 |
| POST | `/api/remove-bg` | BiRefNet 去背景 |

### AI 图片生成 (Gemini)

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/try-on` | 虚拟试穿 |
| POST | `/api/jimeng/compose` | 场景合成 |
| POST | `/api/jimeng/white` | 白底图生成 |
| POST | `/api/jimeng/sku-white` | SKU 白底图 |
| POST | `/api/jimeng/hero-main` | 主图生成 |

### AI 文字模板

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/text-template/generate` | 生成自定义文字模板 |
| GET | `/api/text-template/list` | 获取 52 种预设模板 |
| POST | `/api/text-template/apply` | 应用模板到主图 |

### 跳舞视频 (Seedance 2.0)

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/dance/generate` | 提交跳舞视频生成任务 |
| GET | `/api/dance/status/{task_id}` | 查询任务状态 |
| GET | `/api/dance/templates` | 获取舞蹈模板列表 |
| GET | `/api/dance/music` | 获取配乐列表 |
| POST | `/api/dance/upload-template` | 上传自定义舞蹈模板 |
| POST | `/api/dance/upload-music` | 上传自定义配乐 |

### 系统

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/health` | 健康检查 |
| GET | `/api/metrics` | 性能指标 |

---

## 跳舞视频功能详解

### 工作流程

```
换装图片 (来自虚拟试穿或手动上传)
    │
    ├── 舞蹈模板视频 (.mp4, ≤15秒)
    ├── 配乐文件 (.mp3/.wav, 可选)
    ▼
Seedance 2.0 Omni-Reference API
    │
    ▼
AI 跳舞视频 (4-15秒, 720p/2K)
```

### 技术实现

- 使用开源库 [seedance-2-api](https://github.com/Anil-matcha/Seedance-2.0-API) (MIT) 封装 API 调用
- **Omni-Reference** 模式：同时传入图片 + 参考视频 + 音频，精确复制舞蹈动作
- 异步轮询：前端每 5 秒查询一次任务状态，视频生成通常需要 30-90 秒
- 支持自定义舞蹈模板和配乐上传

### 参数说明

| 参数 | 范围 | 默认值 | 说明 |
|------|------|--------|------|
| duration | 4-15 秒 | 10 | 视频时长 |
| aspect_ratio | 9:16 / 16:9 / 1:1 | 9:16 | 画面比例 |
| quality | basic / high | basic | 视频质量 (high = 2K) |

### 费用

- 标准质量: ~$0.081/秒 → 10 秒视频约 $0.81
- 高清质量: ~$0.10/秒 → 10 秒视频约 $1.00

---

## 性能数据

| 操作 | GPU (RTX 5090D) | CPU |
|------|-----------------|-----|
| BiRefNet 去背景 | 5 秒 | 15-30 秒 |
| Gemini 虚拟试穿 | 30-60 秒 | - |
| Gemini 场景合成 | 30-60 秒 | - |
| Gemini 文字模板 | 60-90 秒 | - |
| Seedance 跳舞视频 | 30-90 秒 | - |
| 单 SKU 完整流程 | 2-3 分钟 | - |

---

## 环境变量

| 变量 | 必需 | 说明 |
|------|------|------|
| `GEMINI_API_KEY` | 是 | Gemini API 密钥 (图片生成) |
| `GEMINI_BASE_URL` | 是 | Gemini API 端点 |
| `GEMINI_MODEL` | 是 | Gemini 模型名称 |
| `MUAPI_API_KEY` | 跳舞视频需要 | MuAPI 密钥 ([muapi.ai](https://muapi.ai/)) |
| `CORS_ORIGINS` | 否 | CORS 允许的源 (默认 `*`) |
| `DEBUG` | 否 | 调试模式 (显示详细错误) |

---

## Docker 部署

```bash
# 构建并启动
docker-compose up -d

# 访问
# 前端: http://localhost:3000
# 后端: http://localhost:8000
```

---

## 许可证

MIT License

## 致谢

- [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) - 高精度背景去除
- [Gemini API](https://ai.google.dev) - 多模态 AI 图片生成
- [seedance-2-api](https://github.com/Anil-matcha/Seedance-2.0-API) - Seedance 2.0 Python SDK
- [shadcn/ui](https://ui.shadcn.com) - UI 组件库
- [Next.js](https://nextjs.org) - React 框架
- [FastAPI](https://fastapi.tiangolo.com) - Python Web 框架
