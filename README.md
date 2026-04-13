# 电商 SKU 图片优化工具

AI 驱动的电商商品图片批量处理工具。上传 SKU 商品图，自动生成白底图、模特上身图、场景主图。

## 功能

- **去背景** — 基于 BiRefNet 高精度抠图（94% 边缘准确度），GPU 加速 5 秒完成
- **AI 文字模板** — 52 种预设风格，AI 生成自定义文字图层，自动透明背景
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
- NVIDIA GPU（推荐，RTX 5090D 完全支持）
  - PyTorch 2.11.0+cu130 支持 sm_120 架构
  - BiRefNet GPU 加速：5 秒去背景（CPU: 15-30 秒）
- Kling API 密钥（虚拟试穿功能）
- Gemini API 密钥（AI 文字模板生成）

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
4. **添加文字模板**（可选）— 选择 52 种预设风格，输入自定义文字，AI 生成透明文字图层
5. **开始生成** — 点击"开始生成"按钮，系统自动处理
6. **下载结果** — 预览生成图片，一键 ZIP 下载

## 技术亮点

### BiRefNet 高精度去背景
- **边缘质量**：94% 头发准确度（vs rembg 81%）
- **透明物体**：78% 准确度（vs rembg 59%）
- **GPU 加速**：RTX 5090D 5 秒完成（CPU 15-30 秒）
- **开源协议**：MIT 许可，完全免费

### AI 文字模板生成
- **52 种预设风格**：玫瑰金、极简、复古、霓虹等
- **AI 驱动**：Gemini API 保持风格一致性
- **自动透明背景**：BiRefNet 处理，边缘清晰
- **拖拽定位**：实时预览，自由调整位置和大小

### 性能优化
- **PyTorch 2.11.0+cu130**：完全支持 RTX 5090D (sm_120)
- **GPU 内存优化**：float32 精度，稳定运行
- **并发处理**：支持多任务队列
- **缓存机制**：模型懒加载，首次慢后续快

## API 端点

### 文字模板
- `POST /api/text-template/generate` — 生成自定义文字模板
- `GET /api/text-template/list` — 获取预设模板列表
- `POST /api/text-template/apply` — 应用模板到主图

### 图片处理
- `POST /api/upload` — 上传 SKU 图片
- `POST /api/remove-bg` — 去除背景
- `POST /api/try-on` — 虚拟试穿
- `POST /api/generate-bg` — AI 生成背景
- `POST /api/compose` — 图片合成

## 配置说明

### 后端环境变量 (backend/.env)
```bash
# Kling API（虚拟试穿）
KLING_ACCESS_KEY=your_kling_key
KLING_SECRET_KEY=your_kling_secret

# Gemini API（AI 文字生成）
GEMINI_API_KEY=your_gemini_key
GEMINI_BASE_URL=https://api.gemini.com
GEMINI_MODEL=gemini-pro-vision

# 即梦 API（AI 背景生成）
JIMENG_API_KEY=your_jimeng_key
```

### GPU 加速配置
```bash
# 安装 PyTorch 2.11.0 with CUDA 13.0（支持 RTX 5090D）
pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu130

# 安装 BiRefNet 依赖
pip install transformers einops timm
```

## 许可证

MIT License

## 贡献

欢迎提交 Issue 和 Pull Request！

## 致谢

- [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) - 高精度背景去除
- [Kling API](https://klingai.com) - 虚拟试穿
- [Gemini API](https://ai.google.dev) - AI 文字生成

