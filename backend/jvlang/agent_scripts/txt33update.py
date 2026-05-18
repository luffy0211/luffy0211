"""
抖店上架改造版 — 固定尺码/价格/库存/联盟佣金
基于 doudian_uploader.py，修改以下：
- 尺码固定 80-150
- 价格固定 39
- 现货库存0 + 预售库存100
- 库存1=19, 库存2=29
- 开启联盟达人带货 + 佣金 15% + 限购10
"""
import asyncio
import json
import os
import sys
import re

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from playwright.async_api import async_playwright, Page
from jvlang.utils.browser import launch_browser, create_context, handle_popups
from jvlang.utils.excel import read_upload_data
from jvlang.utils.image import get_images_from_folder
from jvlang.utils.logger import setup_logger
from jvlang.config import (
    DOUDIAN_STATE_FILE, BROWSER_CHANNEL,
    DOUDIAN_UPLOAD_EXCEL, DOUDIAN_UPLOAD_COLUMNS,
    DOUDIAN_GOODS_URL, DOUDIAN_LOGIN_URL, DESKTOP_PATH,
)

logger = setup_logger("txt33update")

# ─── 导入原有辅助函数 ──────────────────────────────────────────────
from jvlang.uploader.doudian_uploader import (
    is_page_closed, check_and_relogin, upload_main_images,
    generate_title_ai, wait_category_ready, click_confirm_next,
    fill_title_manual, set_presale_mode, handle_size_template,
    fill_colors, upload_spec_images, fill_product_attributes,
    select_brand, dismiss_guide_overlay, fill_single_attribute,
    fill_material_composition, parse_materials, fill_age_range,
)


async def fill_sizes_fixed(page: Page):
    """填写固定尺码 80, 90, 100, 110, 120, 130, 140, 150"""
    if await is_page_closed(page):
        return False

    sizes = ["80", "90", "100", "110", "120", "130", "140", "150"]
    logger.info(f"准备填写固定尺码: {sizes}")

    for i, size in enumerate(sizes):
        if await is_page_closed(page):
            return False
        try:
            size_dropdown = page.locator('xpath=//div[@id="skuValue-尺码大小"]//input[contains(@class,"ecom-g-cascader-input-multiple")]').last
            await size_dropdown.wait_for(state="visible", timeout=5000)
            await size_dropdown.click()
            await page.wait_for_timeout(1000)

            create_type_btn = page.locator('xpath=(//span[contains(@class,"styles_newSKU")]//a[text()="创建类型"])[last()]').first
            await create_type_btn.wait_for(state="visible", timeout=5000)
            await create_type_btn.click()
            await page.wait_for_timeout(1000)

            await page.keyboard.type(size, delay=80)
            await page.keyboard.press('Enter')
            await page.wait_for_timeout(1000)

            try:
                confirm_btn = page.locator('xpath=//div[contains(@class,"styles_popupFooter")]//button[contains(.,"确定")]')
                if await confirm_btn.is_visible(timeout=2000):
                    await confirm_btn.click()
                    await page.wait_for_timeout(1000)
            except:
                pass

            logger.info(f"已填写尺码 {i+1}: {size}")
            await page.wait_for_timeout(1000)
        except Exception as e:
            logger.warning(f"填写尺码 {i+1} 失败: {e}")

    return True


