const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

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

    const videoNavText = await page.locator('text=AI 视频').first().isVisible().catch(() => false);
    const videoNavHref = await page.locator('[href="/video"]').first().isVisible().catch(() => false);
    const hasVideoEntry = videoNavText || videoNavHref;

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

  // ---- Step 2: 直接导航到 /video ----
  console.log('\n[STEP 2] 导航到 /video 页面（未登录）');
  try {
    await page.goto('https://jvlangai.com/video', { waitUntil: 'networkidle', timeout: 20000 });
    await page.waitForTimeout(1500);
    const url = page.url();
    await screenshot(page, '02-video-unauth', 'Step2 /video 未登录');

    const is404 = await page.locator('text=404').first().isVisible().catch(() => false);
    const loginHint = await page.locator('text=请先在').first().isVisible().catch(() => false);

    results.push({
      step: 2,
      name: '/video 页面可访问（非404）',
      passed: !is404,
      detail: `URL: ${url}, 404: ${is404}, 登录提示: ${loginHint}`
    });
    console.log(`  结果: ${!is404 ? 'PASS' : 'FAIL'} - URL: ${url}`);

    results.push({
      step: '2b',
      name: '/video 未登录时显示登录提示',
      passed: loginHint,
      detail: loginHint ? '正确显示登录引导' : '未显示登录引导'
    });
    console.log(`  登录提示: ${loginHint ? 'PASS' : 'FAIL'}`);
  } catch (e) {
    results.push({ step: 2, name: '/video 页面导航', passed: false, detail: e.message });
    console.log(`  结果: FAIL - ${e.message}`);
  }

  // ---- Step 3: 登录 /ecom ----
  console.log('\n[STEP 3] 前往 /ecom 登录');
  let loginSuccess = false;
  try {
    await page.goto('https://jvlangai.com/ecom', { waitUntil: 'networkidle', timeout: 30000 });
    await page.waitForTimeout(1500);
    await screenshot(page, '03-ecom-page', 'Step3 /ecom 页面');

    const pageText = await page.evaluate(() => document.body.innerText.substring(0, 300));
    console.log(`  /ecom 页面内容: ${pageText.replace(/\n/g, ' ').substring(0, 200)}`);

    // 查找登录输入框（多种可能的选择器）
    const usernameSelectors = [
      'input[placeholder*="账号"]',
      'input[placeholder*="用户名"]',
      'input[placeholder*="用户"]',
      'input[name="username"]',
      'input[type="text"]'
    ];
    const passwordSelectors = [
      'input[type="password"]',
      'input[placeholder*="密码"]'
    ];

    let usernameField = null;
    for (const sel of usernameSelectors) {
      const el = page.locator(sel).first();
      if (await el.isVisible().catch(() => false)) {
        usernameField = el;
        console.log(`  找到用户名输入框: ${sel}`);
        break;
      }
    }

    let passwordField = null;
    for (const sel of passwordSelectors) {
      const el = page.locator(sel).first();
      if (await el.isVisible().catch(() => false)) {
        passwordField = el;
        console.log(`  找到密码输入框: ${sel}`);
        break;
      }
    }

    if (usernameField && passwordField) {
      await usernameField.fill('test');
      await passwordField.fill('test123');
      await screenshot(page, '04-login-filled', 'Step3 填写登录表单');

      // 找登录按钮
      const loginBtnSelectors = [
        'button[type="submit"]',
        'button:has-text("登 录")',
        'button:has-text("登录")',
        'button:has-text("Login")'
      ];

      let loginBtn = null;
      for (const sel of loginBtnSelectors) {
        const el = page.locator(sel).first();
        if (await el.isVisible().catch(() => false)) {
          loginBtn = el;
          console.log(`  找到登录按钮: ${sel}`);
          break;
        }
      }

      if (loginBtn) {
        await loginBtn.click();
        await page.waitForTimeout(3000);
        await screenshot(page, '05-after-login', 'Step3 登录后');

        // 检查 localStorage 里是否有 token
        const token = await page.evaluate(() => localStorage.getItem('ecom_auth_token'));
        console.log(`  localStorage token: ${token ? token.substring(0, 30) + '...' : 'null'}`);

        loginSuccess = !!token;
        results.push({
          step: 3,
          name: '登录并获取 token',
          passed: loginSuccess,
          detail: loginSuccess ? `Token 已写入 localStorage` : '登录后未找到 token'
        });
        console.log(`  结果: ${loginSuccess ? 'PASS' : 'FAIL'}`);
      } else {
        results.push({ step: 3, name: '登录按钮', passed: false, detail: '未找到登录按钮' });
        console.log(`  结果: FAIL - 未找到登录按钮`);
      }
    } else {
      // 可能已经登录了，检查 token
      const token = await page.evaluate(() => localStorage.getItem('ecom_auth_token'));
      console.log(`  已存在 token: ${token ? token.substring(0, 30) + '...' : 'null'}`);
      loginSuccess = !!token;
      results.push({
        step: 3,
        name: '登录状态',
        passed: loginSuccess,
        detail: loginSuccess ? '已有登录 token' : '未找到登录表单且无 token'
      });
      console.log(`  结果: ${loginSuccess ? 'PASS (已登录)' : 'FAIL'}`);
    }
  } catch (e) {
    results.push({ step: 3, name: '登录流程', passed: false, detail: e.message });
    console.log(`  结果: FAIL - ${e.message}`);
  }

  // ---- Step 4: 登录后访问 /video ----
  console.log('\n[STEP 4] 登录后访问 /video 验证分镜功能');
  try {
    await page.goto('https://jvlangai.com/video', { waitUntil: 'networkidle', timeout: 30000 });
    await page.waitForTimeout(2000);
    await screenshot(page, '06-video-after-login', 'Step4 登录后 /video');

    const pageText = await page.evaluate(() => document.body.innerText.substring(0, 800));
    console.log(`  页面内容: ${pageText.replace(/\n/g, ' ').substring(0, 400)}`);

    const stillShowsLoginHint = await page.locator('text=请先在').first().isVisible().catch(() => false);
    const hasNewVideoBtn = await page.locator('text=新建视频').first().isVisible().catch(() => false);
    const hasSingleSegment = await page.locator('text=单片段').first().isVisible().catch(() => false);
    const hasStoryboard = await page.locator('text=分镜脚本').first().isVisible().catch(() => false);

    console.log(`  仍显示登录提示: ${stillShowsLoginHint}`);
    console.log(`  新建视频按钮: ${hasNewVideoBtn}`);
    console.log(`  单片段: ${hasSingleSegment}`);
    console.log(`  分镜脚本: ${hasStoryboard}`);

    results.push({
      step: 4,
      name: '登录后 /video 页面展示视频任务界面',
      passed: !stillShowsLoginHint && (hasNewVideoBtn || hasSingleSegment || hasStoryboard),
      detail: `仍有登录提示: ${stillShowsLoginHint}, 新建视频: ${hasNewVideoBtn}, 单片段: ${hasSingleSegment}, 分镜脚本: ${hasStoryboard}`
    });

    // 如果有"新建视频"按钮，点击并验证表单
    if (hasNewVideoBtn) {
      await page.locator('text=新建视频').first().click();
      await page.waitForTimeout(1500);
      await screenshot(page, '07-new-video-form', 'Step4 新建视频表单');

      const formSingle = await page.locator('text=单片段').first().isVisible().catch(() => false);
      const formStoryboard = await page.locator('text=分镜脚本').first().isVisible().catch(() => false);

      results.push({
        step: '4b',
        name: '新建视频表单 - 两种模式切换',
        passed: formSingle && formStoryboard,
        detail: `单片段: ${formSingle}, 分镜脚本: ${formStoryboard}`
      });
      console.log(`  新建表单模式 - 单片段: ${formSingle}, 分镜脚本: ${formStoryboard}`);

      if (formStoryboard) {
        await page.locator('text=分镜脚本').first().click();
        await page.waitForTimeout(1000);
        await screenshot(page, '08-storyboard-mode', 'Step4 分镜脚本模式');

        const hasProductDesc = await page.locator('text=商品描述').first().isVisible().catch(() => false);
        const hasKeyPoints = await page.locator('text=核心卖点').first().isVisible().catch(() => false);

        results.push({
          step: '4c',
          name: '分镜脚本模式 - 商品描述/核心卖点输入框',
          passed: hasProductDesc && hasKeyPoints,
          detail: `商品描述: ${hasProductDesc}, 核心卖点: ${hasKeyPoints}`
        });
        console.log(`  分镜模式 - 商品描述: ${hasProductDesc}, 核心卖点: ${hasKeyPoints}`);

        await screenshot(page, '09-storyboard-inputs', 'Step4 分镜脚本输入框确认');
      }
    } else if (hasSingleSegment || hasStoryboard) {
      // 模式切换直接在页面上可见
      results.push({
        step: '4b',
        name: '视频模式切换（直接可见）',
        passed: hasSingleSegment && hasStoryboard,
        detail: `单片段: ${hasSingleSegment}, 分镜脚本: ${hasStoryboard}`
      });
    }
  } catch (e) {
    results.push({ step: 4, name: '登录后分镜功能', passed: false, detail: e.message });
    console.log(`  结果: FAIL - ${e.message}`);
  }

  await browser.close();

  // ---- 输出报告 ----
  console.log('\n========== 端到端测试报告 ==========');
  let passCount = 0, failCount = 0;
  for (const r of results) {
    const icon = r.passed ? 'PASS' : 'FAIL';
    if (r.passed) passCount++; else failCount++;
    console.log(`[${icon}] Step ${r.step}: ${r.name}`);
    console.log(`       ${r.detail}`);
  }
  console.log(`\n总计: ${passCount} 通过 / ${failCount} 失败`);
  console.log(`截图目录: ${screenshotDir}`);

  return results;
}

runTest().catch(console.error);
