# 自动化脚本改进计划

> 生成日期：2026-05-21
> 范围：`backend/jvlang/uploader/`、`backend/jvlang/login/`、`backend/jvlang/agent_rpc/`、`backend/jvlang/utils/browser.py`

---

## P0 — Critical（阻塞性缺陷）

### 1. `qianniu_uploader.py` — `detect_and_solve_captcha` 死代码

- **位置：** `qianniu_uploader.py` 约 162-199 行
- **问题：** `return False` 后面残留一段旧版手动验证码等候逻辑，引用已删除的 `is_full_page` 变量。如果执行到会抛出 `NameError`。
- **方案：** 删除 `return False` 之后到函数末尾之间的所有残留代码。

---

## P1 — High（功能缺口）

### 2. `check_and_relogin` 缺失 — 3 个上传器

| 文件 | 现状 | 影响 |
|---|---|---|
| `uploader/xiaohongshu_uploader.py` | 无 `check_and_relogin` | 登录过期后继续上架，Shadow DOM 操作全部失败 |
| `uploader/WX.py` | 无 `check_and_relogin`，也无 `process_single_item` | 微信上架完全不可用 |
| `uploader/xhs_note_publisher.py` | 无 `check_and_relogin` | 同上 |

- **方案：** 参照 `doudian_uploader.py:30` 的模板，为每个缺失文件添加 `check_and_relogin(page, context)` 和 `is_page_closed(page)`：
  ```python
  async def check_and_relogin(page, context):
      current_url = page.url
      if "login" in current_url or "passport" in current_url:
          from jvlang.login.xxx_login import login_interactive
          return await login_interactive(page, context, STATE_FILE)
      return True
  ```

### 3. `login_interactive` 缺失 — 4 个登录模块

| 文件 | 影响 |
|---|---|
| `login/taobao_login.py` | 淘宝上架时登录失效无法重登 |
| `login/e3e3_login.py` | 3e3e 上架时同上 |
| `login/xiaohongshu_login.py` | 小红书上架时同上 |
| `login/xhs_note_login.py` | 小红书笔记发布时同上 |

- **方案：** 参照 `doudian_login.py:75` 的模板，添加 `login_interactive(page, context, state_file)` 函数：
  ```python
  async def login_interactive(page, context, state_file):
      await page.wait_for_selector("...admin元素...", timeout=120000)
      await asyncio.sleep(3)
      await context.storage_state(path=state_file)
      return True
  ```

### 4. 5 个登录模块未使用 `launch_browser()`

| 文件 | 当前方式 | 问题 |
|---|---|---|
| `login/qianniu_login.py` | `p.chromium.launch()` | cookie 不经过 BrowserSession 持久化 profile |
| `login/doudian_login.py` | `p.chromium.launch()` | 同上 |
| `login/xiaohongshu_login.py` | `p.chromium.launch()` | 同上 |
| `login/pinduoduo_login.py` | `p.chromium.launch()` | 同上 |
| `login/xhs_note_login.py` | `p.chromium.launch()` | 同上 |

- **方案：** 将 5 个模块改为：
  ```python
  from jvlang.utils.browser import launch_browser
  browser = await launch_browser(p, channel=BROWSER_CHANNEL)
  ```

---

## P2 — Medium（代码质量 / 可维护性）

### 5. 裸 `except:` 吞掉 Ctrl+C

| 文件 | 数量 | 典型位置 |
|---|---|---|
| `uploader/doudian_uploader.py` | 8 处 | `is_page_closed`、图片上传、各步骤异常处理 |
| `uploader/xiaohongshu_uploader.py` | 7 处 | 同上 |
| `uploader/WX.py` | 1 处 | 弹窗处理 |
| `uploader/qianniu_uploader.py` | 4 处 | `is_page_closed` 等 |

- **方案：** 全局替换 `except:` → `except Exception:`（不吞 `KeyboardInterrupt`、`SystemExit`）。

### 6. `xiaohongshu_uploader.py` 硬编码绝对位置 XPath

| 行号 | 选择器 |
|---|---|
| 166 | `//*[@id="anchor-cell-itemName"]/div[2]/div[1]//input` |
| 186 | `//*[@id="anchor-cell-itemDelivery"]/div[2]/div[3]/div/div[2]/div` |
| 613 | `//*[@id="sku-batch-setting"]/div[2]/div[2]/div/div/div[1]/input` |
| 617 | `//*[@id="sku-batch-setting"]/div[2]/div[3]/div/div/div[1]/input` |
| 621 | `//*[@id="sku-batch-setting"]/div[2]/div[4]/div/div/div[1]/input` |

- **方案：** 改用语义选择器（`placeholder`、`aria-label`、文本标签），参照千牛 `_find_attr_container` 的多策略模式。

### 7. `check_and_relogin` 仅靠 URL 检测，漏掉弹窗式登录

- **位置：** `doudian_uploader.py:33`、`qianniu_uploader.py:33`
- **问题：** 只检查 `"login" in current_url`，如果登录过期后页面 AJAX 弹出一个登录弹窗（URL 不变），检测不到。
- **方案：** 加元素级检测，参考 `shipinhao_uploader.py` 的 `_ADMIN_PAGE_INDICATORS` 模式。

---

## 执行建议

| 顺序 | 事项 | 预计时间 |
|---|---|---|
| 1 | P0：#1 删除 qianniu 死代码 | 2 分钟 |
| 2 | P1：#2 补 3 个 `check_and_relogin` | 20 分钟 |
| 3 | P1：#3 补 4 个 `login_interactive` | 15 分钟 |
| 4 | P1：#4 5 个登录模块改为 `launch_browser()` | 15 分钟 |
| 5 | P2：#5 `except:` → `except Exception:` | 10 分钟 |
| 6 | P2：#6 小红书 XPath 语义化 | 30 分钟 |
| 7 | P2：#7 登录检测加元素级兜底 | 10 分钟 |
