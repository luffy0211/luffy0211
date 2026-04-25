#!/usr/bin/env node
/**
 * ecom-image Skill 执行脚本
 * 解析飞书指令 -> 调用 ecom-image-optimizer 后端 API -> 返回结果
 */

const http = require('http');

const BASE_URL = process.env.ECOM_IMAGE_URL || 'http://localhost:8000';

function apiRequest(method, path, body = null) {
  return new Promise((resolve, reject) => {
    const url = new URL(path, BASE_URL);
    const options = {
      hostname: url.hostname,
      port: url.port,
      path: url.pathname + url.search,
      method,
      headers: { 'Content-Type': 'application/json' },
      timeout: 120000,
    };

    const req = http.request(options, (res) => {
      let data = '';
      res.on('data', (chunk) => { data += chunk; });
      res.on('end', () => {
        try {
          resolve(JSON.parse(data));
        } catch {
          resolve({ raw: data });
        }
      });
    });

    req.on('error', reject);
    req.on('timeout', () => { req.destroy(); reject(new Error('请求超时')); });

    if (body) req.write(JSON.stringify(body));
    req.end();
  });
}

function formatMetrics(metrics) {
  if (!metrics || Object.keys(metrics).length === 0) return '暂无指标数据';
  let out = '';
  for (const [op, stats] of Object.entries(metrics)) {
    const rate = stats.count > 0 ? (stats.success_rate * 100).toFixed(0) : '-';
    const avg = stats.avg_time > 0 ? stats.avg_time.toFixed(1) : '-';
    out += `📊 ${op}: 共${stats.count}次, 成功率${rate}%, 平均${avg}s\n`;
  }
  return out.trim();
}

async function main() {
  const input = process.argv.slice(2).join(' ').trim();

  if (!input) {
    console.log('用法: 图片状态 | 指标 | 试穿 <模特URL> <衣服URL> | 场景图 <试穿URL> <背景URL> | 白底图 <URL> | 跳舞 <图片URL> <模板ID> | 视频进度 <taskId>');
    return;
  }

  try {
    // ── 查询类 ──
    if (/^(图片状态|系统状态|健康|health)$/i.test(input)) {
      const r = await apiRequest('GET', '/api/health');
      console.log(`系统状态: ${r.status}`);
      console.log(`运行时间: ${Math.round((r.uptime_seconds || 0) / 60)} 分钟`);
      console.log(`GPU: ${r.gpu_available ? `${r.gpu_name} (${r.gpu_memory_used_gb}/${r.gpu_memory_total_gb} GB)` : '不可用'}`);
      console.log(`图像生成: ${(r.image_configured ?? r.gemini_configured) ? `${r.image_model || 'gpt-image-2'} 已配置` : '未配置'}`);
      console.log(`Seedance API: ${r.seedance_configured ? '已配置' : '未配置'}`);
      console.log(`飞书通知: ${r.feishu_configured ? '已配置' : '未配置'}`);
      if (r.metrics_summary) console.log('\n' + formatMetrics(r.metrics_summary));
      return;
    }

    if (/^(指标|metrics)$/i.test(input)) {
      const r = await apiRequest('GET', '/api/metrics');
      console.log(formatMetrics(r.metrics || {}));
      return;
    }

    if (/^(舞蹈模板|模板列表)$/.test(input)) {
      const r = await apiRequest('GET', '/api/dance/templates');
      if (Array.isArray(r) && r.length > 0) {
        r.forEach(t => console.log(`🎬 ${t.id}: ${t.name}`));
      } else {
        console.log('暂无舞蹈模板');
      }
      return;
    }

    if (/^(配乐|配乐列表|音乐)$/.test(input)) {
      const r = await apiRequest('GET', '/api/dance/music');
      if (Array.isArray(r) && r.length > 0) {
        r.forEach(m => console.log(`🎵 ${m.id}: ${m.name}`));
      } else {
        console.log('暂无配乐');
      }
      return;
    }

    // ── 视频进度 ──
    const progressMatch = input.match(/^视频进度\s+(\S+)$/);
    if (progressMatch) {
      const r = await apiRequest('GET', `/api/dance/status/${progressMatch[1]}`);
      console.log(`任务: ${r.task_id}`);
      console.log(`状态: ${r.status}`);
      console.log(`进度: ${r.progress}%`);
      if (r.video_url) console.log(`视频: ${r.video_url}`);
      if (r.error) console.log(`错误: ${r.error}`);
      return;
    }

    // ── 生成类 ──
    const tryonMatch = input.match(/^试穿\s+(\S+)\s+(\S+)$/);
    if (tryonMatch) {
      console.log('⏳ 虚拟试穿中...');
      const r = await apiRequest('POST', '/api/try-on', {
        model_image_url: tryonMatch[1],
        garment_image_url: tryonMatch[2],
        category: 'tops',
      });
      if (r.url) console.log(`✅ 试穿完成: ${BASE_URL}${r.url}`);
      else console.log(`❌ 失败: ${JSON.stringify(r)}`);
      return;
    }

    const sceneMatch = input.match(/^场景图\s+(\S+)\s+(\S+)$/);
    if (sceneMatch) {
      console.log('⏳ 场景图生成中...');
      const r = await apiRequest('POST', '/api/jimeng/compose', {
        tryon_image_url: sceneMatch[1],
        ref_image_url: sceneMatch[2],
      });
      if (r.url) console.log(`✅ 场景图完成: ${BASE_URL}${r.url}`);
      else console.log(`❌ 失败: ${JSON.stringify(r)}`);
      return;
    }

    const whiteMatch = input.match(/^白底图\s+(\S+)$/);
    if (whiteMatch) {
      console.log('⏳ 白底图生成中...');
      const r = await apiRequest('POST', '/api/jimeng/white', {
        tryon_image_url: whiteMatch[1],
      });
      if (r.url) console.log(`✅ 白底图完成: ${BASE_URL}${r.url}`);
      else console.log(`❌ 失败: ${JSON.stringify(r)}`);
      return;
    }

    const danceMatch = input.match(/^跳舞\s+(\S+)\s+(\S+)$/);
    if (danceMatch) {
      console.log('⏳ 提交跳舞视频生成...');
      const r = await apiRequest('POST', '/api/dance/generate', {
        image_url: danceMatch[1],
        dance_template_id: danceMatch[2],
        duration: 10,
        aspect_ratio: '9:16',
        quality: 'basic',
      });
      if (r.task_id) {
        console.log(`✅ 任务已提交: ${r.task_id}`);
        console.log(`查看进度: 视频进度 ${r.task_id}`);
      } else {
        console.log(`❌ 失败: ${r.message || JSON.stringify(r)}`);
      }
      return;
    }

    console.log(`未识别的指令: ${input}`);
    console.log('可用指令: 图片状态 | 指标 | 试穿 | 场景图 | 白底图 | 跳舞 | 视频进度 | 舞蹈模板 | 配乐');

  } catch (err) {
    console.log(`❌ 请求失败: ${err.message}`);
    console.log('请确认 ecom-image-optimizer 后端是否运行在 ' + BASE_URL);
  }
}

main();
