import { useEffect, useRef, useState } from 'react';
import { CheckCircle2, XCircle, RefreshCw, QrCode, Loader2, MessageCircle, BookHeart, ShoppingBag, X, Download, WifiOff, Wifi, Monitor, Trash2 } from 'lucide-react';
import { API_BASE, getPlatforms, triggerLogin, getDevices, claimDevice, deleteDevice, apiUrl, type Platform, type Device } from '@/lib/luffy-api';
import { toast } from '@/lib/toast';

const PLATFORM_ICONS: Record<string, typeof MessageCircle> = {
  weixin: MessageCircle,
  shipinhao: MessageCircle,
  xhs: BookHeart,
  doudian: ShoppingBag,
  taobao: ShoppingBag,
  qianniu: ShoppingBag,
};

const ICON_COLORS: Record<string, { bg: string; fg: string }> = {
  weixin: { bg: 'bg-gradient-to-br from-green-100 to-emerald-50', fg: 'text-green-600' },
  shipinhao: { bg: 'bg-gradient-to-br from-green-100 to-emerald-50', fg: 'text-green-600' },
  xhs: { bg: 'bg-gradient-to-br from-red-100 to-pink-50', fg: 'text-red-500' },
  doudian: { bg: 'bg-gradient-to-br from-slate-100 to-indigo-50', fg: 'text-[#4158d0]' },
  taobao: { bg: 'bg-gradient-to-br from-orange-100 to-pink-50', fg: 'text-orange-600' },
  qianniu: { bg: 'bg-gradient-to-br from-amber-100 to-orange-50', fg: 'text-amber-600' },
  '3e3e': { bg: 'bg-gradient-to-br from-indigo-100 to-purple-50', fg: 'text-[#4158d0]' },
};

