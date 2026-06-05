# 四端同步 Review 分支风险说明 - 2026-06-05

## 复核结论

2026-06-05 同事已追加提交：

```text
bf4c83a fix(pinduoduo): avoid false important attr blocks
```

复核结果：

- 上轮标记的拼多多重要属性误阻断高风险点已修复。
- 新增 `backend/jvlang/tests/test_pinduoduo_uploader.py` 覆盖关键分支。
- 本地已快进到 `bf4c83a` 并重新验证通过。
- 当前可以进入合入前最终检查；如果准备上线，仍建议先跑一次真实拼多多提交流。

## 原始结论

当前已同步并切到本地分支：

```text
review/four-end-sync-20260602
tracking: origin/review/four-end-sync-20260602
latest: bf4c83a fix(pinduoduo): avoid false important attr blocks
```

基础验证已经通过。最初不建议直接合入 `main`，原因是 review 分支里有一个拼多多 uploader 高风险回归点，位置在同事负责区域。该问题已由 `bf4c83a` 修复，见下方复核记录。

## 已完成验证

已通过：

```powershell
python -m py_compile `
  backend\jvlang\agent_rpc\rpc_shipinhao_monitor.py `
  backend\jvlang\agent_rpc\rpc_upload_batch.py `
  backend\jvlang\routers\platform_monitor.py `
  backend\jvlang\services\sales_monitor.py `
  backend\jvlang\uploader\pinduoduo_uploader.py `
  backend\jvlang\tests\test_pinduoduo_uploader.py `
  backend\jvlang\tests\test_platform_monitor_api.py
```

```powershell
python -m pytest backend\jvlang\tests\test_pinduoduo_uploader.py backend\jvlang\tests\test_platform_monitor_api.py -q
```

结果：

```text
16 passed
```

前端构建已通过：

```powershell
cd frontend
npm run build
```

提交前保护检查已通过：

```powershell
.\scripts\check-secrets.ps1
```

结果：

```text
[ok] no protected files or obvious secrets found
```

## 高风险问题复核

### 拼多多重要属性检测可能误阻断提交

状态：

```text
已修复
```

修复提交：

```text
bf4c83a fix(pinduoduo): avoid false important attr blocks
```

文件：

```text
backend/jvlang/uploader/pinduoduo_uploader.py
```

相关位置：

```text
_get_pdd_important_attr_states
_ensure_pdd_important_attrs_filled
process_single_item
```

原风险：

- 新逻辑只扫描 `[data-testid="beast-core-form-item"]`。
- 旧逻辑兼容过 `Form_itemLabelContent` / `Form_item` 这类 class 结构。
- 如果拼多多页面没有 `data-testid`，或者当前类目本来没有标记为“重要”的属性，新逻辑可能把“没检测到重要属性”当成失败。
- 后续 `process_single_item` 会因此阻断提交，导致本来可以上架的商品失败。

已确认修复点：

- `_get_pdd_important_attr_states` 已恢复 `[class*="Form_item"]` / `[class*="form_item"]` 兼容。
- `fill_pdd_important_attributes_fallback` 已区分两个状态：
  - 没有检测到重要属性：记录日志并继续提交。
  - 检测到重要属性但仍为空：阻断提交。
- 新增测试覆盖：
  - 无重要属性时允许继续。
  - 重要属性仍为空时阻断。
  - 填写后重要属性清空时允许继续。

## 其他风险

### 分类校验变宽

文件：

```text
backend/jvlang/uploader/pinduoduo_uploader.py
```

风险：

- 分类校验从更具体的童装/套装方向，放宽到只校验童装顶级类目。
- 如果 AI 或平台推荐到童装下其他叶子类目，后续固定的套装尺码、颜色、属性流程可能不匹配。

建议：

- 合入前让同事确认这是有意放宽。
- 如不是有意放宽，应恢复对目标叶子类目或套装关键词的约束。

### 商品 ID 提取不完整

文件：

```text
backend/jvlang/uploader/pinduoduo_uploader.py
backend/jvlang/agent_rpc/rpc_upload_batch.py
```

风险：

- uploader 本地 `extract_pdd_goods_id_from_url` 只识别 `goods_id` / `goodsId`。
- RPC 侧 helper 已支持 `product_id` / `spu_id` / 路径式 ID。
- 如果提交后页面 URL 使用这些形态，本地会漏掉已存在的商品 ID，退回列表页扫描；列表同步慢时可能把真实成功上架标成“未能确认商品ID”。

建议：

- 复用 RPC 侧 helper，或把本地 helper 补齐到同一套 URL 解析规则。

### 主图上传 fallback 可能重复上传

文件：

```text
backend/jvlang/uploader/pinduoduo_uploader.py
```

风险：

- 点击式分批上传时，如果第一批成功、尾批失败，外层会再用 input 方式上传整组图片。
- 如果拼多多控件是追加语义，可能导致主图重复或顺序错乱。

建议：

- fallback 前确认已上传图片状态。
- 如果无法清空控件，应只重试失败批次，避免整组重传。

## 给同事的复核消息

```text
我这边已经同步你新提交的 bf4c83a，并重新跑了验证：

- Python 编译通过
- test_pinduoduo_uploader + test_platform_monitor_api 共 16 个测试全过
- 前端 npm run build 通过
- check-secrets 通过

上轮提到的拼多多重要属性误阻断风险已经修到位：

- 已恢复 Form_item / form_item class 兼容
- 没检测到重要属性时会继续提交
- 检测到重要属性但为空时仍会阻断
- 新增测试覆盖了这几个分支

我这边认为可以进入合入前最终检查。上线前建议再跑一次真实拼多多提交流，确认页面 DOM 和测试 mock 一致。
```

## 合入判断

当前建议：

```text
可以进入合入前最终检查。
```

合入前建议满足：

- 拼多多真实提交流至少跑过一次，或明确接受该风险。
- 如要上线，还需要跑部署前完整发布检查。
