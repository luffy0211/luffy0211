#!/usr/bin/env node
/**
 * ecom-tunnel: cpolar 隧道管理
 * Usage: node tunnel.js [start|status|url]
 */
const http = require('http');
const fs = require('fs');
const path = require('path');
const { execSync, spawn } = require('child_process');

const PROJECT_ROOT = path.resolve(__dirname, '..', '..', '..');

function getCpolarTunnels() {
  return new Promise((resolve) => {
    http.get('http://127.0.0.1:4040/', { timeout: 3000 }, (res) => {
      let data = '';
      res.on('data', c => data += c);
      res.on('end', () => {
        const m = data.match(/window\.data\s*=\s*JSON\.parse\("(.+?)"\);/);
        if (m) {
          try {
            const raw = m[1].replace(/\\"/g, '"').replace(/\\\\/g, '\\');
            const obj = JSON.parse(raw);
            const tunnels = (obj.UiState?.Tunnels || []).map(t => t.PublicUrl);
            resolve(tunnels);
          } catch { resolve([]); }
        } else { resolve([]); }
      });
    }).on('error', () => resolve([])).on('timeout', function() { this.destroy(); resolve([]); });
  });
}

function updateEnv(publicUrl) {
  const envPath = path.join(PROJECT_ROOT, '.env');
  if (fs.existsSync(envPath)) {
    let content = fs.readFileSync(envPath, 'utf8');
    if (content.includes('PUBLIC_BASE_URL=')) {
      content = content.replace(/PUBLIC_BASE_URL=.*/, `PUBLIC_BASE_URL=${publicUrl}`);
    } else {
      content += `\nPUBLIC_BASE_URL=${publicUrl}\n`;
    }
    fs.writeFileSync(envPath, content, 'utf8');
    console.log(`   ✅ .env PUBLIC_BASE_URL 已更新`);
  }
}

async function showStatus() {
  const tunnels = await getCpolarTunnels();
  if (tunnels.length > 0) {
    console.log('🌐 cpolar 隧道状态: ✅ 运行中');
    tunnels.forEach(t => console.log(`   ${t}`));
    return tunnels;
  } else {
    console.log('🌐 cpolar 隧道状态: ❌ 未运行');
    console.log('   启动: cpolar http 8000');
    return [];
  }
}

async function main() {
  const cmd = process.argv[2] || 'status';

  switch (cmd) {
    case 'start': {
      console.log('🚀 启动 cpolar 隧道...');
      // Check if already running
      const existing = await getCpolarTunnels();
      if (existing.length > 0) {
        console.log('   ⚠️ cpolar 已在运行:');
        existing.forEach(t => console.log(`   ${t}`));
        const httpsUrl = existing.find(t => t.startsWith('https://')) || existing[0];
        updateEnv(httpsUrl);
        return;
      }
      // Start cpolar
      console.log('   正在启动 cpolar http 8000 ...');
      const cp = spawn('cpolar', ['http', '8000'], {
        detached: true,
        stdio: 'ignore',
      });
      cp.unref();
      // Wait for tunnel
      console.log('   等待隧道建立...');
      for (let i = 0; i < 10; i++) {
        await new Promise(r => setTimeout(r, 2000));
        const tunnels = await getCpolarTunnels();
        if (tunnels.length > 0) {
          console.log('   ✅ 隧道已建立:');
          tunnels.forEach(t => console.log(`   ${t}`));
          const httpsUrl = tunnels.find(t => t.startsWith('https://')) || tunnels[0];
          updateEnv(httpsUrl);
          console.log('\n   ⚠️ 提醒: 如果前端需要公网访问，需更新 frontend/.env.local 并重新构建');
          return;
        }
      }
      console.log('   ❌ 隧道启动超时，请手动运行: cpolar http 8000');
      break;
    }

    case 'url': {
      const tunnels = await getCpolarTunnels();
      const httpsUrl = tunnels.find(t => t.startsWith('https://'));
      if (httpsUrl) {
        console.log(httpsUrl);
      } else if (tunnels.length > 0) {
        console.log(tunnels[0]);
      } else {
        console.error('cpolar 未运行');
        process.exit(1);
      }
      break;
    }

    case 'status':
    default:
      await showStatus();
      break;
  }
}

main();