async def batch_fill_price_stock_fixed(page: Page):
    """批量填写价格39+库存10，然后按颜色：第一个SKU=19，第二个SKU=29，其余不变"""
    if await is_page_closed(page):
        return False

    try:
        # 填写批量售价 39
        sale_price_input = page.locator(
            'xpath=//div[contains(@class,"styles_inputBox")]//input[@placeholder="价格"]'
        )
        if await sale_price_input.is_visible(timeout=5000):
            await sale_price_input.click()
            await sale_price_input.fill("39")
            logger.info("已填写批量售价: 39")

        # 填写批量现货库存 0
        spot_stock_input = page.locator(
            'xpath=//div[contains(@class,"styles_inputBox")]//input[@placeholder="现货库存"]'
        )
        if await spot_stock_input.count() > 0 and await spot_stock_input.is_visible(timeout=3000):
            await spot_stock_input.click()
            await spot_stock_input.fill("0")
            logger.info("已填写批量现货库存: 0")

        # 填写批量预售库存 100
        presale_stock_input = page.locator(
            'xpath=//div[contains(@class,"styles_inputBox")]//input[@placeholder="预售库存"]'
        )
        if await presale_stock_input.count() > 0 and await presale_stock_input.is_visible(timeout=3000):
            await presale_stock_input.click()
            await presale_stock_input.fill("100")
            logger.info("已填写批量预售库存: 100")

        # 点击批量设置按钮
        batch_set_btn = page.locator(
            'xpath=//button[contains(@class,"styles_setting__") and .//span[text()="批量设置"]]'
        ).first
        if await batch_set_btn.is_visible(timeout=5000):
            await batch_set_btn.click()
            logger.info("已点击批量设置，等待生效...")
            await page.wait_for_timeout(3000)
        else:
            logger.warning("批量设置按钮不可见，跳过")

        # 按颜色分组修改价格：每色第1个→19，第2个→29
        # 找到所有颜色分组（通过 ecom-g-table-row-extra 中的 rowspan 单元格）
        color_groups = page.locator(
            'xpath=//tr[contains(@class,"ecom-g-table-row-extra")]/td[@rowspan]'
        )
        group_count = await color_groups.count()
        logger.info(f"找到 {group_count} 个颜色分组")

        # 所有 SKU 价格输入框
        price_inputs = page.locator(
            'xpath=//td[contains(@class,"attr-column-field_price")]//input[contains(@class,"ecom-g-input-number-input")]'
        )
        total_inputs = await price_inputs.count()
        logger.info(f"共 {total_inputs} 个 SKU 价格输入框")

        price_idx = 0
        for gi in range(group_count):
            rs = int(await color_groups.nth(gi).get_attribute("rowspan") or 1)
            color_name = ""
            try:
                name_el = color_groups.nth(gi).locator('xpath=.//div[contains(@class,"styles_specName")]')
                if await name_el.count() > 0:
                    color_name = (await name_el.first.text_content() or "").strip()
            except Exception:
                pass
            if rs >= 1 and price_idx < total_inputs:
                await price_inputs.nth(price_idx).click()
                await price_inputs.nth(price_idx).fill("19")
                logger.info(f"  {color_name} 第1个 → 19")
            if rs >= 2 and price_idx + 1 < total_inputs:
                await price_inputs.nth(price_idx + 1).click()
                await price_inputs.nth(price_idx + 1).fill("29")
                logger.info(f"  {color_name} 第2个 → 29")
            price_idx += rs

        await page.wait_for_timeout(1000)
        return True
    except Exception as e:
        logger.error(f"批量填写失败: {e}")
        return False


async def setup_alliance(page: Page):
    """开启联盟达人带货 + 填写佣金 15% + 限购数 10"""
    if await is_page_closed(page):
        return False

    try:
        # 找到联盟达人带货开关并点击
        switch = page.locator('xpath=//button[contains(@dropdownclassname,"支持联盟达人带货") and @role="switch"]').first
        if await switch.is_visible(timeout=5000):
            is_checked = await switch.get_attribute("aria-checked")
            if is_checked != "true":
                await switch.click()
                logger.info("已开启联盟达人带货")
                await page.wait_for_timeout(1000)

        # 填写佣金比例 15
        commission_input = page.locator('xpath=//input[@id="commission_rate"]').first
        if await commission_input.is_visible(timeout=5000):
            await commission_input.click()
            await commission_input.fill("15")
            logger.info("已填写联盟佣金: 15%")

        # 清除限购数并填写 10
        limit_input = page.locator('xpath=//input[@id="buy_volume_limit"]').first
        if await limit_input.is_visible(timeout=5000):
            await limit_input.click()
            await limit_input.fill("")
            await limit_input.fill("10")
            logger.info("已填写限购数: 10")

        return True
    except Exception as e:
        logger.warning(f"联盟设置失败: {e}")
        return False


