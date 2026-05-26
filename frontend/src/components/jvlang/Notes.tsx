"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { FileText, Loader2, QrCode, RefreshCw, Send, Eye, Sparkles, Clock, ImagePlus } from "lucide-react";
import { toast } from "sonner";
import {
  API_BASE,
  publishNote,
  generateNoteImages,
  generateNoteCopy,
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
  const [pinnedComment, setPinnedComment] = useState("");
  const [publishing, setPublishing] = useState(false);
  const [generatingCopy, setGeneratingCopy] = useState(false);
  const [generatingImages, setGeneratingImages] = useState(false);
  const [taskId, setTaskId] = useState("");
  const [history, setHistory] = useState<NoteHistoryItem[]>([]);
  const [agentOnline, setAgentOnline] = useState(false);
  const [loginActive, setLoginActive] = useState<boolean | null>(null);
  const [loggingIn, setLoggingIn] = useState(false);
  const [showQr, setShowQr] = useState(false);
  const [polling, setPolling] = useState(false);
  const [reviewMode, setReviewMode] = useState(false);
  const [aiImages, setAiImages] = useState<string[]>([]);
  const [productImages, setProductImages] = useState<string[]>([]);
  const [refImageFile, setRefImageFile] = useState<File | null>(null);
  const [refImagePreview, setRefImagePreview] = useState<string>("");
  const fileInputRef = useRef<HTMLInputElement>(null);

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
      const xhsNotePlatform = data.find((p: { code: string; login_active: boolean }) => p.code === "xhs_note");
      if (xhsNotePlatform) setLoginActive(xhsNotePlatform.login_active);
    } catch { /* silent */ }
  }, []);

  const checkAgent = useCallback(async () => {
    try {
      const { data } = await getAgentStatus();
      setAgentOnline(data.connected);
    } catch { setAgentOnline(false); }
  }, []);

  useEffect(() => { loadProducts(); loadHistory(); checkLogin(); checkAgent(); },
    [loadProducts, loadHistory, checkLogin, checkAgent]);

  useEffect(() => {
    if (!polling) return;
    const timer = setInterval(async () => {
      try {
        const { data } = await getPlatforms();
        const p = data.find((p: { code: string; login_active: boolean }) => p.code === "xhs_note");
        if (p?.login_active) { setLoginActive(true); setPolling(false); setShowQr(false); toast.success("创作者中心登录成功"); }
      } catch { /* keep polling */ }
    }, 4000);
    return () => clearInterval(timer);
  }, [polling]);

  const handleLogin = async () => {
    if (!agentOnline) { toast.error("本地代理未连接"); return; }
    setLoggingIn(true); setShowQr(true);
    try { await triggerLogin("xhs_note"); setPolling(true); }
    catch (err: unknown) { toast.error((err as Error).message || "登录启动失败"); setShowQr(false); }
    finally { setLoggingIn(false); }
  };

  const handleSelectProduct = (id: number) => {
    setSelectedProductId(id);
    const product = products.find((p) => p.id === id);
    if (product) {
      setTitle(product.sale_title || product.title || "");
      setTags([product.style, product.season, product.material, "童装", "上新"].filter(Boolean).map((t) => `#${t}`).join(" "));
      setContent(""); setPinnedComment(""); setAiImages([]);
      const imgs = product.main_images ? product.main_images.split(";").filter(Boolean) : [];
      setProductImages(imgs);
    }
  };

  const handleGenerateImages = async () => {
    if (!selectedProductId) { toast.error("请先选择商品"); return; }
    if (!agentOnline) { toast.error("本地代理未连接"); return; }
    setGeneratingImages(true);
    try {
      // Read ref image as base64 if uploaded
      let refImageBase64 = "";
      if (refImageFile) {
        refImageBase64 = await new Promise<string>((resolve) => {
          const r = new FileReader();
          r.onload = () => resolve((r.result as string).split(",")[1] || "");
          r.readAsDataURL(refImageFile);
        });
      }
      const { data } = await generateNoteImages(selectedProductId, refImageBase64);
      if (!data.success) { toast.error(data.error || "生图失败"); return; }
      setAiImages(data.generated || []);
      toast.success(`AI生图完成: ${data.generated?.length || 0}/${data.total} 张`);
    } catch (err: unknown) { toast.error((err as Error).message || "生图失败"); }
    finally { setGeneratingImages(false); }
  };

  const handleGenerateCopy = async () => {
    if (!selectedProductId) { toast.error("请先选择商品"); return; }
    setGeneratingCopy(true);
    try {
      const { data } = await generateNoteCopy(selectedProductId);
      if (!data.success) { toast.error(data.error || "文案生成失败"); return; }
      setTitle(data.title); setContent(data.content);
      setTags(data.tags.join(" ")); setPinnedComment(data.pinned_comment || "");
      toast.success("文案已生成 (DeepSeek-V4" + (aiImages.length > 0 ? " + 视觉分析" : "") + ")");
    } catch (err: unknown) { toast.error((err as Error).message || "文案生成失败"); }
    finally { setGeneratingCopy(false); }
  };

  const handlePublish = async (dryRun: boolean) => {
    if (!title.trim()) { toast.error("请输入标题"); return; }
    setPublishing(true);
    try {
      const images = aiImages.length > 0 ? aiImages : productImages;
      const tagList = tags.split(/[ ,]+/).filter(Boolean).map((t) => t.startsWith("#") ? t.slice(1) : t);
      let refImageBase64 = "";
      if (refImageFile) {
        refImageBase64 = await new Promise<string>((resolve) => {
          const r = new FileReader();
          r.onload = () => resolve((r.result as string).split(",")[1] || "");
          r.readAsDataURL(refImageFile);
        });
      }
      const { data } = await publishNote({
        product_id: selectedProductId || undefined,
        title: title.trim(), content: content.trim(), tags: tagList, images,
        product_name: title.trim(), dry_run: dryRun, review_seconds: reviewMode ? 300 : 0,
        ref_image_base64: refImageBase64,
      });
      setTaskId(data.task_id);
      if (reviewMode) toast.success("审查模式：浏览器填完后停留5分钟");
      else if (dryRun) toast.success("预览模式已启动");
      else toast.success(`发布任务已创建 (${data.task_id})`);

      let attempts = 0;
      const poll = setInterval(async () => {
        attempts++;
        try {
          const { data: status } = await getNoteStatus(data.task_id);
          if (status.status === "done") { clearInterval(poll); toast.success("发布成功！"); setPublishing(false); loadHistory(); }
          else if (status.status === "failed") { clearInterval(poll); toast.error(`发布失败: ${status.message}`); setPublishing(false); loadHistory(); }
          else if (attempts > 120) { clearInterval(poll); toast.error("发布超时"); setPublishing(false); }
        } catch { if (attempts > 120) { clearInterval(poll); setPublishing(false); } }
      }, 3000);
    } catch (err: unknown) { toast.error((err as Error).message || "发布失败"); setPublishing(false); }
  };

  const selectedProduct = products.find((p) => p.id === selectedProductId);

  const bgImageUrl = selectedProduct?.bg_image_url || "";

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-bold text-neutral-800">笔记发布</h2>
          <p className="text-sm text-neutral-500 mt-0.5">AI生图 → 视觉分析 → 文案 → 发布</p>
        </div>
        <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs ${
          agentOnline ? "bg-green-50 text-green-600" : "bg-red-50 text-red-400"
        }`}>
          <span className={`w-2 h-2 rounded-full ${agentOnline ? "bg-green-500" : "bg-red-300"}`} />
          {agentOnline ? "代理在线" : "代理离线"}
        </span>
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
          <button onClick={handleLogin} disabled={loggingIn || !agentOnline}
            className={`dd-button text-xs gap-2 ${loginActive ? "dd-button-soft" : ""}`}>
            {loggingIn ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> :
             loginActive ? <RefreshCw className="w-3.5 h-3.5" /> : <QrCode className="w-3.5 h-3.5" />}
            {loginActive ? "重新授权" : "扫码登录"}
          </button>
        </div>
      </div>

      {/* QR Modal */}
      {showQr && (
        <div className="dd-overlay fixed inset-0 z-50 flex items-center justify-center">
          <div className="dd-modal w-[400px] overflow-hidden">
            <div className="flex items-center justify-between px-6 py-4 border-b border-neutral-100">
              <h3 className="font-bold text-sm text-neutral-700">扫码登录创作者中心</h3>
              <button onClick={() => { setShowQr(false); setPolling(false); }} className="dd-close-button">✕</button>
            </div>
            <div className="p-6 text-center space-y-4">
              <div className="h-40 w-40 mx-auto rounded-xl border-2 border-dashed border-neutral-200 flex items-center justify-center">
                <QrCode className="w-16 h-16 text-neutral-300" />
              </div>
              <p className="text-sm text-neutral-500">浏览器已弹出，请在 Edge 中完成扫码登录</p>
              <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-blue-50 text-blue-600 text-xs">
                <Loader2 className="w-3 h-3 animate-spin" /> {polling ? "等待扫码..." : "启动中..."}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Step 1: Select Product */}
      <div className="dd-panel p-5">
        <h3 className="text-sm font-bold text-neutral-700 mb-3">① 选择商品</h3>
        <div className="flex gap-3 items-end">
          <select value={selectedProductId || ""}
            onChange={(e) => { const id = parseInt(e.target.value); if (id) handleSelectProduct(id); }}
            className="dd-input flex-1 px-3 py-2 text-sm">
            <option value="">-- 选择商品 --</option>
            {products.map((p) => (
              <option key={p.id} value={p.id}>[{p.source}] {p.title} — ¥{(parseFloat(p.price) / 10).toFixed(2)}</option>
            ))}
          </select>
        </div>
      </div>

      {/* Step 2: Images — 白底图 + 内置模特图 + 参考图 → AI生图 */}
      {selectedProductId && (
        <div className="dd-panel p-5">
          <h3 className="text-sm font-bold text-neutral-700 mb-3">② 图片</h3>

          <div className="grid grid-cols-3 gap-4 mb-4">
            {/* 白底图 */}
            <div>
              <div className="text-xs text-neutral-500 mb-2">白底图</div>
              <div className="w-16 h-20 rounded-lg border border-neutral-200 overflow-hidden bg-neutral-50">
                {bgImageUrl ? (
                  <img src={bgImageUrl} alt="" className="w-full h-full object-cover"
                    onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }} />
                ) : (
                  <div className="w-full h-full flex items-center justify-center text-[9px] text-neutral-300">暂无</div>
                )}
              </div>
            </div>

            {/* 内置模特图 */}
            <div>
              <div className="text-xs text-neutral-500 mb-2">内置模特图</div>
              <div className="w-16 h-20 rounded-lg border border-neutral-200 overflow-hidden bg-neutral-50">
                <img src={`${API_BASE}/models/model_template_girl.png`} alt="固定模特"
                  className="w-full h-full object-cover"
                  onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }} />
              </div>
            </div>

            {/* 参考图 — 用户上传 */}
            <div>
              <div className="text-xs text-neutral-500 mb-2">参考图（场景/风格）</div>
              <div onClick={() => fileInputRef.current?.click()}
                className="w-16 h-20 rounded-lg border-2 border-dashed border-blue-200 bg-blue-50/30 flex items-center justify-center cursor-pointer hover:border-blue-400 transition-colors overflow-hidden">
                {refImagePreview ? (
                  <img src={refImagePreview} alt="" className="w-full h-full object-cover" />
                ) : (
                  <span className="text-[9px] text-blue-400 text-center">点击<br/>上传</span>
                )}
              </div>
              <input ref={fileInputRef} type="file" accept="image/*" className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) {
                    setRefImageFile(f);
                    const r = new FileReader();
                    r.onload = () => setRefImagePreview(r.result as string);
                    r.readAsDataURL(f);
                  }
                }} />
            </div>
          </div>

          <button onClick={handleGenerateImages} disabled={generatingImages || !agentOnline}
            className="dd-button text-xs gap-2 disabled:opacity-50 mb-3">
            {generatingImages ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ImagePlus className="w-3.5 h-3.5" />}
            {generatingImages ? "API易生图中..." : "AI 生成模特穿搭图"}
          </button>

          {/* AI generated images */}
          {aiImages.length > 0 && (
            <div>
              <div className="text-xs text-neutral-500 mb-2">AI 穿搭图 ({aiImages.length} 张)</div>
              <div className="flex gap-2 flex-wrap">
                {aiImages.map((img, i) => (
                  <div key={i} className="relative w-20 h-24 rounded-lg border-2 border-green-200 overflow-hidden bg-green-50">
                    <img src={img.startsWith("http") ? img : `/api/file/${encodeURIComponent(img)}`} alt=""
                      className="w-full h-full object-cover"
                      onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }} />
                    <span className="absolute bottom-0 right-0 bg-green-500 text-white text-[8px] px-1 rounded-tl">AI</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Step 3: Copywriting */}
      {selectedProductId && (
        <div className="dd-panel p-5">
          <h3 className="text-sm font-bold text-neutral-700 mb-3">③ 文案</h3>

          <button onClick={handleGenerateCopy} disabled={generatingCopy}
            className="dd-button text-xs gap-2 disabled:opacity-50 mb-4">
            {generatingCopy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
            AI 生成文案{aiImages.length > 0 ? " (视觉分析AI生图)" : ""}
          </button>

          <div className="space-y-3">
            <div>
              <label className="block text-xs font-medium text-neutral-500 mb-1">标题 <span className="text-red-400">*</span></label>
              <input type="text" value={title} onChange={(e) => setTitle(e.target.value)}
                className="dd-input w-full px-3 py-2 text-sm" maxLength={30} />
            </div>
            <div>
              <label className="block text-xs font-medium text-neutral-500 mb-1">正文</label>
              <textarea value={content} onChange={(e) => setContent(e.target.value)}
                className="dd-input w-full px-3 py-2 text-sm min-h-[100px] resize-y" maxLength={600} />
            </div>
            <div>
              <label className="block text-xs font-medium text-neutral-500 mb-1">标签</label>
              <input type="text" value={tags} onChange={(e) => setTags(e.target.value)}
                className="dd-input w-full px-3 py-2 text-sm" />
            </div>
            {pinnedComment && (
              <div className="p-3 rounded-lg bg-amber-50 border border-amber-100">
                <span className="text-[10px] font-medium text-amber-500 bg-amber-100 px-1.5 py-0.5 rounded">置顶评论</span>
                <p className="text-xs text-amber-800 mt-1">{pinnedComment}</p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Step 4: Publish */}
      {selectedProductId && (
        <div className="dd-panel p-5">
          <h3 className="text-sm font-bold text-neutral-700 mb-3">④ 发布</h3>

          <label className="flex items-center gap-2 cursor-pointer select-none mb-4">
            <div onClick={() => setReviewMode(!reviewMode)}
              className={`relative w-9 h-5 rounded-full transition-colors ${reviewMode ? "bg-amber-400" : "bg-neutral-200"}`}>
              <div className={`absolute top-0.5 w-4 h-4 rounded-full bg-white shadow transition-all ${reviewMode ? "left-4" : "left-0.5"}`} />
            </div>
            <span className="text-xs text-neutral-500 flex items-center gap-1">
              <Clock className="w-3 h-3" />审查模式（停留5分钟不发布）
            </span>
          </label>

          <div className="flex gap-3">
            <button onClick={() => handlePublish(true)} disabled={publishing || !title.trim()}
              className="dd-button-soft flex-1 gap-2 disabled:opacity-50">
              <Eye className="w-4 h-4" />预览(不发布)
            </button>
            <button onClick={() => handlePublish(false)} disabled={publishing || !title.trim()}
              className="dd-button flex-1 gap-2 disabled:opacity-50">
              {publishing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              {reviewMode ? "填充并审查" : "立即发布"}
            </button>
          </div>
          {taskId && publishing && (
            <p className="text-xs text-blue-500 text-center mt-2">发布中... task_id: {taskId}</p>
          )}
        </div>
      )}

      {/* History */}
      <div className="dd-panel p-6">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-bold text-neutral-700">发布历史</h3>
          <button onClick={loadHistory} className="text-xs text-[#4158d0] hover:underline">刷新</button>
        </div>
        {history.length === 0 ? (
          <p className="text-sm text-neutral-400 text-center py-8">暂无发布记录</p>
        ) : (
          <div className="dd-table">
            <table className="w-full text-sm">
              <thead><tr><th className="px-3 py-2 text-left text-xs">时间</th><th className="px-3 py-2 text-left text-xs">标题</th><th className="px-3 py-2 text-left text-xs">状态</th><th className="px-3 py-2 text-left text-xs">链接</th></tr></thead>
              <tbody>
                {history.map((item) => (
                  <tr key={item.task_id}>
                    <td className="px-3 py-2 text-neutral-500 text-xs">{item.published_at ? new Date(item.published_at).toLocaleString("zh-CN") : "-"}</td>
                    <td className="px-3 py-2 font-medium text-neutral-800 text-xs max-w-[240px] truncate">{item.title || "-"}</td>
                    <td className="px-3 py-2"><span className={`dd-badge text-[11px] ${item.success ? "dd-badge-gradient" : "dd-badge-error"}`}>{item.success ? "成功" : "失败"}</span></td>
                    <td className="px-3 py-2 text-xs">{item.url ? <a href={item.url} target="_blank" rel="noreferrer" className="text-[#4158d0] hover:underline">查看</a> : <span className="text-neutral-400">-</span>}</td>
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
