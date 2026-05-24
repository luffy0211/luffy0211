"use client";

import { useCallback, useEffect, useState } from "react";
import { FileText, Loader2, QrCode, RefreshCw, Send, Eye } from "lucide-react";
import { toast } from "sonner";
import {
  publishNote,
  getNoteHistory,
  getNoteStatus,
  getProducts,
  getPlatforms,
  triggerLogin,
  getAgentStatus,
  type Product,
  type NoteHistoryItem,
} from "@/lib/jvlang-api";

export default function Notes() {
  const [products, setProducts] = useState<Product[]>([]);
  const [selectedProductId, setSelectedProductId] = useState<number | null>(null);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [tags, setTags] = useState("");
  const [publishing, setPublishing] = useState(false);
  const [taskId, setTaskId] = useState("");
  const [history, setHistory] = useState<NoteHistoryItem[]>([]);
  const [agentOnline, setAgentOnline] = useState(false);
  const [loginActive, setLoginActive] = useState<boolean | null>(null);
  const [loggingIn, setLoggingIn] = useState(false);
  const [showQr, setShowQr] = useState(false);
  const [polling, setPolling] = useState(false);

  const loadProducts = useCallback(async () => {
    try {
      const { data } = await getProducts({ limit: 100, status: "crawled" });
      setProducts(data.items || []);
    } catch { /* silent */ }
  }, []);

  const loadHistory = useCallback(async () => {
    try {
      const { data } = await getNoteHistory();
      setHistory(data.items || []);
    } catch { /* silent */ }
  }, []);

  const checkLogin = useCallback(async () => {
    try {
      const { data } = await getPlatforms();
      // xhs_note is checked as part of platforms, look for login_active on it
      // The platforms endpoint returns all platforms including xhs_note if registered
      const xhsNotePlatform = data.find((p: { code: string; login_active: boolean }) => p.code === "xhs_note");
      if (xhsNotePlatform) {
        setLoginActive(xhsNotePlatform.login_active);
      }
    } catch { /* silent */ }
  }, []);

  const checkAgent = useCallback(async () => {
    try {
      const { data } = await getAgentStatus();
      setAgentOnline(data.connected);
    } catch {
      setAgentOnline(false);
    }
  }, []);

  useEffect(() => {
    loadProducts();
    loadHistory();
    checkLogin();
    checkAgent();
  }, [loadProducts, loadHistory, checkLogin, checkAgent]);

  // Poll login status when waiting
  useEffect(() => {
    if (!polling) return;
    const timer = setInterval(async () => {
      try {
        const { data } = await getPlatforms();
        const p = data.find((p: { code: string; login_active: boolean }) => p.code === "xhs_note");
        if (p?.login_active) {
          setLoginActive(true);
          setPolling(false);
          setShowQr(false);
          toast.success("创作者中心登录成功");
        }
      } catch { /* keep polling */ }
    }, 4000);
    return () => clearInterval(timer);
  }, [polling]);

  const handleLogin = async () => {
    if (!agentOnline) {
      toast.error("本地代理未连接，请先启动代理程序");
      return;
    }
    setLoggingIn(true);
    setShowQr(true);
    try {
      await triggerLogin("xhs_note");
      setPolling(true);
    } catch (err: unknown) {
      toast.error((err as Error).message || "登录启动失败");
      setShowQr(false);
    } finally {
      setLoggingIn(false);
    }
  };

  const handleSelectProduct = (id: number) => {
    setSelectedProductId(id);
    const product = products.find((p) => p.id === id);
    if (product) {
      setTitle(product.title || "");
      setTags([product.style, product.season, product.material, "童装", "上新"]
        .filter(Boolean)
        .map((t) => `#${t}`)
        .join(" "));
      setContent("");
    }
  };

  const handlePublish = async (dryRun: boolean) => {
    if (!title.trim()) {
      toast.error("请输入标题");
      return;
    }
    setPublishing(true);
    try {
      const images: string[] = [];
      if (selectedProductId) {
        const product = products.find((p) => p.id === selectedProductId);
        if (product?.main_images) {
          product.main_images.split(";").forEach((p) => {
            if (p.trim()) images.push(p.trim());
          });
        }
      }
      const tagList = tags.split(/[ ,]+/).filter(Boolean).map((t) =>
        t.startsWith("#") ? t.slice(1) : t
      );

      const { data } = await publishNote({
        product_id: selectedProductId || undefined,
        title: title.trim(),
        content: content.trim(),
        tags: tagList,
        images,
        product_name: title.trim(),
        dry_run: dryRun,
      });
      setTaskId(data.task_id);
      if (dryRun) {
        toast.success("预览模式已启动，请查看弹出的浏览器");
      } else {
        toast.success(`笔记发布任务已创建 (${data.task_id})`);
      }
      // Poll for result
      let attempts = 0;
      const poll = setInterval(async () => {
        attempts++;
        try {
          const { data: status } = await getNoteStatus(data.task_id);
          if (status.status === "done") {
            clearInterval(poll);
            toast.success("笔记发布成功！");
            setPublishing(false);
            loadHistory();
          } else if (status.status === "failed") {
            clearInterval(poll);
            toast.error(`发布失败: ${status.message}`);
            setPublishing(false);
            loadHistory();
          } else if (attempts > 120) {
            clearInterval(poll);
            toast.error("发布超时，请检查浏览器");
            setPublishing(false);
          }
        } catch {
          if (attempts > 120) {
            clearInterval(poll);
            setPublishing(false);
          }
        }
      }, 3000);
    } catch (err: unknown) {
      toast.error((err as Error).message || "发布失败");
      setPublishing(false);
    }
  };

  const selectedProduct = products.find((p) => p.id === selectedProductId);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-bold text-neutral-800">笔记发布</h2>
          <p className="text-sm text-neutral-500 mt-0.5">全自动发布小红书图文笔记</p>
        </div>
        <div className="flex items-center gap-3 text-xs">
          <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full ${
            agentOnline ? "bg-green-50 text-green-600" : "bg-red-50 text-red-400"
          }`}>
            <span className={`w-2 h-2 rounded-full ${agentOnline ? "bg-green-500" : "bg-red-300"}`} />
            {agentOnline ? "代理在线" : "代理离线"}
          </span>
        </div>
      </div>

      {/* Login Card */}
      <div className="dd-panel p-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-4">
            <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-red-400 to-pink-500 flex items-center justify-center">
              <FileText className="w-5 h-5 text-white" />
            </div>
            <div>
              <div className="font-bold text-neutral-800 text-sm">小红书创作者中心</div>
              <div className="text-xs text-neutral-400 mt-0.5">
                {loginActive === null ? "检查中..." : loginActive ? "已授权" : "未登录"}
              </div>
            </div>
          </div>
          <button
            onClick={handleLogin}
            disabled={loggingIn || !agentOnline}
            className={`dd-button text-xs gap-2 ${loginActive ? "dd-button-soft" : ""}`}
          >
            {loggingIn ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> :
             loginActive ? <RefreshCw className="w-3.5 h-3.5" /> :
             <QrCode className="w-3.5 h-3.5" />}
            {loginActive ? "重新授权" : "扫码登录"}
          </button>
        </div>
      </div>

      {/* QR Modal */}
      {showQr && (
        <div className="dd-overlay fixed inset-0 z-50 flex items-center justify-center">
          <div className="dd-modal w-[400px] overflow-hidden">
            <div className="flex items-center justify-between px-6 py-4 border-b border-neutral-100 bg-gradient-to-r from-[rgba(65,88,208,0.05)] to-[rgba(200,80,192,0.04)]">
              <h3 className="font-bold text-sm text-neutral-700">扫码登录创作者中心</h3>
              <button onClick={() => { setShowQr(false); setPolling(false); }} className="dd-close-button">✕</button>
            </div>
            <div className="p-6 text-center space-y-4">
              <div className="h-40 w-40 mx-auto rounded-xl border-2 border-dashed border-neutral-200 flex items-center justify-center">
                <QrCode className="w-16 h-16 text-neutral-300" />
              </div>
              <p className="text-sm text-neutral-500">
                浏览器已弹出，请在 Edge 中完成扫码登录
              </p>
              <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-blue-50 text-blue-600 text-xs">
                <Loader2 className="w-3 h-3 animate-spin" />
                {polling ? "等待扫码..." : "启动中..."}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Publish Form */}
      <div className="dd-panel p-6">
        <h3 className="text-sm font-bold text-neutral-700 mb-4">发布笔记</h3>

        <div className="space-y-4">
          {/* Product selector */}
          <div>
            <label className="block text-xs font-medium text-neutral-500 mb-1.5">选择商品（可选）</label>
            <select
              value={selectedProductId || ""}
              onChange={(e) => {
                const id = parseInt(e.target.value);
                if (id) handleSelectProduct(id);
              }}
              className="dd-input w-full px-3 py-2 text-sm"
            >
              <option value="">-- 手动输入 --</option>
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  [{p.source}] {p.title} — ¥{(parseFloat(p.price) / 10).toFixed(2)}
                </option>
              ))}
            </select>
          </div>

          {/* Title */}
          <div>
            <label className="block text-xs font-medium text-neutral-500 mb-1.5">标题 <span className="text-red-400">*</span></label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="dd-input w-full px-3 py-2 text-sm"
              placeholder="8-20字，标题要有品类词+卖点钩子"
              maxLength={30}
            />
          </div>

          {/* Content */}
          <div>
            <label className="block text-xs font-medium text-neutral-500 mb-1.5">正文</label>
            <textarea
              value={content}
              onChange={(e) => setContent(e.target.value)}
              className="dd-input w-full px-3 py-2 text-sm min-h-[120px] resize-y"
              placeholder="50-300字，信息密度高，面料/版型/尺码/做工"
              maxLength={500}
            />
          </div>

          {/* Tags */}
          <div>
            <label className="block text-xs font-medium text-neutral-500 mb-1.5">标签（空格或逗号分隔）</label>
            <input
              type="text"
              value={tags}
              onChange={(e) => setTags(e.target.value)}
              className="dd-input w-full px-3 py-2 text-sm"
              placeholder="#童装 #夏季上新 #法式风格"
            />
          </div>

          {/* Image preview */}
          {selectedProduct?.main_images && (
            <div>
              <label className="block text-xs font-medium text-neutral-500 mb-1.5">商品图片</label>
              <div className="flex gap-2 flex-wrap">
                {selectedProduct.main_images.split(";").filter(Boolean).slice(0, 6).map((img, i) => (
                  <img
                    key={i}
                    src={`/api/file/${encodeURIComponent(img.trim())}`}
                    alt=""
                    className="w-16 h-20 object-cover rounded-lg border border-neutral-200"
                    onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }}
                  />
                ))}
              </div>
            </div>
          )}

          {/* Buttons */}
          <div className="flex gap-3 pt-2">
            <button
              onClick={() => handlePublish(true)}
              disabled={publishing || !title.trim()}
              className="dd-button-soft flex-1 gap-2 disabled:opacity-50"
            >
              <Eye className="w-4 h-4" />
              预览(不发布)
            </button>
            <button
              onClick={() => handlePublish(false)}
              disabled={publishing || !title.trim()}
              className="dd-button flex-1 gap-2 disabled:opacity-50"
            >
              {publishing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              立即发布
            </button>
          </div>
          {taskId && publishing && (
            <p className="text-xs text-blue-500 text-center">发布中... task_id: {taskId}</p>
          )}
        </div>
      </div>

      {/* History */}
      <div className="dd-panel p-6">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-bold text-neutral-700">发布历史</h3>
          <button onClick={loadHistory} className="text-xs text-[#4158d0] hover:underline">
            刷新
          </button>
        </div>

        {history.length === 0 ? (
          <p className="text-sm text-neutral-400 text-center py-8">暂无发布记录</p>
        ) : (
          <div className="dd-table">
            <table className="w-full text-sm">
              <thead>
                <tr>
                  <th className="px-3 py-2 text-left text-xs">时间</th>
                  <th className="px-3 py-2 text-left text-xs">标题</th>
                  <th className="px-3 py-2 text-left text-xs">状态</th>
                  <th className="px-3 py-2 text-left text-xs">链接</th>
                </tr>
              </thead>
              <tbody>
                {history.map((item) => (
                  <tr key={item.task_id}>
                    <td className="px-3 py-2 text-neutral-500 text-xs">
                      {item.published_at ? new Date(item.published_at).toLocaleString("zh-CN") : "-"}
                    </td>
                    <td className="px-3 py-2 font-medium text-neutral-800 text-xs max-w-[240px] truncate">
                      {item.title || "-"}
                    </td>
                    <td className="px-3 py-2">
                      <span className={`dd-badge text-[11px] ${
                        item.success ? "dd-badge-gradient" : "dd-badge-error"
                      }`}>
                        {item.success ? "成功" : "失败"}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-xs">
                      {item.url ? (
                        <a href={item.url} target="_blank" rel="noreferrer" className="text-[#4158d0] hover:underline">
                          查看
                        </a>
                      ) : (
                        <span className="text-neutral-400">-</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
