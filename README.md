# 电商 SKU 图片优化工具

AI 驱动的电商服装图片批量处理工具。上传服装 SKU 图，自动生成模特上身图、场景主图、白底图。

## 核心功能

### 1. AI 虚拟试穿
- 上传服装 SKU 图 + 选择模特照片
- 基于 **Gemini API (Nano Banana Pro)** 生成模特上身效果
- 支持上装、下装、套装、家居服、裙子等品类
- 自动匹配男女模特
- 保持模特面部特征和服装细节

### 2. AI 场景合成
- 将试穿图合成到场景背景中
- 基于 **Gemini API** 生成自然场景图
- 保持模特姿态和服装细节
- 支持多背景批量生成
- 多种交互风格（站立、坐姿、行走等）

### 3. 白底图生成
- 基于 **BiRefNet** 高精度去背景（94% 边缘准确度）
- **GPU 加速**：RTX 5090D 5 秒完成（CPU: 15-30 秒）
- 自动生成纯白底商品图
- 适用于电商平台主图要求

### 4. AI 文字模板
- **52 种预设风格**（玫瑰金、极简、复古、霓虹等）
- 输入自定义文字，AI 生成透明文字图层
- 拖拽定位，自由调整位置和大小
- 自动透明背景，边缘清晰

### 5. 批量处理
- 支持多 SKU 并发处理（3 个并发）
- 自动队列管理，失败重试
- 实时进度显示
- 一键 ZIP 打包下载

## 技术架构

```
├── backend/          # FastAPI 后端
│   ├── routers/
│   │   ├── upload.py          # 文件上传
│   │   ├── remove_bg.py       # BiRefNet 去背景
│   │   ├── try_on.py          # Gemini 虚拟试穿
│   │   ├── jimeng.py          # Gemini 场景合成
│   │   ├── compose.py         # 图片合成
│   │   └── text_template.py   # AI 文字模板
│   ├── services/
│   │   ├── rembg_service.py   # BiRefNet 去背景服务
│   │   ├── gemini_service.py  # Gemini API 封装
│   │   └── jimeng_service.py  # 场景合成逻辑
│   └── outputs/               # 生成结果存储
├── frontend/         # Next.js 前端
│   └── src/
│       ├── components/
│       │   ├── GenerationPanel.tsx  # 生成控制面板
│       │   ├── ResultGallery.tsx    # 结果展示
│       │   └── BackgroundLibrary.tsx # 背景库
│       └── lib/
│           ├── api.ts         # API 客户端
│           └── store.ts       # Zustand 状态管理
```

## 环境要求

- **Python 3.11+**
- **Node.js 20+**
- **NVIDIA GPU**（推荐，RTX 5090D 完全支持）
  - PyTorch 2.11.0+cu130 支持 sm_120 架构
  - BiRefNet GPU 加速：5 秒去背景（CPU: 15-30 秒）
- **API 密钥**
  - Gemini API（虚拟试穿 + 场景合成 + 文字模板生成）

## 快速开始

### 本地开发

```bash
# 1. 后端
cd backend
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env，填入 Gemini API 密钥

# 启动后端
uvicorn main:app --reload --port 8000

# 2. 前端（新终端）
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

前端访问: http://localhost:3000  
后端 API: http://localhost:8000

### GPU 加速配置

```bash
# 安装 PyTorch 2.11.0 with CUDA 13.0（支持 RTX 5090D）
pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu130

# 安装 BiRefNet 依赖
pip install transformers einops timm
```

## 使用流程

1. **上传 SKU 图片** — 拖拽或点击上传服装原图
2. **选择模特** — 在左侧模特库上传并选择模特照片
3. **选择品类** — 上装/下装/套装/家居服/裙子
4. **选择背景** — 选择预设背景或上传自定义背景
5. **开始生成** — 点击"开始生成"，系统自动处理
   - 上传 SKU 图 → AI 试穿（Gemini）→ 场景合成（Gemini）→ 白底图（BiRefNet）
6. **添加文字**（可选）— 选择文字模板风格，输入文字，应用到主图
7. **下载结果** — 预览生成图片，一键 ZIP 下载

## 技术亮点

### Gemini API 多模态生成
- **虚拟试穿**：保持模特面部特征，精确还原服装细节
- **场景合成**：自然融合试穿图和背景，保持姿态和光影
- **文字模板**：52 种风格，AI 保持设计一致性
- **统一 API**：一个 API 完成所有 AI 生成任务

### BiRefNet 高精度去背景
- **边缘质量**：94% 头发准确度（vs rembg 81%）
- **透明物体**：78% 准确度（vs rembg 59%）
- **GPU 加速**：RTX 5090D 5 秒完成（CPU 15-30 秒）
- **开源协议**：MIT 许可，完全免费

### 性能优化
- **PyTorch 2.11.0+cu130**：完全支持 RTX 5090D (sm_120)
- **GPU 内存优化**：float32 精度，稳定运行
- **并发处理**：3 个 SKU 并发，提升吞吐量
- **缓存机制**：模型懒加载，首次慢后续快

## API 端点

### 文件上传
- `POST /api/upload` — 上传 SKU 图片或模特照片

### AI 生成（Gemini）
- `POST /api/try-on` — 虚拟试穿
- `POST /api/jimeng/compose` — 场景合成
- `POST /api/jimeng/white` — 生成白底图
- `POST /api/jimeng/sku-white` — SKU 白底图处理
- `POST /api/jimeng/hero-main` — 主图生成

### 文字模板
- `POST /api/text-template/generate` — 生成自定义文字模板
- `GET /api/text-template/list` — 获取预设模板列表（52 种）
- `POST /api/text-template/apply` — 应用模板到主图

### 背景去除
- `POST /api/remove-bg` — BiRefNet 去背景

## 配置说明

### 后端环境变量 (backend/.env)

```bash
# Gemini API（虚拟试穿 + 场景合成 + 文字模板生成）
GEMINI_API_KEY=your_gemini_api_key
GEMINI_BASE_URL=https://api.gemini.com
GEMINI_MODEL=gemini-pro-vision

# 或使用 Nano Banana Pro（兼容 Gemini API）
GEMINI_API_KEY=your_api_key
GEMINI_BASE_URL=https://new.apipudding.com
GEMINI_MODEL=[官逆C]Nano banana pro(大香蕉)
```

## 性能数据

| 操作 | GPU (RTX 5090D) | CPU |
|------|----------------|-----|
| BiRefNet 去背景 | 5 秒 | 15-30 秒 |
| Gemini 虚拟试穿 | 30-60 秒 | - |
| Gemini 场景合成 | 30-60 秒 | - |
| Gemini 文字模板生成 | 60-90 秒 | - |
| 单 SKU 完整流程 | 2-3 分钟 | - |

## 工作流程示意

```
SKU 图片 ──┐
           ├─→ Gemini 虚拟试穿 ──┐
模特照片 ──┘                      │
                                  ├─→ Gemini 场景合成 ──→ 主图
背景图片 ─────────────────────────┘
                                  │
                                  └─→ BiRefNet 去背景 ──→ 白底图
                                  │
文字模板 ─────────────────────────→ Gemini 文字生成 ──→ 文字图层
```

## 许可证

MIT License

## 贡献

欢迎提交 Issue 和 Pull Request！

## 致谢

- [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) - 高精度背景去除
- [Gemini API](https://ai.google.dev) - 多模态 AI 生成（虚拟试穿 + 场景合成 + 文字模板）
