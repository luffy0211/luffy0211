#!/usr/bin/env node
/**
 * ecom-debug: 常见问题诊断
 * Usage: node debug.js [all|upload|cors|gpu|api]
 */
const http = require('http');
const https = require('https');
const fs = require('fs');
const path = require('path');

const BASE = process.env.ECOM_IMAGE_URL || 'http://localhost:8000';
const PROJECT_ROOT = path.resolve(__dirname, '..', '..', '..');
let issues = 0;

function request(url, options = {}) {
  return new Promise((resolve) => {
    const mod = url.startsWith('https') ? https : http;
    const req = mod.request(url, { timeout: 5000, ...options }, (res) => {
      let data = '';
      res.on('data', c => data += c);
      res.on('end', () => {
        try { resolve({ status: res.statusCode, headers: res.headers, body: JSON.parse(data) }); }
        catch { resolve({ status: res.statusCode, headers: res.headers, body: data }); }
      });
    });
    req.on('error', (e) => resolve({ error: e.message }));
    req.on('timeout', () => { req.destroy(); resolve({ error: 'timeout' }); });
    req.end();
  });
}

function loadEnv() {
  const envPath = path.join(PROJECT_ROOT, '.env');
  const vars = {};
  if (fs.existsSync(envPath)) {
    for (const line of fs.readFileSync(envPath, 'utf8').split('\n')) {
      const m = line.match(/^([^#][^=]+)=(.*)$/);
      if (m) vars[m[1].trim()] = m[2].trim();
    }
  }
  return vars;
}

function ok(msg) { console.log(`  ✅ ${msg}`); }
function warn(msg) { console.log(`  ⚠️ ${msg}`); issues++; }
function fail(msg) { console.log(`  ❌ ${msg}`); issues++; }

async function checkUpload() {
  console.log('\n📤 上传诊断:');

  // Backend reachable
  const r = await request(`${BASE}/api/health`);
  if (r.error) { fail(`后端不可达: ${r.error}`); return; }
  ok('后端可达');

  // Upload dir
  const uploadDir = path.join(PROJECT_ROOT, 'backend', 'uploads');
  if (fs.existsSync(uploadDir)) {
    try { fs.accessSync(uploadDir, fs.constants.W_OK); ok('uploads 目录可写'); }
    catch { fail('uploads 目录不可写'); }
  } else { warn('uploads 目录不存在'); }

  // Test small upload
  const boundary = '----FormBoundary' + Date.now();
  const body = Buffer.from([
    `--${boundary}`,
    'Content-Disposition: form-data; name="file"; filename="test.txt"',
    'Content-Type: text/plain',
    '',
    'test',
    `--${boundary}--`,
    '',
  ].join('\r\n'));

  const url = new URL('/api/upload?category=skus', BASE);
  const uploadResult = await new Promise((resolve) => {
    const req = http.request(url, {
      method: 'POST',
      headers: { 'Content-Type': `multipart/form-data; boundary=${boundary}`, 'Content-Length': body.length },
      timeout: 10000,
    }, (res) => {
      let d = '';
      res.on('data', c => d += c);
      res.on('end', () => resolve({ status: res.statusCode, body: d }));
    });
    req.on('error', (e) => resolve({ error: e.message }));
    req.on('timeout', () => { req.destroy(); resolve({ error: 'timeout' }); });
    req.write(body);
    req.end();
  });

  if (uploadResult.error) { fail(`上传测试失败: ${uploadResult.error}`); }
  else if (uploadResult.status < 300) { ok('上传测试通过'); }
  else { warn(`上传返回 ${uploadResult.status}: ${uploadResult.body.substring(0, 100)}`); }

  // cpolar size limit warning
  const env = loadEnv();
  if (env.PUBLIC_BASE_URL && env.PUBLIC_BASE_URL.includes('cpolar')) {
    warn('使用 cpolar 隧道，免费版上传限制约 1MB，大图可能失败');
    console.log('     → 前端已内置图片压缩 (2MB 以内)，但场景图等大文件仍可能受限');
  }
}

async function checkCors() {
  console.log('\n🔒 CORS 诊断:');

  const env = loadEnv();
  const corsOrigins = env.CORS_ORIGINS || process.env.CORS_ORIGINS || '*';
  console.log(`  当前 CORS_ORIGINS: ${corsOrigins}`);

  if (corsOrigins === '*') {
    ok('CORS 设为 * (允许所有源)');
  } else {
    const origins = corsOrigins.split(',').map(s => s.trim());
    ok(`允许的源: ${origins.join(', ')}`);

    if (env.PUBLIC_BASE_URL) {
      if (origins.some(o => env.PUBLIC_BASE_URL.includes(o) || o === '*')) {
        ok('PUBLIC_BASE_URL 在 CORS 允许列表中');
      } else {
        fail(`PUBLIC_BASE_URL (${env.PUBLIC_BASE_URL}) 不在 CORS 允许列表中!`);
        console.log('     → 在 .env 中设置: CORS_ORIGINS=*');
      }
    }
  }

  // Test preflight
  const r = await request(`${BASE}/api/health`, { method: 'OPTIONS' });
  if (!r.error) {
    const acao = r.headers['access-control-allow-origin'];
    if (acao) { ok(`响应包含 ACAO 头: ${acao}`); }
    else { warn('OPTIONS 响应缺少 Access-Control-Allow-Origin 头'); }
  }
}

async function checkGpu() {
  console.log('\n🎮 GPU 诊断:');

  const r = await request(`${BASE}/api/health`);
  if (r.error) { fail(`后端不可达: ${r.error}`); return; }

  const h = r.body;
  if (h.gpu_available) {
    ok(`GPU 可用: ${h.gpu_name}`);
    ok(`显存: ${h.gpu_memory_used_gb}/${h.gpu_memory_total_gb} GB`);
    const usage = h.gpu_memory_used_gb / h.gpu_memory_total_gb;
    if (usage > 0.9) warn('GPU 显存使用率超过 90%!');
    else if (usage > 0.7) warn(`GPU 显存使用率 ${(usage * 100).toFixed(0)}%`);
  } else {
    fail('GPU 不可用! BiRefNet 将使用 CPU 模式 (慢 3-6 倍)');
    console.log('     → 检查 PyTorch CUDA 安装: pip install torch --index-url https://download.pytorch.org/whl/cu130');
  }
}

async function checkApi() {
  console.log('\n🔑 API 诊断:');

  const r = await request(`${BASE}/api/health`);
  if (r.error) { fail(`后端不可达: ${r.error}`); return; }

  const h = r.body;
  if (h.gemini_configured) { ok('Gemini API 已配置'); }
  else { fail('Gemini API 未配置 → .env 中设置 GEMINI_API_KEY'); }

  if (h.seedance_configured) { ok('Seedance API 已配置'); }
  else { warn('Seedance API 未配置 (跳舞视频不可用) → .env 中设置 MUAPI_API_KEY'); }

  if (h.feishu_configured) { ok('飞书 Webhook 已配置'); }
  else { warn('飞书 Webhook 未配置 (告警通知不可用)'); }

  // Check env file for common issues
  const env = loadEnv();
  if (env.GEMINI_API_KEY === 'your_gemini_api_key') {
    fail('GEMINI_API_KEY 是默认占位值，请替换为真实 key');
  }
  if (env.MUAPI_API_KEY === 'your_muapi_key_here') {
    warn('MUAPI_API_KEY 是默认占位值');
  }
}

async function main() {
  const scope = process.argv[2] || 'all';
  console.log('🔍 ecom-image-optimizer 问题诊断');
  console.log(`   目标: ${scope}`);

  if (scope === 'all' || scope === 'upload') await checkUpload();
  if (scope === 'all' || scope === 'cors') await checkCors();
  if (scope === 'all' || scope === 'gpu') await checkGpu();
  if (scope === 'all' || scope === 'api') await checkApi();

  console.log(`\n${'═'.repeat(40)}`);
  if (issues === 0) {
    console.log('🎉 所有检查通过!');
  } else {
    console.log(`⚠️ 发现 ${issues} 个问题，请按提示修复`);
  }
}

main();
