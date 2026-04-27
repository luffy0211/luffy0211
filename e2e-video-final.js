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
  console.log(`[SCREENSHOT] ${desc}`);
  console.log(`             -> ${filePath}`);
  return filePath;
}

async function runTest() {
  const results = [];

  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    headless: true,
    args: ['--no-sandbox', '--disable-setuid-sandbox']
  });

  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  // ====== STEP 1: 访问首页，验证 GlobalSidebar AI视频入口 ======
  console.log('\n================================================');
  console.log('[STEP 1] 访问 https://jvlangai.com 验证首页加载和 AI视频导航');
  console.log('================================================');
  try {
    await page.goto('https://jvlangai.com', { waitUntil: 'networkidle', timeout: 30000 });
    await page.waitForTimeout(1000);
    await screenshot(page, '01-homepage', 'Step1 首页');

    const videoNavText = await page.locator('text=AI 视频').first().isVisible().catch(() => false);
    const videoNavHref = await page.locator('[href="/video"]').first().isVisible().catch(() => false);
    const hasVideoEntry = videoNavText || videoNavHref;

    results.push({
      step: 1,
      name: '首页加载 + GlobalSidebar AI视频入口',
      passed: hasVideoEntry,
      detail: hasVideoEntry ? 'GlobalSidebar 中"AI 视频"入口可见' : '未找到 AI视频导航入口'
    });
    console.log(`  => ${hasVideoEntry ? 'PASS' : 'FAIL'}: ${results[results.length-1].detail}`);
  } catch (e) {
    results.push({ step: 1, name: '首页加载', passed: false, detail: e.message });
    console.log(`  => FAIL: ${e.message}`);
  }

  // ====== STEP 2: 访问 /video 页面（未登录），验证非404、显示登录提示 ======
  console.log('\n================================================');
  console.log('[STEP 2] 访问 /video 页面（未登录状态）');
  console.log('================================================');
  try {
    await page.goto('https://jvlangai.com/video', { waitUntil: 'networkidle', timeout: 20000 });
    await page.waitForTimeout(1200);
    const url = page.url();
    await screenshot(page, '02-video-unauth', 'Step2 /video 未登录');

    const is404 = await page.locator('text=404').first().isVisible().catch(() => false);
    const loginHint = await page.locator('text=请先在').first().isVisible().catch(() => false);

    results.push({
      step: '2a',
      name: '/video 页面非 404',
      passed: !is404,
      detail: `URL: ${url}, 是否 404: ${is404}`
    });
    console.log(`  => ${!is404 ? 'PASS' : 'FAIL'}: URL: ${url}`);

    results.push({
      step: '2b',
      name: '/video 未登录显示登录提示',
      passed: loginHint,
      detail: loginHint ? '正确显示"请先在图片优化页面登录账号"' : '未显示登录提示'
    });
    console.log(`  => ${loginHint ? 'PASS' : 'FAIL'}: ${results[results.length-1].detail}`);
  } catch (e) {
    results.push({ step: 2, name: '/video 页面访问', passed: false, detail: e.message });
    console.log(`  => FAIL: ${e.message}`);
  }

  // ====== STEP 3: 登录（使用 admin/admin123）======
  console.log('\n================================================');
  console.log('[STEP 3] 前往 /ecom 使用默认账号 admin/admin123 登录');
  console.log('================================================');
  let loginSuccess = false;
  try {
    await page.goto('https://jvlangai.com/ecom', { waitUntil: 'networkidle', timeout: 30000 });
    await page.waitForTimeout(1000);
    await screenshot(page, '03-ecom-login-page', 'Step3 /ecom 登录页');

    const usernameInput = page.locator('input[placeholder*="用户名"]').first();
    const passwordInput = page.locator('input[type="password"]').first();

    await usernameInput.fill('admin');
    await passwordInput.fill('admin123');
    await screenshot(page, '04-login-filled', 'Step3 填写登录表单 admin/admin123');

    const loginBtn = page.locator('button[type="submit"], button:has-text("登录")').first();
    await loginBtn.click();
    await page.waitForTimeout(3000);
    await screenshot(page, '05-after-login', 'Step3 登录后状态');

    const token = await page.evaluate(() => localStorage.getItem('ecom_auth_token'));
    const afterText = await page.evaluate(() => document.body.innerText.substring(0, 200));
    console.log(`  登录后页面: ${afterText.replace(/\n/g, ' ').substring(0, 150)}`);
    console.log(`  Token: ${token ? token.substring(0, 40) + '...' : 'null（登录失败）'}`);

    loginSuccess = !!token;
    results.push({
      step: 3,
      name: '登录 admin/admin123 成功',
      passed: loginSuccess,
      detail: loginSuccess ? 'Token 已写入 localStorage' : '登录失败，token 未写入'
    });
    console.log(`  => ${loginSuccess ? 'PASS' : 'FAIL'}: ${results[results.length-1].detail}`);
  } catch (e) {
    results.push({ step: 3, name: '登录流程', passed: false, detail: e.message });
    console.log(`  => FAIL: ${e.message}`);
  }

  // ====== STEP 4: 登录后访问 /video，验证视频任务界面 ======
  console.log('\n================================================');
  console.log('[STEP 4] 登录后访问 /video，验证分镜脚本功能');
  console.log('================================================');
  try {
    await page.goto('https://jvlangai.com/video', { waitUntil: 'networkidle', timeout: 30000 });
    await page.waitForTimeout(2000);
    await screenshot(page, '06-video-loggedin', 'Step4 登录后 /video 页面');

    const pageText = await page.evaluate(() => document.body.innerText.substring(0, 1000));
    console.log(`  页面内容摘要: ${pageText.replace(/\n/g, ' ').substring(0, 400)}`);

    const stillLoginHint = await page.locator('text=请先在').first().isVisible().catch(() => false);
    const hasNewVideo = await page.locator('text=新建视频').first().isVisible().catch(() => false);
    const hasSingle = await page.locator('text=单片段').first().isVisible().catch(() => false);
    const hasStoryboard = await page.locator('text=分镜脚本').first().isVisible().catch(() => false);

    console.log(`  仍显示登录提示: ${stillLoginHint}`);
    console.log(`  新建视频: ${hasNewVideo}, 单片段: ${hasSingle}, 分镜脚本: ${hasStoryboard}`);

    const videoUIVisible = !stillLoginHint && (hasNewVideo || hasSingle || hasStoryboard);
    results.push({
      step: '4a',
      name: '登录后 /video 页面显示视频任务界面',
      passed: videoUIVisible,
      detail: `仍有登录提示: ${stillLoginHint}, 新建视频: ${hasNewVideo}, 单片段: ${hasSingle}, 分镜脚本: ${hasStoryboard}`
    });
    console.log(`  => ${videoUIVisible ? 'PASS' : 'FAIL'}`);

    // 点击"新建视频"按钮并验证表单模式切换
    if (hasNewVideo) {
      await page.locator('text=新建视频').first().click();
      await page.waitForTimeout(1500);
      await screenshot(page, '07-new-video-form', 'Step4 新建视频表单');

      const formSingle = await page.locator('text=单片段').first().isVisible().catch(() => false);
      const formStoryboard = await page.locator('text=分镜脚本').first().isVisible().catch(() => false);
      console.log(`  新建视频表单 - 单片段: ${formSingle}, 分镜脚本: ${formStoryboard}`);

      results.push({
        step: '4b',
        name: '新建视频表单有"单片段"和"分镜脚本"两种模式',
        passed: formSingle && formStoryboard,
        detail: `单片段: ${formSingle}, 分镜脚本: ${formStoryboard}`
      });
      console.log(`  => ${formSingle && formStoryboard ? 'PASS' : 'FAIL'}: 单片段: ${formSingle}, 分镜脚本: ${formStoryboard}`);

      // 切换到分镜脚本模式
      if (formStoryboard) {
        const storyboardBtn = page.locator('text=分镜脚本').first();
        await storyboardBtn.click();
        await page.waitForTimeout(1000);
        await screenshot(page, '08-storyboard-mode', 'Step4 切换到分镜脚本模式');

        const hasProductDesc = await page.locator('text=商品描述').first().isVisible().catch(() => false);
        const hasKeyPoints = await page.locator('text=核心卖点').first().isVisible().catch(() => false);

        // 也检查 textarea/input 的 placeholder
        const descPlaceholder = await page.locator('textarea[placeholder*="商品"], input[placeholder*="商品"]').first().isVisible().catch(() => false);
        const keyPlaceholder = await page.locator('textarea[placeholder*="卖点"], input[placeholder*="卖点"]').first().isVisible().catch(() => false);

        console.log(`  分镜脚本模式 - 商品描述: ${hasProductDesc||descPlaceholder}, 核心卖点: ${hasKeyPoints||keyPlaceholder}`);

        results.push({
          step: '4c',
          name: '分镜脚本模式有"商品描述"和"核心卖点"输入框',
          passed: (hasProductDesc || descPlaceholder) && (hasKeyPoints || keyPlaceholder),
          detail: `商品描述: ${hasProductDesc||descPlaceholder}, 核心卖点: ${hasKeyPoints||keyPlaceholder}`
        });
        console.log(`  => ${(hasProductDesc || descPlaceholder) && (hasKeyPoints || keyPlaceholder) ? 'PASS' : 'FAIL'}`);

        await screenshot(page, '09-storyboard-inputs', 'Step4 分镜脚本模式输入框确认');

        // 打印分镜模式下所有可见文字，帮助诊断
        const storyboardText = await page.evaluate(() => document.body.innerText.substring(0, 1500));
        console.log('\n  分镜模式页面内容:');
        console.log(storyboardText.replace(/\n/g, ' | ').substring(0, 600));
      }
    } else if (hasSingle || hasStoryboard) {
      // 模式切换直接在页面上可见（不需要点新建按钮）
      results.push({
        step: '4b',
        name: '视频模式切换（直接可见）',
        passed: hasSingle && hasStoryboard,
        detail: `单片段: ${hasSingle}, 分镜脚本: ${hasStoryboard}`
      });
    }
  } catch (e) {
    results.push({ step: 4, name: '登录后分镜功能', passed: false, detail: e.message });
    console.log(`  => FAIL: ${e.message}`);
  }

  await browser.close();

  // ====== 输出最终报告 ======
  console.log('\n\n==========================================');
  console.log('   端到端测试报告 — 分镜视频 Pipeline');
  console.log('==========================================');
  let passCount = 0, failCount = 0;
  for (const r of results) {
    const icon = r.passed ? '✓ PASS' : '✗ FAIL';
    if (r.passed) passCount++; else failCount++;
    console.log(`\n  [${icon}] Step ${r.step}: ${r.name}`);
    console.log(`           ${r.detail}`);
  }
  console.log(`\n------------------------------------------`);
  console.log(`  总计: ${passCount} 通过 / ${failCount} 失败`);
  console.log(`  截图目录: ${screenshotDir}`);
  console.log('==========================================\n');

  return results;
}

runTest().catch(console.error);
