"use client";

import { useCallback, useEffect, useState } from "react";
import { Ban, Sparkles, Trash2, CheckCircle, XCircle, Camera } from "lucide-react";
import { toast } from "sonner";
import {
  createBatchImageTask, getBatchImageTasks, deleteBatchImageTask, cancelBatchImageTask,
  type BatchImageTask, type BatchImageJob, type CreateBatchImageBody,
} from "@/lib/jvlang-api";
import { statusBadge } from "@/lib/task-utils";

const DEFAULT_PROMPT = [
  "IMAGE 1 is the clothing to wear. IMAGE 2 is the child model. IMAGE 3 is the scene to keep.",
  "Dress the child model from IMAGE 2 in the exact clothing from IMAGE 1.",
  "The clothing must be reproduced EXACTLY — identical colors, identical patterns, identical fabric texture,",
  "identical collar, identical sleeves, identical every detail. Do not change, add, or remove anything from IMAGE 1.",
  "Place the child model from IMAGE 2 into the exact scene from IMAGE 3.",
  "Copy the pose, body angle, posture, and composition from IMAGE 3 exactly — only swap the person.",
  "Keep IMAGE 3 background, lighting direction, shadow positions, color tone, and environment exactly the same.",
  "The child model is a young East Asian girl, age 5-7, round soft cheeks, bright eyes,",
  "long dark hair, natural child proportions, visible skin texture.",
  "Photorealistic children's fashion e-commerce photo. Real photo, not CGI.",
  "Natural skin texture, no watermarks, no text, no logos, no plastic skin, no AI artifacts.",
].join(" ");

