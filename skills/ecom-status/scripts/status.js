#!/usr/bin/env node
/**
 * ecom-status: 系统状态仪表板
 */
const http = require('http');
const fs = require('fs');
const path = require('path');

const BASE = process.env.ECOM_IMAGE_URL || 'http://localhost:8000';

function get(urlPath) {
  return new Promise((resolve, reject) => {
    const url = new URL(urlPath, BASE);
    http.get(url, { timeout: 5000 }, (res) => {
      let data = '';
      res.on('data', c => data += c);
      res.on('end', () => {
        try { resolve(JSON.parse(data)); } catch { resolve(null); }
      });
    }).on('error', () => resolve(null)).on('timeout', function() { this.destroy(); resolve(null); });
  });
}

function dirSize(dir) {
  if (!fs.existsSync(dir)) return 0;
  let size = 0;
  try {
    for (const f of fs.readdirSync(dir)) {
      const fp = path.join(dir, f);
      try { const s = fs.statSync(fp); if (s.isFile()) size += s.size; } catch {}
    }
  } catch {}
  return size;
}

function formatBytes(bytes) {
  if (bytes < 1024) return bytes + 'B';
  if (bytes < 1048576) return (bytes / 1024).toFixed(0) + 'KB';
  if (bytes < 1073741824) return (bytes / 1048576).toFixed(1) + 'MB';
  return (bytes / 1073741824).toFixed(2) + 'GB';
}

async function main() {
  console.log('═══ ecom-image-optimizer 状态 ═══\n');

  // Health
  const h = await get('/api/health');
  if (h) {
    console.log(`🖥️  后端: ✅ 运行中 (uptime: ${Math.round((h.uptime_seconds || 0) / 60)}min)`);
    if (h.gpu_available) {
      console.log(`🎮 GPU: ${h.gpu_name} (${h.gpu_memory_used_gb}/${h.gpu_memory_total_gb} GB)`);
    } else {
      console.log('🎮 GPU: ❌ 不可用 (CPU 模式)');
    }
    // v2 keys: image_configured (DMX gpt-image-2) + qwen_configured (百炼)
    // v1 keys (legacy): gemini_configured / seedance_configured
    const img = (h.image_configured ?? h.gemini_configured) ? '✅' : '❌';
    const qw = (h.qwen_configured ?? h.seedance_configured) ? '✅' : '❌';
    const f = h.feishu_configured ? '✅' : '❌';
    console.log(`🔑 API: 图像(DMX) ${img} | Qwen ${qw} | 飞书 ${f}`);
  } else {
    console.log('🖥️  后端: ❌ 未运行');
    console.log('   启动: cd backend && uvicorn main:app --host 0.0.0.0 --port 8000');
  }

  // Metrics
  console.log('');
  const m = await get('/api/metrics');
  if (m && m.metrics && Object.keys(m.metrics).length > 0) {
    console.log('📊 性能指标:');
    for (const [op, s] of Object.entries(m.metrics)) {
      const rate = s.count > 0 ? (s.success_rate * 100).toFixed(0) : '-';
      const avg = s.avg_time > 0 ? s.avg_time.toFixed(1) : '-';
      const icon = s.success_rate >= 0.9 ? '✅' : s.success_rate >= 0.7 ? '⚠️' : '❌';
      console.log(`   ${icon} ${op}: ${s.count}次, 成功率${rate}%, 平均${avg}s`);
    }
  } else {
    console.log('📊 性能指标: 暂无数据');
  }

  // Disk
  const projectRoot = path.resolve(__dirname, '..', '..', '..');
  const uploadsSize = dirSize(path.join(projectRoot, 'backend', 'uploads'));
  const outputsSize = dirSize(path.join(projectRoot, 'backend', 'outputs'));
  console.log('');
  console.log(`💾 磁盘: uploads ${formatBytes(uploadsSize)} | outputs ${formatBytes(outputsSize)}`);

  // Frontend build
  const outDir = path.join(projectRoot, 'frontend', 'out');
  console.log(`📦 前端: ${fs.existsSync(outDir) ? '✅ 已构建' : '⚠️ 未构建 (npm run build)'}`);

  // Ports
  console.log('');
  console.log('🌐 服务地址:');
  console.log(`   本地: ${BASE}`);
  const envFile = path.join(projectRoot, '.env');
  if (fs.existsSync(envFile)) {
    const envContent = fs.readFileSync(envFile, 'utf8');
    const pubMatch = envContent.match(/PUBLIC_BASE_URL=(.+)/);
    if (pubMatch && pubMatch[1].trim()) {
      console.log(`   公网: ${pubMatch[1].trim()}`);
    }
  }

  console.log('\n═══════════════════════════════════');
}

main();
