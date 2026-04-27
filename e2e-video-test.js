const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

// 截图保存目录
const screenshotDir = path.join(__dirname, 'e2e-screenshots');
if (!fs.existsSync(screenshotDir)) {
  fs.mkdirSync(screenshotDir, { recursive: true });
}

async function screenshot(page, name, desc) {
  const filePath = path.join(screenshotDir, `${name}.png`);
  await page.screenshot({ path: filePath, fullPage: true });
  console.log(`[SCREENSHOT] ${desc} -> ${filePath}`);
  return filePath;
}

async function runTest() {
  const results = [];

  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    headless: true,
    args: ['--no-sandbox', '--disable-setuid-sandbox']
  });

  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 }
  });
  const page = await context.newPage();

  // ---- Step 1: 访问首页 ----
  console.log('\n[STEP 1] 访问 https://jvlangai.com');
  try {
    await page.goto('https://jvlangai.com', { waitUntil: 'networkidle', timeout: 30000 });
    await screenshot(page, '01-homepage', 'Step1 首页');

    // 检查 GlobalSidebar 是否有 AI 视频入口
    const videoNavText = await page.locator('text=AI 视频').first().isVisible().catch(() => false);
    const videoNavAlt = await page.locator('[href="/video"]').first().isVisible().catch(() => false);
    const hasVideoEntry = videoNavText || videoNavAlt;

    results.push({
      step: 1,
      name: '首页加载 + GlobalSidebar AI视频入口',
      passed: hasVideoEntry,
      detail: hasVideoEntry ? 'AI视频导航入口可见' : '未找到 AI视频导航入口'
    });
    console.log(`  结果: ${hasVideoEntry ? 'PASS' : 'FAIL'} - ${results[results.length-1].detail}`);
  } catch (e) {
    results.push({ step: 1, name: '首页加载', passed: false, detail: e.message });
    console.log(`  结果: FAIL - ${e.message}`);
  }

  // ---- Step 2: 点击"AI 视频"导航 ----
  console.log('\n[STEP 2] 点击 AI 视频导航到 /video 页面');
  try {
    // 尝试点击 AI 视频链接
    const videoLink = page.locator('text=AI 视频').first();
    const videoLinkHref = page.locator('[href="/video"]').first();

    if (await videoLink.isVisible().catch(() => false)) {
      await videoLink.click();
    } else if (await videoLinkHref.isVisible().catch(() => false)) {
      await videoLinkHref.click();
    } else {
      await page.goto('https://jvlangai.com/video', { waitUntil: 'networkidle', timeout: 20000 });
    }

    await page.waitForTimeout(2000);
    const url = page.url();
    await screenshot(page, '02-video-page', 'Step2 /video 页面');

    const isVideoPage = url.includes('/video');
    const is404 = await page.locator('text=404').first().isVisible().catch(() => false);

    results.push({
      step: 2,
      name: '/video 页面导航',
      passed: isVideoPage && !is404,
      detail: `URL: ${url}, 404: ${is404}`
    });
    console.log(`  结果: ${isVideoPage && !is404 ? 'PASS' : 'FAIL'} - URL: ${url}`);
  } catch (e) {
    results.push({ step: 2, name: '/video 页面导航', passed: false, detail: e.message });
    console.log(`  结果: FAIL - ${e.message}`);
  }

  // ---- Step 3: 检查 /video 页面内容 ----
  console.log('\n[STEP 3] 检查 /video 页面内容（登录提示或视频界面）');
  try {
    const loginHint = await page.locator('text=请先在').first().isVisible().catch(() => false);
    const loginHint2 = await page.locator('text=登录').first().isVisible().catch(() => false);
    const videoTaskUI = await page.locator('text=新建视频').first().isVisible().catch(() => false);

    const pageText = await page.evaluate(() => document.body.innerText.substring(0, 500));
    console.log(`  页面内容预览: ${pageText.replace(/\n/g, ' ').substring(0, 200)}`);

    results.push({
      step: 3,
      name: '/video 页面内容',
      passed: loginHint || loginHint2 || videoTaskUI,
      detail: `登录提示: ${loginHint||loginHint2}, 视频任务界面: ${videoTaskUI}`
    });
    console.log(`  结果: ${(loginHint || loginHint2 || videoTaskUI) ? 'PASS' : 'FAIL'}`);
  } catch (e) {
    results.push({ step: 3, name: '/video 页面内容', passed: false, detail: e.message });
    console.log(`  结果: FAIL - ${e.message}`);
  }

  // ---- Step 4: 去 /ecom 登录 ----
  console.log('\n[STEP 4] 前往 /ecom 登录');
  try {
    await page.goto('https://jvlangai.com/ecom', { waitUntil: 'networkidle', timeout: 30000 });
    await page.waitForTimeout(1500);
    await screenshot(page, '03-ecom-page', 'Step4 /ecom 页面');

    // 检查是否有登录表单
    const usernameField = page.locator('input[type="text"], input[name="username"], input[placeholder*="用户"], input[placeholder*="账号"]').first();
    const passwordField = page.locator('input[type="password"]').first();

    const hasUsername = await usernameField.isVisible().catch(() => false);
    const hasPassword = await passwordField.isVisible().catch(() => false);

    if (hasUsername && hasPassword) {
      await usernameField.fill('test');
      await passwordField.fill('test123');
      await screenshot(page, '04-login-filled', 'Step4 填写登录表单');

      // 点击登录按钮
      const loginBtn = page.locator('button[type="submit"], button:has-text("登录"), button:has-text("Login")').first();
      if (await loginBtn.isVisible().catch(() => false)) {
        await loginBtn.click();
        await page.waitForTimeout(3000);
        await screenshot(page, '05-after-login', 'Step4 登录后');
      }

      const afterUrl = page.url();
      results.push({
        step: 4,
        name: '登录流程',
        passed: true,
        detail: `登录后 URL: ${afterUrl}`
      });
      console.log(`  结果: PASS - 登录后 URL: ${afterUrl}`);
    } else {
      // 可能已经登录，或没有登录表单
      const pageContent = await page.evaluate(() => document.body.innerText.substring(0, 300));
      results.push({
        step: 4,
        name: '登录流程',
        passed: false,
        detail: `未找到登录表单。页面内容: ${pageContent.replace(/\n/g, ' ').substring(0, 150)}`
      });
      console.log(`  结果: FAIL/SKIP - 未找到登录表单`);
    }
  } catch (e) {
    results.push({ step: 4, name: '登录流程', passed: false, detail: e.message });
    console.log(`  结果: FAIL - ${e.message}`);
  }

  // ---- Step 5: 回到 /video 验证分镜功能 ----
  console.log('\n[STEP 5] 回到 /video 验证分镜脚本功能');
  try {
    await page.goto('https://jvlangai.com/video', { waitUntil: 'networkidle', timeout: 30000 });
    await page.waitForTimeout(2000);
    await screenshot(page, '06-video-after-login', 'Step5 登录后 /video 页面');

    const pageText = await page.evaluate(() => document.body.innerText.substring(0, 1000));
    console.log(`  页面内容: ${pageText.replace(/\n/g, ' ').substring(0, 400)}`);

    // 检查分镜相关元素
    const hasSingleSegment = await page.locator('text=单片段').first().isVisible().catch(() => false);
    const hasStoryboard = await page.locator('text=分镜脚本').first().isVisible().catch(() => false);
    const hasNewVideo = await page.locator('text=新建视频').first().isVisible().catch(() => false);

    await screenshot(page, '07-video-full', 'Step5 /video 完整截图');

    results.push({
      step: 5,
      name: '分镜脚本模式入口',
      passed: hasStoryboard || hasSingleSegment || hasNewVideo,
      detail: `单片段: ${hasSingleSegment}, 分镜脚本: ${hasStoryboard}, 新建视频: ${hasNewVideo}`
    });
    console.log(`  结果: ${(hasStoryboard || hasSingleSegment || hasNewVideo) ? 'PASS' : 'FAIL'}`);
    console.log(`  单片段: ${hasSingleSegment}, 分镜脚本: ${hasStoryboard}, 新建视频: ${hasNewVideo}`);

    // 如果有"新建视频"按钮，点击并检查模式切换
    if (hasNewVideo) {
      const newVideoBtn = page.locator('text=新建视频').first();
      await newVideoBtn.click();
      await page.waitForTimeout(1500);
      await screenshot(page, '08-new-video-form', 'Step5 新建视频表单');

      const formSingle = await page.locator('text=单片段').first().isVisible().catch(() => false);
      const formStoryboard = await page.locator('text=分镜脚本').first().isVisible().catch(() => false);

      results.push({
        step: '5b',
        name: '新建视频表单 - 模式切换',
        passed: formSingle && formStoryboard,
        detail: `单片段: ${formSingle}, 分镜脚本: ${formStoryboard}`
      });
      console.log(`  新建表单 - 单片段: ${formSingle}, 分镜脚本: ${formStoryboard}`);

      // 如果有分镜脚本，点击切换
      if (formStoryboard) {
        const storyboardBtn = page.locator('text=分镜脚本').first();
        await storyboardBtn.click();
        await page.waitForTimeout(1000);
        await screenshot(page, '09-storyboard-mode', 'Step5 分镜脚本模式');

        const hasProductDesc = await page.locator('text=商品描述').first().isVisible().catch(() => false);
        const hasKeyPoints = await page.locator('text=核心卖点').first().isVisible().catch(() => false);

        results.push({
          step: '5c',
          name: '分镜脚本 - 商品描述/核心卖点输入框',
          passed: hasProductDesc && hasKeyPoints,
          detail: `商品描述: ${hasProductDesc}, 核心卖点: ${hasKeyPoints}`
        });
        console.log(`  分镜模式 - 商品描述: ${hasProductDesc}, 核心卖点: ${hasKeyPoints}`);
      }
    }
  } catch (e) {
    results.push({ step: 5, name: '分镜脚本验证', passed: false, detail: e.message });
    console.log(`  结果: FAIL - ${e.message}`);
  }

  await browser.close();

  // ---- 输出报告 ----
  console.log('\n========== 测试报告 ==========');
  let allPassed = true;
  for (const r of results) {
    const icon = r.passed ? 'PASS' : 'FAIL';
    console.log(`[${icon}] Step ${r.step}: ${r.name}`);
    console.log(`       ${r.detail}`);
    if (!r.passed) allPassed = false;
  }
  console.log(`\n总结: ${allPassed ? '全部通过' : '部分失败'}`);
  console.log(`截图目录: ${screenshotDir}`);

  return results;
}

runTest().catch(console.error);
