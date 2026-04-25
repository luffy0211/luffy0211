---
name: ecom-debug
description: |
  诊断 ecom-image-optimizer 常见问题：上传失败、CORS 错误、GPU 异常、API 超时等。
  触发词: "诊断" / "debug" / "排查" / "上传失败" / "CORS" / "报错"
metadata:
  openclaw:
    emoji: "🔍"
---

# 问题诊断工具

## 概述
自动检测并诊断常见问题，给出修复建议。

## 执行
```bash
node scripts/debug.js [all|upload|cors|gpu|api]
```

## 检测项目

### upload (上传问题)
- 后端 `/api/upload` 是否可达
- uploads 目录权限
- 文件大小限制检测

### cors (CORS 问题)
- CORS_ORIGINS 环境变量配置
- 正式域名是否在允许列表中
- 请求头检测

### gpu (GPU 问题)
- CUDA 是否可用
- GPU 显存使用
- PyTorch 版本匹配

### api (API 连通性)
- 图像生成 API 连通性测试
- Seedance API 连通性测试
- 飞书 Webhook 测试
