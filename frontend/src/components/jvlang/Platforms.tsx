import { useEffect, useRef, useState } from 'react';
import { CheckCircle2, RefreshCw, Loader2, Download, WifiOff, Wifi, Monitor, Trash2 } from 'lucide-react';
import { AGENT_DOWNLOAD_URL, getDevices, getAgentStatus, claimDevice, deleteDevice, type Device } from '@/lib/jvlang-api';
import { toast } from '@/lib/toast';

export default function Platforms() {
  const [agentStatus, setAgentStatus] = useState<'checking' | 'online' | 'offline'>('checking');
  const [devices, setDevices] = useState<Device[]>([]);
  const [pairCode, setPairCode] = useState('');
  const [claiming, setClaiming] = useState(false);
  const [claimMsg, setClaimMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const pairInputRef = useRef<HTMLInputElement>(null);

  const checkAgent = () => {
    getAgentStatus()
      .then(({ data: d }) => setAgentStatus(d.connected ? 'online' : 'offline'))
      .catch(() => setAgentStatus('offline'));
  };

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

  const init = async () => {
    await checkAgent();
    await loadDevices();
  };

  useEffect(() => { init(); }, []);

  return (
    <div className="space-y-6">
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
            <a href={AGENT_DOWNLOAD_URL} download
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
    </div>
  );
}