export function BatchImagePanel() {
  const [tasks, setTasks] = useState<BatchImageTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const [clothingFolder, setClothingFolder] = useState("");
  const [modelPath, setModelPath] = useState("");
  const [refFolder, setRefFolder] = useState("");
  const [prompt, setPrompt] = useState(DEFAULT_PROMPT);
  const [allRefs, setAllRefs] = useState(false);
  const [perItem, setPerItem] = useState(1);
  const [concurrency, setConcurrency] = useState(5);

  const load = useCallback(() => {
    getBatchImageTasks({ page_size: 50 })
      .then(r => setTasks(r.data.items))
      .catch(() => toast.error("加载失败"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    const hasActive = tasks.some(t => t.status === "pending" || t.status === "running");
    if (!hasActive) return;
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [tasks, load]);

  const handleCreate = async () => {
    if (!clothingFolder.trim()) { toast.error("请填写衣服图片文件夹路径"); return; }
    if (!modelPath.trim()) { toast.error("请填写模特图路径"); return; }

    setCreating(true);
    try {
      const body: CreateBatchImageBody = {
        clothing_folder: clothingFolder.trim(),
        model_path: modelPath.trim(),
        ref_folder: refFolder.trim(),
        prompt: prompt.trim() || DEFAULT_PROMPT,
        all_refs: allRefs,
        per_item: allRefs ? 1 : perItem,
        concurrency: concurrency,
        retries: 2,
        timeout: 180,
      };
      await createBatchImageTask(body);
      toast.success("批量生图任务已创建");
      load();
    } catch (e: any) {
      toast.error(e.message || "创建失败");
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await deleteBatchImageTask(id);
      toast.success("已删除");
      load();
    } catch (e: any) {
      toast.error(e.message || "删除失败");
    }
  };

  const handleCancel = async (id: number) => {
    try {
      await cancelBatchImageTask(id);
      toast.success("已取消");
      load();
    } catch (e: any) {
      toast.error(e.message || "取消失败");
    }
  };

  const parseJobs = (resultJson: string): BatchImageJob[] => {
    try { return JSON.parse(resultJson || "{}").jobs || []; } catch { return []; }
  };

  const parseResult = (resultJson: string): { total: number; success: number; failed: number } | null => {
    try { return JSON.parse(resultJson || "{}"); } catch { return null; }
  };

  const parseConfig = (configJson: string): CreateBatchImageBody | null => {
    try { return JSON.parse(configJson || "{}"); } catch { return null; }
  };

  return (
    <div className="h-full overflow-y-auto space-y-4 p-4">

      {/* Create form */}
      <div className="dd-panel p-5 space-y-4">
        <div className="flex items-center gap-2">
          <Camera className="w-5 h-5 text-[#4158d0]" />
          <h2 className="text-base font-bold text-neutral-800">批量 AI 模特生图</h2>
        </div>
        <p className="text-xs text-neutral-400">
          三图模式：衣服(IMAGE1) + 模特(IMAGE2) + 场景参考(IMAGE3) 生成换装效果图。需代理连接。
        </p>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-medium text-neutral-600 mb-1">
              衣服图片文件夹 <span className="text-red-400">*</span>
            </label>
            <input type="text" value={clothingFolder} onChange={e => setClothingFolder(e.target.value)}
              placeholder="C:\Users\...\clothes" className="dd-input w-full px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-medium text-neutral-600 mb-1">
              模特图路径 <span className="text-red-400">*</span>
            </label>
            <input type="text" value={modelPath} onChange={e => setModelPath(e.target.value)}
              placeholder="C:\Users\...\model.png" className="dd-input w-full px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-medium text-neutral-600 mb-1">参考场景图文件夹</label>
            <input type="text" value={refFolder} onChange={e => setRefFolder(e.target.value)}
              placeholder="C:\Users\...\scenes" className="dd-input w-full px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-medium text-neutral-600 mb-1">并发数</label>
            <input type="number" value={concurrency}
              onChange={e => setConcurrency(Math.max(1, Math.min(20, Number(e.target.value) || 5)))}
              min={1} max={20} className="dd-input w-full px-3 py-2 text-sm" />
          </div>
        </div>

        <div className="flex items-center gap-6">
          <label className="flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={allRefs} onChange={e => setAllRefs(e.target.checked)}
              className="w-4 h-4 accent-[#4158d0]" />
            <span className="text-sm text-neutral-700">每件衣服 x 全部参考图</span>
          </label>
          {!allRefs && (
            <label className="flex items-center gap-1.5 text-xs text-neutral-400">
              每件生成
              <input type="text" inputMode="numeric" value={perItem}
                onChange={e => { const v = e.target.value.replace(/\D/g, ""); setPerItem(v ? Math.max(1, Math.min(20, parseInt(v))) : 1); }}
                className="dd-input w-14 px-2 py-1.5 text-xs text-center" />
              张
            </label>
          )}
        </div>

        <div>
          <label className="block text-xs font-medium text-neutral-600 mb-1">生图 Prompt（英文）</label>
          <textarea value={prompt} onChange={e => setPrompt(e.target.value)} rows={4}
            className="dd-input w-full px-3 py-2 text-xs font-mono" />
        </div>

        <button onClick={handleCreate} disabled={creating} className="dd-button text-xs gap-1.5">
          <Sparkles className="w-3.5 h-3.5" />
          {creating ? "创建中..." : "开始批量生图"}
        </button>
      </div>

      {/* Task list */}
      {loading ? (
        <div className="py-16 text-center text-sm text-neutral-400">加载中...</div>
      ) : tasks.length === 0 ? (
        <div className="py-16 text-center text-sm text-neutral-400">
          还没有批量生图任务，填写上方表单开始。
        </div>
      ) : (
        <div className="space-y-3">
          {tasks.map(t => {
            const isExpanded = expandedId === t.id;
            const config = parseConfig(t.config_json);
            const jobs = parseJobs(t.result_json);
            const r = parseResult(t.result_json);

            return (
              <div key={t.id} className="dd-panel overflow-hidden">
                <div
                  className="flex items-center gap-3 px-4 py-3 cursor-pointer hover:bg-neutral-50/50 transition-colors"
                  onClick={() => setExpandedId(isExpanded ? null : t.id)}
                >
                  <span className="dd-badge dd-badge-gradient text-[11px]">批量生图</span>
                  <span className="font-medium text-xs text-[#4158d0]">#{t.id}</span>
                  {statusBadge(t.status)}
                  <span className="text-xs text-neutral-400 ml-auto">{t.created_at?.slice(0, 16) || "-"}</span>
                  {(t.status === "pending" || t.status === "running") && (
                    <button onClick={e => { e.stopPropagation(); handleCancel(t.id); }}
                      className="text-neutral-300 hover:text-red-500 transition-colors" title="取消">
                      <Ban className="w-3.5 h-3.5" />
                    </button>
                  )}
                  {(t.status === "done" || t.status === "failed") && (
                    <button onClick={e => { e.stopPropagation(); handleDelete(t.id); }}
                      className="text-neutral-300 hover:text-red-500 transition-colors">
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>

                {isExpanded && (
                  <div className="border-t border-neutral-100 px-4 py-3 space-y-3">
                    {r && t.status === "done" && (
                      <div className="flex items-center gap-4 text-sm">
                        <span className="text-neutral-500">总计 <span className="font-semibold text-neutral-700">{r.total}</span></span>
                        <span className="flex items-center gap-1 text-green-600">
                          <CheckCircle className="w-3.5 h-3.5" /> <span className="font-semibold">{r.success} 成功</span>
                        </span>
                        <span className="flex items-center gap-1 text-red-500">
                          <XCircle className="w-3.5 h-3.5" /> <span className="font-semibold">{r.failed} 失败</span>
                        </span>
                      </div>
                    )}

                    {t.error_msg && (
                      <p className="text-red-500 text-sm bg-red-50 rounded-lg p-3">{t.error_msg}</p>
                    )}

                    {config && (
                      <div className="text-xs text-neutral-400 space-y-0.5">
                        <p>衣服: {config.clothing_folder} | 模特: {config.model_path}</p>
                        {config.ref_folder && <p>场景: {config.ref_folder}</p>}
                      </div>
                    )}

                    {jobs.length > 0 && (
                      <div className="grid grid-cols-3 sm:grid-cols-4 md:grid-cols-5 lg:grid-cols-6 gap-2">
                        {jobs.map((job, i) => (
                          <div key={i} className={`rounded-lg border text-center p-2 ${
                            job.ok ? "border-green-200 bg-green-50/40" : "border-red-200 bg-red-50/40"
                          }`}>
                            <div className="text-lg mb-1">
                              {job.ok ? "✅" : "❌"}
                            </div>
                            <p className="text-[10px] font-medium text-neutral-600 truncate" title={job.name}>{job.name}</p>
                            <p className="text-[9px] text-neutral-400 mt-0.5 truncate" title={job.output_path}>
                              {job.ok ? job.output_path?.split(/[\\/]/).pop() : "失败"}
                            </p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