export default function Platforms() {
  const [platforms, setPlatforms] = useState<Platform[]>([]);
  const [loading, setLoading] = useState<string | null>(null);
  const [qrModal, setQrModal] = useState<Platform | null>(null);
  const [agentStatus, setAgentStatus] = useState<'checking' | 'online' | 'offline'>('checking');
  const [pollingCode, setPollingCode] = useState<string | null>(null);
  // 设备绑定
  const [devices, setDevices] = useState<Device[]>([]);
  const [pairCode, setPairCode] = useState('');
  const [claiming, setClaiming] = useState(false);
  const [claimMsg, setClaimMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const pairInputRef = useRef<HTMLInputElement>(null);

  const load = async () => {
    try {
      const res = await getPlatforms();
      setPlatforms(res.data);
      return res.data as Platform[];
    } catch { return []; }
  };

  const checkAgent = () => {
    fetch(apiUrl('/api/luffy/agent/status'), { signal: AbortSignal.timeout(5000) })
      .then(r => r.json())
      .then((d: { connected: boolean }) => setAgentStatus(d.connected ? 'online' : 'offline'))
      .catch(() => setAgentStatus('offline'));
  };

  // 登录后轮询：每 4 秒刷一次，直到目标平台变成 login_active 或超时（2分钟）
  useEffect(() => {
    if (!pollingCode) return;
    let attempts = 0;
    const MAX = 30; // 30 × 4s = 120s
    const timer = setInterval(async () => {
      attempts++;
      const list = await load();
      const target = list.find((p: Platform) => p.code === pollingCode);
      if (target?.login_active || attempts >= MAX) {
        setPollingCode(null);
        setQrModal(null);
        clearInterval(timer);
      }
    }, 4000);
    return () => clearInterval(timer);
  }, [pollingCode]);

  const loadDevices = async () => {
    try { setDevices((await getDevices()).data); } catch { /* */ }
  };

  const handleClaim = async () => {
    const code = pairCode.trim().toUpperCase();
    if (code.length < 4) return;
    setClaiming(true); setClaimMsg(null);
    try {
      const res = await claimDevice(code);
      setClaimMsg({ ok: true, text: `已绑定「${res.data.machine_name || res.data.agent_id}」` });
      setPairCode('');
      await loadDevices();
      checkAgent();
    } catch {
      setClaimMsg({ ok: false, text: '配对码无效或已过期，请重试' });
    }
    setClaiming(false);
  };

  const handleDeleteDevice = async (agentId: string) => {
    try {
      await deleteDevice(agentId);
      toast.success('设备已解绑');
      await loadDevices();
      checkAgent();
    } catch {
      toast.error('解绑失败，请重试');
    }
  };

  useEffect(() => {
    let mounted = true;
    const run = async () => {
      await load();
      if (!mounted) return;
      await checkAgent();
      if (!mounted) return;
      await loadDevices();
    };
    run();
    return () => { mounted = false; };
  }, []);

  const handleLogin = async (p: Platform) => {
    setQrModal(p);
    setLoading(p.code);
    try {
      await triggerLogin(p.code);
    } catch {
      toast.error('代理未连接，请先下载并运行 luffy-agent.exe');
      setQrModal(null);
    }
    setLoading(null);
    // 开始轮询等待扫码完成
    setPollingCode(p.code);
  };

  return (
    <div className="space-y-6">

      {/* 代理状态 + 设备管理 */}
      <div className="rounded-2xl border border-[rgba(199,210,254,0.6)] bg-white p-5 space-y-4">
        {/* 状态行 */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            {agentStatus === 'online'
              ? <><Wifi size={16} className="text-green-500" /><span className="text-sm font-bold text-green-700">本地代理已连接</span></>
              : agentStatus === 'offline'
              ? <><WifiOff size={16} className="text-amber-500" /><span className="text-sm font-bold text-amber-700">本地代理未连接</span></>
              : <><Loader2 size={16} className="animate-spin text-gray-400" /><span className="text-sm text-gray-400">检测中...</span></>}
          </div>
          <div className="flex items-center gap-2">
            <a href={`${API_BASE}/downloads/luffy-agent.exe`} download
              className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(199,210,254,0.8)] px-3 py-1.5 text-xs font-bold text-[#4158d0] hover:bg-[rgba(65,88,208,0.06)] transition">
              <Download size={13} /> 下载代理
            </a>
            <button onClick={() => { checkAgent(); loadDevices(); }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(199,210,254,0.8)] px-3 py-1.5 text-xs text-gray-500 hover:bg-gray-50 transition">
              <RefreshCw size={13} /> 刷新
            </button>
          </div>
        </div>

        {/* 已绑定设备列表 */}
        {devices.length > 0 && (
          <div className="space-y-2">
            <div className="text-xs font-bold text-gray-400 uppercase tracking-wide">已绑定设备</div>
            {devices.map(d => (
              <div key={d.agent_id} className="flex items-center justify-between rounded-xl bg-[rgba(65,88,208,0.04)] px-4 py-2.5">
                <div className="flex items-center gap-2">
                  <Monitor size={15} className="text-[#4158d0]" />
                  <span className="text-sm font-medium">{d.machine_name || d.agent_id}</span>
                  <span className="text-[10px] text-gray-400">{d.agent_id.slice(0, 8)}...</span>
                </div>
                <button onClick={() => handleDeleteDevice(d.agent_id)}
                  className="rounded-lg p-1.5 text-gray-400 hover:bg-red-50 hover:text-red-500 transition">
                  <Trash2 size={14} />
                </button>
              </div>
            ))}
          </div>
        )}

        {/* 绑定新设备 */}
        <div className="border-t border-[rgba(199,210,254,0.4)] pt-4">
          <div className="text-xs font-bold text-gray-400 uppercase tracking-wide mb-2">绑定新设备</div>
          <div className="text-xs text-gray-400 mb-3">
            新电脑下载代理并运行后，会显示 6 位配对码，在此输入完成绑定
          </div>
          <div className="flex gap-2">
            <input
              ref={pairInputRef}
              value={pairCode}
              onChange={e => { setPairCode(e.target.value.toUpperCase()); setClaimMsg(null); }}
              onKeyDown={e => e.key === 'Enter' && handleClaim()}
              placeholder="输入配对码（如 A3X9K2）"
              maxLength={8}
              className="flex-1 rounded-xl border border-[rgba(199,210,254,0.8)] bg-white px-3 py-2 text-sm font-mono tracking-widest focus:outline-none focus:ring-2 focus:ring-[rgba(65,88,208,0.3)]"
            />
            <button onClick={handleClaim} disabled={claiming || pairCode.length < 4}
              className="dd-button px-4 gap-1.5 disabled:opacity-50">
              {claiming ? <Loader2 size={15} className="animate-spin" /> : <CheckCircle2 size={15} />}
              绑定
            </button>
          </div>
          {claimMsg && (
            <div className={`mt-2 text-xs font-medium ${claimMsg.ok ? 'text-green-600' : 'text-red-500'}`}>
              {claimMsg.ok ? '✓ ' : '✗ '}{claimMsg.text}
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-4 gap-6">
        {platforms.map((p) => {
          const Icon = PLATFORM_ICONS[p.code] || ShoppingBag;
          const colors = ICON_COLORS[p.code] || { bg: 'bg-gradient-to-br from-indigo-100 to-purple-50', fg: 'text-[#4158d0]' };
          const expired = !p.login_active;

          return (
            <div
              key={p.code}
              className={`dd-card relative flex flex-col overflow-hidden transition hover:-translate-y-0.5 hover:shadow-[0_14px_34px_rgba(65,88,208,0.12)] ${
                expired ? 'border-red-200' : ''
              }`}
            >
              {expired && (
                <div className="absolute right-0 top-0 rounded-bl-lg bg-red-500 px-3 py-1 text-[10px] font-bold text-white shadow">
                  未登录
                </div>
              )}

              <div className="flex items-center gap-3 border-b border-[rgba(199,210,254,0.55)] bg-gradient-to-r from-[rgba(65,88,208,0.06)] to-[rgba(200,80,192,0.05)] p-5">
                <div className={`flex h-12 w-12 items-center justify-center rounded-2xl ${colors.bg}`}>
                  <Icon size={24} className={colors.fg} />
                </div>
                <div className="text-lg font-black text-neutral-800">{p.name}</div>
              </div>

              <div className="p-5 flex-1 space-y-4">
                <div>
                  <div className="text-xs text-gray-400 mb-1">当前状态</div>
                  {p.login_active ? (
                    <span className="dd-badge dd-badge-success w-max">
                      <CheckCircle2 size={12} /> 授权有效
                    </span>
                  ) : (
                    <span className="dd-badge dd-badge-danger w-max">
                      <XCircle size={12} /> 登录已过期
                    </span>
                  )}
                </div>
                <div>
                  <div className="text-xs text-gray-400 mb-1">上次授权时间</div>
                  <div className="text-sm font-medium text-gray-700">
                    {p.last_login ? new Date(p.last_login).toLocaleString('zh-CN') : '从未登录'}
                  </div>
                </div>
              </div>

              <div className="p-5 pt-0 mt-auto">
                {p.login_active ? (
                  <button
                    onClick={() => handleLogin(p)}
                    className="dd-button-soft w-full gap-2"
                  >
                    <RefreshCw size={16} /> 重新授权
                  </button>
                ) : (
                  <button
                    onClick={() => handleLogin(p)}
                    className="dd-button w-full gap-2"
                  >
                    <QrCode size={16} /> 扫码登录
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* QR Code Login Modal */}
      {qrModal && (
        <div className="dd-overlay fixed inset-0 z-50 flex items-center justify-center">
          <div className="dd-modal relative w-[400px] overflow-hidden">
            <div className="absolute top-4 right-4">
              <button onClick={() => setQrModal(null)} className="dd-close-button">
                <X size={20} />
              </button>
            </div>
            <div className="p-8 pt-10 flex flex-col items-center">
              <div className={`w-12 h-12 ${ICON_COLORS[qrModal.code]?.bg || 'bg-gradient-to-br from-indigo-100 to-purple-50'} rounded-full flex items-center justify-center mb-4`}>
                {(() => { const I = PLATFORM_ICONS[qrModal.code] || ShoppingBag; return <I size={24} className={ICON_COLORS[qrModal.code]?.fg || 'text-[#4158d0]'} />; })()}
              </div>
              <h3 className="font-bold text-xl mb-1">登录 {qrModal.name}</h3>
              <p className="text-sm text-gray-500 mb-6 text-center">请在弹出的浏览器窗口中完成扫码登录</p>

              <div className="mb-6 flex h-48 w-48 flex-col items-center justify-center rounded-2xl border-2 border-dashed border-[rgba(199,210,254,0.9)] bg-gradient-to-br from-white to-[#f6f4ff]">
                <QrCode size={40} className="mb-2 text-[#756aff]/45" />
                <span className="text-xs text-gray-400">浏览器已弹出...</span>
              </div>

              <div className="dd-badge dd-badge-info flex items-center gap-2 px-4 py-2 text-sm">
                {loading === qrModal.code ? (
                  <><Loader2 size={16} className="animate-spin" /> 正在启动登录...</>
                ) : pollingCode === qrModal.code ? (
                  <><Loader2 size={16} className="animate-spin" /> 等待扫码，完成后自动关闭...</>
                ) : (
                  <><CheckCircle2 size={16} /> 登录流程已启动</>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
