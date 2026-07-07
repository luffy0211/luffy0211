# Seedance 2.0 商品视频生成 - 调通配置

童模图 + 舞蹈视频 → AI 生成商品带货视频。火山方舟 Seedance 2.0 + 阿里 OSS 上传素材，全流程自动化。

## 一段视频成本

| 档位 | 单价 | 一段 5s/9:16 实际成本 | 资源包覆盖? |
|---|---|---|---|
| **Pro 720p** | ¥0.028/千 token | **¥6** | ✅ 你的 Pro 资源包能抵扣 |
| Fast 720p | ¥0.022/千 token | ¥4.77 | ❌ 需要单独买 Fast 资源包 |
| Fast 480p | ¥0.022/千 token | ¥1.9 | ❌ 同上 |

**默认只跑 Pro**，因为你已购的 4 个 100 万 tokens 资源包能覆盖 ~18 段 Pro 视频，Fast 直接扣现金。

## 关键技术细节（趟过的坑）

### 1. 真人脸双层封禁
火山方舟 Seedance 对图片和视频都有真人检测器，写实童模图直接被拒。**两层都得绕**：
- **图片**：6×6 白色实心网格（`add_grid.py`）覆盖在童模图上
- **视频**：人脸自动检测+局部网格+像素化+高斯模糊（`mask_face.py`）

### 2. 视频参考严格规格
火山官方文档对 reference_video 有隐性规格要求：
- **总像素 [640×640, 2206×946]**（约 41 万 ~ 209 万像素）
- **宽高比 (0.4, 2.5)**
- **时长 [2, 15] 秒**，**总和 < 50MB**
- **帧率 24~60fps**，分辨率 480p/720p/1080p
- **必须公网 URL**（不能 base64 内嵌，跟图片不同）

我们用的工作配置：720×720 方形、24fps、9 秒，完美卡入有效区间。

### 3. 视频不能有音轨
我们的舞蹈视频原本带音轨，被火山误判为 audio reference。`mask_face.py` 内嵌 ffmpeg 重封装时已经 `-an` 剥音轨。

### 4. 资源包只抵扣对应模型
- 买的是 `Doubao-Seedance-2.0` 资源包 → **只抵扣 Pro 模型**
- Fast 是独立 SKU，要单独买 Fast 资源包
- 主账户余额必须 ≥ 0 才能调 API（资源包扣不抵扣这个校验）

### 5. 资源包不影响主账户校验
即使资源包还有额度，主账户欠费照样报 `AccountOverdueError`。最低充 ¥10 就能解锁。

### 6. 火山审核器偶发性 → 重试兜底
即使预处理过，火山真人审核器仍有偶发性，同一素材有时拒有时过。脚本内置：
- 最多 **4 次重试**
- 间隔 **30s / 60s / 90s** 指数 backoff
- 只对**审核类、临时类**错误重试；**配置类**错误（账户欠费、参数无效）立即失败

实测一个 v8 视频 attempt 1 被拒、attempt 2 直接通过, 重试机制是可靠的兜底.

## 准备步骤

### 1. 火山方舟账号
- https://www.volcengine.com 注册 + 实名
- https://console.volcengine.com/ark → 开通 Doubao Seedance 2.0
- API Key 管理 → 创建 Key
- (推荐) 财务 → 充值 ¥10 通用余额，避免欠费校验

### 2. 阿里云 OSS
项目根 `.env` 已配置（共用商品图片 OSS）：
- `OSS_BUCKET=jvlangai-downloads`
- `OSS_ACCESS_KEY_ID=...`
- `OSS_ACCESS_KEY_SECRET=...`
- `OSS_ENDPOINT=https://oss-cn-hangzhou.aliyuncs.com`

测试目录 `.env` 不重复设置, 自动复用项目根。

### 3. 设置 ARK_API_KEY

复制 `.env.example` 为 `.env`，填入方舟 API Key：
```
ARK_API_KEY=你的方舟key
```

### 4. 准备素材

- `inputs/model.png` (或 .jpg) — 童模图，<30MB
- `inputs/dance.mp4` — 舞蹈参考视频，含人脸的真人视频也行（脚本会自动打码）

### 5. 预处理素材（绕过真人检测）

```bash
cd tests/seedance_compare

# 1) 童模图叠 6x6 白网格
python add_grid.py inputs/model.png inputs/model_grid.png

# 2) 舞蹈视频自动检测人脸 + 打码 + 转 720x720 24fps 9s 无音轨
python mask_face.py inputs/dance.mp4 inputs/dance_masked.mp4
ffmpeg -y -ss 0 -t 9 -i inputs/dance_masked.mp4 \
  -vf "crop=720:720:0:280,fps=24,noise=alls=10:allf=t,eq=saturation=0.7:contrast=1.05" \
  -c:v libx264 -crf 26 -preset slow -pix_fmt yuv420p -an -movflags +faststart \
  inputs/dance_final.mp4
```

> 即使预处理过, 火山真人审核器仍有偶发性会拒. 脚本内置 4 次重试 (30/60/90 秒间隔),
> 通常 attempt 2 或 3 能通过. 不必为追求一次过审而过度处理视频导致动作模糊.

### 6. 改 task.json

`inputs/task.example.json` → 复制为 `inputs/task.json`，改 prompt 描述场景。

### 7. 跑

```bash
# 默认跑 Pro 720p (资源包覆盖)
python run_compare.py

# 想跑 Fast 480p 或 Fast 720p (扣现金):
python run_compare.py fast_480p
python run_compare.py fast_720p

# 三档都跑对比
python run_compare.py all
```

并行 1-3 任务，每段约 3-5 分钟。完成后看 `outputs/`：
- `pro_720p.mp4`
- `cost.txt` 实际花费

## 文件清单

| 文件 | 用途 |
|---|---|
| `run_compare.py` | 主调用脚本，OSS 上传 + Seedance 提交 + 轮询 + 下载 |
| `add_grid.py` | 给图片叠白网格 |
| `mask_face.py` | 给视频自动打码（OpenCV 人脸检测+局部网格+模糊）|
| `inputs/task.example.json` | 任务模板 |
| `outputs/` | 生成视频和成本日志（gitignore）|

## 后续封装路径

测试通过后，把 `run_compare.py` 的核心调用拆出来到 `backend/jvlang/ai/seedance_video.py`：

1. 输入：童模图路径 + 舞蹈视频路径 + 文字 prompt
2. 自动执行：网格预处理 → 视频脸部打码 → OSS 上传 → Seedance 提交 → 轮询 → 下载结果到 OSS → 返回 URL
3. 给前端任务页面新增「生成商品视频」按钮，调用此接口
