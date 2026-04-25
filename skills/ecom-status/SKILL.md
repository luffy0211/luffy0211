---
name: ecom-status
description: |
  查看 ecom-image-optimizer 系统运行状态、GPU 信息、API 配置和性能指标。
  触发词: "状态" / "status" / "健康检查" / "health" / "指标" / "metrics" / "dashboard"
metadata:
  openclaw:
    emoji: "📊"
---

# 系统状态仪表板

## 概述
一键查看系统全部运行状态，包括：
- 后端服务健康状态
- GPU 使用情况
- API 密钥配置
- 各操作性能指标（成功率、平均耗时）
- 磁盘使用（uploads/outputs 目录）

## 执行
```bash
node scripts/status.js
```

## 输出示例
```
═══ ecom-image-optimizer 状态 ═══
🖥️  后端: ✅ 运行中 (uptime: 120min)
🎮 GPU: NVIDIA RTX 5090D (2.1/32.0 GB)
🔑 API: 图像(gpt-image-2) ✅ | Seedance ✅ | 飞书 ✅
📊 指标:
   try-on: 15次, 成功率93%, 平均45s
   compose: 12次, 成功率100%, 平均38s
   remove-bg: 20次, 成功率100%, 平均5s
💾 磁盘: uploads 23MB | outputs 156MB
```