async def process_single_item(page: Page, item: dict, index: int):
    """处理单个商品（改造版）"""
    logger.info(f"\n{'='*60}")
    logger.info(f"--- 正在处理第 {index} 条商品 ---")

    image_path = item.get("image_path")
    title = item.get("title")
    color = item.get("color")
    color_image_paths = item.get("color_image_paths", "")

    logger.info(f"标题: {title}")

    if await is_page_closed(page):
        return False

    # 1. 上传主图
    image_files = get_images_from_folder(str(image_path)) if image_path else []
    if image_files:
        await upload_main_images(page, image_files)

        # 检查是否图片重复
        dup_el = page.locator(
            'xpath=//div[contains(@class,"styles_publishErrorText__")]//div[text()="图片重复"]'
        ).first
        if await dup_el.count() > 0 and await dup_el.is_visible(timeout=2000):
            logger.info("检测到图片重复，刷新页面后重新上传...")
            # 刷新页面
            await page.reload(wait_until="domcontentloaded")
            await page.wait_for_timeout(3000)

            # 逐张重新上传图片
            upload_btn = page.locator('xpath=(//label[contains(@class,"index-module_button__")])').first
            if await upload_btn.count() > 0 and await upload_btn.is_visible(timeout=3000):
                for fi, img_file in enumerate(image_files):
                    try:
                        async with page.expect_file_chooser(timeout=10000) as fc_info:
                            await upload_btn.click()
                        file_chooser = await fc_info.value
                        await file_chooser.set_files(img_file)
                        logger.info(f"已重新上传第 {fi+1}/{len(image_files)} 张主图")
                        await page.wait_for_timeout(1000)
                    except Exception as e:
                        logger.warning(f"第 {fi+1} 张上传失败: {e}")
                        continue
                await page.wait_for_timeout(2000)
            # 跳过中间步骤，直接点标题
            title_input = page.locator('xpath=//input[@id="pg-title-input"]').first
            if await title_input.is_visible(timeout=5000):
                await title_input.click()
                logger.info("已点击标题输入框")
                await page.wait_for_timeout(500)
    else:
        logger.warning("无主图可上传")

    # 2. 点击"立即使用"
    title_generated = await generate_title_ai(page)

    # 3. 等待加载
    try:
        more_btn = page.locator('xpath=//button[contains(@class,"ecom-g-btn-link") and .//span[text()="更多推荐"]]')
        await more_btn.wait_for(state="visible", timeout=15000)
        logger.info("已检测到'更多推荐'元素，页面加载正常")
    except:
        logger.warning("未检测到'更多推荐'元素，继续执行")
        current_url = page.url
        if "login" in current_url or "passport" in current_url:
            logger.error("页面跳转到登录页，需要重新登录")
            return None

    # 4. 点击下一步
    await click_confirm_next(page)

    # 5. 手动填写标题
    if not title_generated and title:
        await fill_title_manual(page, title)

    # 6. 设置预售
    await set_presale_mode(page, 15)

    # 7. 处理尺码信息模板
    await handle_size_template(page, "通用")

    # 8. 上传规格图
    if color_image_paths:
        spec_image_paths = [p.strip() for p in str(color_image_paths).split() if p.strip()]
        if spec_image_paths:
            all_spec_images = []
            for path in spec_image_paths:
                images = get_images_from_folder(path)
                all_spec_images.extend(images)
            if all_spec_images:
                await upload_spec_images(page, all_spec_images)

    # 9. 填写颜色
    if color:
        colors = [c.strip() for c in str(color).split() if c.strip()]
        await fill_colors(page, colors)

    # 10. 填写固定尺码 90-140
    await fill_sizes_fixed(page)

    # 11. 填写商品属性（从 raw_attributes 全部属性匹配填写，没有就跳过）
    await fill_product_attributes(page, item)  # 品牌 + 材质成分

    # 11b. 适用年龄固定选择四个年龄段
    age_text = item.get("attrs", {}).get("适用年龄", "")
    if age_text:
        await fill_age_range(page, age_text)
    else:
        # 没有采集到适用年龄也固定填写
        await fill_age_range(page, "3周岁以上 3周岁以下 6周岁以上 8周岁以上")

    # 遍历所有属性，逐个尝试填写下拉属性
    SKIP_ATTRS = {"颜色分类", "适用性别", "身高", "产地", "品牌", "货号", "材质成分", "类别", "适用年龄"}
    parsed_attrs = item.get("attrs", {})
    for attr_name, attr_value in parsed_attrs.items():
        if attr_name in SKIP_ATTRS:
            continue
        if not attr_value:
            continue
        try:
            await fill_single_attribute(page, attr_name, str(attr_value))
        except Exception:
            pass

    # 11c. 点击"从主图填入"（属性全部填写完后）
    try:
        fill_from_main_btn = page.locator('xpath=//button[span[text()="从主图填入"]]')
        if await fill_from_main_btn.is_visible(timeout=3000):
            await fill_from_main_btn.click()
            logger.info("已点击'从主图填入'")
            await page.wait_for_timeout(1500)
    except Exception as e:
        logger.warning(f"点击'从主图填入'失败: {e}")

    # 12. 批量填写（价格固定39，库存19/29）
    await batch_fill_price_stock_fixed(page)

    # 13. 联盟达人带货
    await setup_alliance(page)

    # 14. 提交前等待人工检查（5分钟，期间浏览器不关）
    logger.info("=== 请在浏览器中检查表单，5分钟后自动提交 ===")
    await page.wait_for_timeout(300000)

    # 15. 提交商品
    logger.info("提交商品...")
    submit_btn = page.locator('xpath=//button[contains(.,"提交") or contains(.,"发布")]').first
    if await submit_btn.count() > 0 and await submit_btn.is_visible(timeout=3000):
        await submit_btn.click()
        await page.wait_for_timeout(5000)
        logger.info("已点击提交")
    else:
        logger.warning("未找到提交按钮")

    logger.info(f"第 {index} 条处理完成")
    return True


