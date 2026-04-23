---
name: ecom-image
description: |
  电商 SKU 图片和跳舞视频生成的监控与控制。
  当用户提到以下内容时触发：
  - "图片状态" / "视频状态" / "指标" / "metrics"
  - "试穿" / "虚拟试穿"
  - "场景图" / "白底图" / "主图"
  - "跳舞" / "跳舞视频" / "生成视频"
  - "舞蹈模板" / "配乐"
  - "图片健康" / "系统状态"
metadata:
  openclaw:
    emoji: "🎨"
---

# 电商图片/视频 AI 生成控制

## 概述
通过飞书对话控制 ecom-image-optimizer 系统，
执行虚拟试穿、场景图生成、白底图生成、主图生成、跳舞视频生成等操作，
并监控系统运行状态。

## 后端地址
默认: http://localhost:8000

## 可用指令

### 查询类
- **图片状态** / **系统状态** → GET /api/health (查看系统运行状态、GPU、API配置)
- **指标** / **metrics** → GET /api/metrics (查看各操作的成功率、平均耗时)
- **舞蹈模板** → GET /api/dance/templates (列出可用的舞蹈模板)
- **配乐列表** → GET /api/dance/music (列出可用的配乐)
- **视频进度 {task_id}** → GET /api/dance/status/{task_id} (查询视频生成进度)

### 生成类
- **试穿 {模特图URL} {衣服图URL}** → POST /api/try-on
- **场景图 {试穿图URL} {背景URL}** → POST /api/jimeng/compose
- **白底图 {试穿图URL}** → POST /api/jimeng/white
- **SKU白底 {图片URL}** → POST /api/jimeng/sku-white
- **抠图 {图片URL}** → POST /api/jimeng/rembg
- **主图 {场景图URL1} {场景图URL2} ...** → POST /api/jimeng/hero-main
- **跳舞 {图片URL} {模板ID}** → POST /api/dance/generate

## 参数格式

### 试穿
```json
{"model_image_url": "...", "garment_image_url": "...", "category": "tops"}
```

### 场景图
```json
{"tryon_image_url": "...", "ref_image_url": "...", "clothing_desc": "粉色连衣裙"}
```

### 跳舞视频
```json
{
  "image_url": "...",
  "dance_template_id": "hip_hop",
  "duration": 10,
  "aspect_ratio": "9:16",
  "quality": "basic"
}
```

## 错误处理
- 如果后端返回错误，将错误信息直接反馈给用户
- 注意部分接口返回 200 但 body 中包含 error 字段，需要检查

## 通知
系统已配置飞书 Webhook 通知，以下事件会自动推送：
- 虚拟试穿完成
- 主图批量生成完成
- 跳舞视频完成/失败
- Gemini API 调用失败（重试耗尽）
- 操作失败率超过 30%
- 后端未捕获异常
