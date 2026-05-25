# 下一个 Claude Code 会话 — 交接文档

## 目标

在 5090D (32GB) 上搭建 ComfyUI + Wan2.2 视频生成环境，实现：
**GPT Image 2 生成的童模成片 + 参考跳舞视频 → 动作迁移 → 童模跳舞展示视频**

---

## 当前状态

### 已完成

| 项目 | 状态 | 位置 |
|------|------|------|
| ComfyUI v3 (秋叶整合包) | ✅ 运行中, localhost:8188 | `D:\ComfyUI\ComfyUI-aki-v3\` |
| Python 3.13.11, PyTorch 2.9.1+cu130 | ✅ | `D:\ComfyUI\ComfyUI-aki-v3\python\` |
| 5090D 32GB 已识别 | ✅ | NVFP4 后端可用 |
| VAE 模型 (243MB) | ✅ | `models\vae\wan_2.1_vae.safetensors` |
| Text Encoder (6.3GB) | ✅ | `models\text_encoders\umt5_xxl_fp8_e4m3fn_scaled.safetensors` |
| Wan2.2 Animate GGUF Q4 (11.8GB) | ✅ | `models\diffusion_models\Wan2_2_Animate_14B_Q4_K_M.gguf` |

### 已有插件
`ComfyUI-WanVideoWrapper`, `ComfyUI-WanAnimatePreprocess`, `ComfyUI-GGUF`, `ComfyUI-VideoHelperSuite`, `ComfyUI-BodyRatioMapper`, `ComfyUI-SAM2`, `comfyui_controlnet_aux`, `ComfyUI-Impact-Pack`, `ComfyUI-KJNodes`

### 测试文件
- 图片: `D:\ComfyUI\comfyui_test_input\test_image.jpg`
- 视频: `D:\ComfyUI\comfyui_test_input\test_video.mp4`

---

## 缺失: 1 个关键节点包 Apt_Preset

ComfyUI 因为缺 `ComfyUI-Apt_Preset` 包，工作流报三个节点找不到：
- `DrawMaskOnImage`
- `BlockifyMask`  
- `WanVideoAnimateEmbeds`

**解决方法（用户操作）：**
打开 `http://localhost:8188` → 顶部 **Manager** → **Install Custom Nodes** → 搜索 `Apt_Preset` → 点安装 → 重启 ComfyUI。

如果网页装不了，手动装：
```bash
cd D:\ComfyUI\ComfyUI-aki-v3\ComfyUI\custom_nodes
# 从 v2 包复制过来（已确认真实可用）
cp -r "D:\ComfyUI\ComfyUI- V1.7+V2.7+V3(1).7\ComfyUI-aki-v2\ComfyUI\custom_nodes\ComfyUI-Apt_Preset.disabled" ComfyUI-Apt_Preset
# 恢复原版 C_AD.py（之前被 patch 过）
# 然后手动启动: D:\ComfyUI\ComfyUI-aki-v3\python\python.exe D:\ComfyUI\ComfyUI-aki-v3\ComfyUI\main.py --port 8188
```

验证安装成功（用 API 检查）：
```python
import urllib.request, json
data = json.loads(urllib.request.urlopen('http://localhost:8188/object_info').read())
for name in ['DrawMaskOnImage', 'WanVideoAnimateEmbeds', 'BlockifyMask']:
    print(f'{name}: {"OK" if name in data else "MISSING"}')
```

---

## 装好后下一步: 加载并跑通工作流

### 1. 在浏览器加载工作流
打开 `http://localhost:8188`，左边工作流面板点 `WanAnimate_native_example_01.json`
（路径: `D:\ComfyUI\ComfyUI-aki-v3\ComfyUI\custom_nodes\ComfyUI-WanAnimatePreprocess\example_workflows\WanAnimate_native_example_01.json`）

### 2. 设置参数
- `LoadImage` 节点 → 选 `test_image.jpg`
- `VHS_LoadVideo` 节点 → 选 `test_video.mp4`
- `DiffusionModelLoaderKJ` 节点 → 选 `Wan2_2_Animate_14B_Q4_K_M.gguf`

### 3. Move Mode 配置
- 确认模式选的是 **Animation** (不是 Replacement)
- 分辨率: 480p 先测 (320×480 或 480×640)
- 帧数: 81 帧 (约 5 秒 @16fps)
- Steps: 20
- CFG: 5

### 4. 点运行，等 5-10 分钟

---

## 重要提醒

1. **ComfyUI 启动命令**:
   ```bash
   D:\ComfyUI\ComfyUI-aki-v3\python\python.exe D:\ComfyUI\ComfyUI-aki-v3\ComfyUI\main.py --port 8188
   ```

2. **不要用 v2 版本** — v2 的 ComfyUI 太旧 (0.3.49)，和最新的 WanVideoWrapper 不兼容

3. **Animate 模型 ≠ I2V 模型** — 不要混淆。Animate GGUF 是动作迁移用的，I2V FP8 是图生视频用的

4. **GGUF Q4 画质有损失** — 如果第一条效果不好，考虑切 FP8 版 Animate 模型
   - `https://hf-mirror.com/Kijai/WanVideo_comfy_GGUF/resolve/main/Wan22Animate/Wan2_2_Animate_14B_Q8_0.gguf` (更大更好)
   - 或原始 `https://hf-mirror.com/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_animate_14B_bf16.safetensors` (BF16, ~28GB, 可能 OOM)

5. **跳舞动作快是硬挑战** — Move Mode 对慢速走秀效果好，快速跳舞可能肢体扭曲。如果效果不好：
   - 试试降 motion_scale 到 0.3-0.4
   - 换慢一点的参考视频
   - 考虑用云端 Kling 3.0 / Seedance 2.0 API 补强

6. **ffmpeg 没装** — 视频输出节点可能报错。安装: `winget install ffmpeg` 然后重启 ComfyUI
