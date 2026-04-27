const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

const screenshotDir = path.join(__dirname, 'e2e-screenshots');
if (!fs.existsSync(screenshotDir)) {
  fs.mkdirSync(screenshotDir, { recursive: true });
}

async function runTest() {
  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    headless: true,
    args: ['--no-sandbox', '--disable-setuid-sandbox']
  });

  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  // 监听网络请求，捕获登录 API
  const apiLogs = [];
  page.on('response', async (response) => {
    if (response.url().includes('/api/auth') || response.url().includes('/api/')) {
      try {
        const body = await response.text().catch(() => '');
        apiLogs.push({
          url: response.url(),
          status: response.status(),
          body: body.substring(0, 500)
        });
      } catch (e) {}
    }
  });

  console.log('[1] 访问 /ecom 页面');
  await page.goto('https://jvlangai.com/ecom', { waitUntil: 'networkidle', timeout: 30000 });
  await page.waitForTimeout(1000);

  const pageText = await page.evaluate(() => document.body.innerText);
  console.log('页面文字摘要:', pageText.substring(0, 300).replace(/\n/g, ' '));

  // 查看所有 input 框
  const inputs = await page.evaluate(() => {
    return Array.from(document.querySelectorAll('input')).map(el => ({
      type: el.type,
      placeholder: el.placeholder,
      name: el.name,
      id: el.id
    }));
  });
  console.log('\n页面 input 框:', JSON.stringify(inputs, null, 2));

  // 查看所有 button
  const buttons = await page.evaluate(() => {
    return Array.from(document.querySelectorAll('button')).map(el => ({
      text: el.innerText.trim(),
      type: el.type
    }));
  });
  console.log('\n页面 button:', JSON.stringify(buttons, null, 2));

  // 尝试填写并登录
  console.log('\n[2] 尝试填写登录表单');
  const usernameInput = page.locator('input[placeholder*="用户名"]').first();
  const passwordInput = page.locator('input[type="password"]').first();

  if (await usernameInput.isVisible().catch(() => false)) {
    await usernameInput.fill('test');
    console.log('  用户名: test');
  }
  if (await passwordInput.isVisible().catch(() => false)) {
    await passwordInput.fill('test123');
    console.log('  密码: test123');
  }

  const loginBtn = page.locator('button:has-text("登录")').first();
  if (await loginBtn.isVisible().catch(() => false)) {
    console.log('  点击登录按钮');
    await loginBtn.click();
    await page.waitForTimeout(3000);
  }

  // 截图
  await page.screenshot({ path: path.join(screenshotDir, 'debug-after-login.png'), fullPage: true });

  // 检查 localStorage
  const allStorage = await page.evaluate(() => {
    const items = {};
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      items[key] = localStorage.getItem(key);
    }
    return items;
  });
  console.log('\nLocalStorage:', JSON.stringify(allStorage, null, 2));

  // 检查页面内容
  const afterText = await page.evaluate(() => document.body.innerText.substring(0, 300));
  console.log('\n登录后页面内容:', afterText.replace(/\n/g, ' '));

  // 打印 API 日志
  console.log('\n=== API 请求日志 ===');
  for (const log of apiLogs) {
    console.log(`  ${log.status} ${log.url}`);
    console.log(`     响应: ${log.body.substring(0, 200)}`);
  }

  // 直接调用登录 API
  console.log('\n[3] 直接调用 /api/auth/login');
  const loginResult = await page.evaluate(async () => {
    try {
      const r = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: 'test', password: 'test123' })
      });
      const text = await r.text();
      return { status: r.status, body: text };
    } catch (e) {
      return { error: e.message };
    }
  });
  console.log('直接 API 调用结果:', JSON.stringify(loginResult, null, 2));

  await browser.close();
}

runTest().catch(console.error);