def load_txt33_data(json_path: str) -> list[dict]:
    """从 txt33_products.json 读取采集数据，转换为上架格式"""
    if not os.path.exists(json_path):
        logger.error(f"未找到采集数据文件: {json_path}")
        return []

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    items = data.get("items", [])
    if not items:
        logger.error("采集数据为空")
        return []

    def _parse_attrs(raw):
        """解析所有属性为 {中文名: 值} 字典"""
        attrs = {}
        for text in raw:
            if "：" in text:
                k, v = text.split("：", 1)
                attrs[k.strip()] = v.strip()
        return attrs

    result = []
    for item in items:
        raw = item.get("raw_attributes", [])
        parsed = _parse_attrs(raw)
        main_paths = item.get("main_image_paths", [])
        sku_paths = item.get("sku_image_paths", [])

        # 主图目录
        image_path = os.path.dirname(main_paths[0]) if main_paths else ""

        # SKU 图目录（多个时用空格分隔）
        sku_dirs = set()
        for p in sku_paths:
            d = os.path.dirname(p)
            if d:
                sku_dirs.add(d)
        color_image_paths = " ".join(sorted(sku_dirs))

        result.append({
            "title": item.get("title", ""),
            "image_path": image_path,
            "color": parsed.get("颜色分类", ""),
            "color_image_paths": color_image_paths,
            "attrs": parsed,                      # 全部属性
            "material_composition": parsed.get("材质成分", ""),
            "price": item.get("price", ""),
            "sale_price": item.get("min_price", item.get("price", "")),
        })

    logger.info(f"从 {json_path} 加载 {len(result)} 条上架数据")
    return result


async def run_uploader():
    """抖店批量上架入口（改造版）"""
    if not os.path.exists(DOUDIAN_STATE_FILE):
        logger.error(f"未找到登录状态文件: {DOUDIAN_STATE_FILE}")
        return

    # 读取采集 JSON
    json_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "txt33_products.json")
    if not os.path.exists(json_path):
        logger.error(f"未找到采集数据: {json_path}")
        return
    data = load_txt33_data(json_path)

    if not data:
        logger.error("无可用上架数据")
        return

    # 只处理第一条商品（糖果泡泡&12307）
    data = data[:1]

    logger.info(f"共 {len(data)} 条商品待上架到抖店（改造版：尺码80-150/价格39/现货0+预售100/佣金15%/限购10）")

    results = []

    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
        context = await create_context(browser, state_file=DOUDIAN_STATE_FILE, no_viewport=True)
        page = await context.new_page()

        for i, item in enumerate(data, 1):
            max_retries = 2
            success = False

            for retry in range(max_retries + 1):
                try:
                    await page.goto(DOUDIAN_GOODS_URL, wait_until="domcontentloaded")
                    await asyncio.sleep(3)

                    login_ok = await check_and_relogin(page, context)
                    if not login_ok:
                        logger.error("登录失败，终止上架")
                        break

                    await handle_popups(page)
                    result = await process_single_item(page, item, i)

                    if result is None:
                        if retry < max_retries:
                            logger.warning(f"第 {i} 条第 {retry+1} 次异常，重启浏览器重试...")
                            await browser.close()
                            browser = await launch_browser(p, channel=BROWSER_CHANNEL)
                            context = await create_context(browser, state_file=DOUDIAN_STATE_FILE, no_viewport=True)
                            page = await context.new_page()
                            continue
                        else:
                            success = False
                    else:
                        success = result
                    break
                except Exception as e:
                    logger.error(f"处理第 {i} 条出错: {e}")
                    if await is_page_closed(page):
                        logger.info("浏览器已被手动关闭，停止执行")
                        break
                    success = False
                    break
            else:
                results.append({"index": i, "title": item.get("title", ""), "success": success})
                if i < len(data):
                    await page.wait_for_timeout(2000)
                continue

            if await is_page_closed(page):
                results.append({"index": i, "title": item.get("title", ""), "success": False})
                break

            results.append({"index": i, "title": item.get("title", ""), "success": success})
            if i < len(data):
                await page.wait_for_timeout(2000)

        success_count = sum(1 for r in results if r.get("success"))
        logger.info(f"\n全部完成！共处理 {len(data)} 条，成功 {success_count}，失败 {len(results) - success_count}")

        import json
        from datetime import datetime
        result_file = os.path.join(DESKTOP_PATH, f"txt33update_result_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
        with open(result_file, "w", encoding="utf-8") as f:
            json.dump({"total": len(data), "success": success_count, "failed": len(results) - success_count, "results": results}, f, ensure_ascii=False, indent=2)
        logger.info(f"结果已保存到: {result_file}")
        await page.wait_for_timeout(5000)
        await browser.close()


if __name__ == "__main__":
    asyncio.run(run_uploader())
