"use client";

import { useCallback, useEffect, useState } from "react";
import { Ban, Sparkles, Trash2, Video } from "lucide-react";
import { toast } from "sonner";
import {
  createSeedanceTask, getSeedanceTasks, deleteSeedanceTask, cancelSeedanceTask,
  type SeedanceTask, type CreateSeedanceBody,
} from "@/lib/jvlang-api";
import { statusBadge } from "@/lib/task-utils";

const DEFAULT_PROMPT = [
  "A young East Asian girl, age 5-7, wearing the outfit from the reference image,",
  "dancing naturally with the same moves and style as the reference video.",
  "The clothing details must be preserved exactly — same colors, same patterns, same fabric.",
  "Photorealistic children's fashion e-commerce video. Real footage, not CGI.",
  "Natural lighting, smooth motion, no watermarks, no text, no logos, no AI artifacts.",
].join(" ");

const RATIOS = [
  { value: "9:16", label: "9:16 竖屏" },
  { value: "16:9", label: "16:9 横屏" },
  { value: "1:1", label: "1:1 方形" },
];

export function SeedancePanel() {
  const [tasks, setTasks] = useState<SeedanceTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const [modelImagePath, setModelImagePath] = useState("");
  const [danceVideoPath, setDanceVideoPath] = useState("");
  const [prompt, setPrompt] = useState(DEFAULT_PROMPT);
  const [ratio, setRatio] = useState("9:16");
  const [duration, setDuration] = useState(5);

  const load = useCallback(() => {
    getSeedanceTasks({ page_size: 50 })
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
    if (!modelImagePath.trim()) { toast.error("请填写模特图路径"); return; }
    if (!danceVideoPath.trim()) { toast.error("请填写舞蹈视频路径"); return; }

    setCreating(true);
    try {
      const body: CreateSeedanceBody = {
        model_image_path: modelImagePath.trim(),
        dance_video_path: danceVideoPath.trim(),
        prompt: prompt.trim() || DEFAULT_PROMPT,
        ratio,
        duration,
        resolution: "720p",
      };
      await createSeedanceTask(body);
      toast.success("视频生成任务已创建");
      load();
    } catch (e: any) {
      toast.error(e.message || "创建失败");
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await deleteSeedanceTask(id);
      toast.success("已删除");
      load();
    } catch (e: any) {
      toast.error(e.message || "删除失败");
    }
  };

  const handleCancel = async (id: number) => {
    try {
      await cancelSeedanceTask(id);
      toast.success("已取消");
      load();
    } catch (e: any) {
      toast.error(e.message || "取消失败");
    }
  };

  const parseResult = (resultJson: string): { output_path: string; cost_rmb: number } | null => {
    try { return JSON.parse(resultJson || "{}"); } catch { return null; }
  };

  const parseConfig = (configJson: string): CreateSeedanceBody | null => {
    try { return JSON.parse(configJson || "{}"); } catch { return null; }
  };

  return (
    <div className="h-full overflow-y-auto space-y-4 p-4">

      {/* Create form */}
      <div className="dd-panel p-5 space-y-4">
        <div className="flex items-center gap-2">
          <Video className="w-5 h-5 text-[#4158d0]" />
          <h2 className="text-base font-bold text-neutral-800">AI 商品视频生成</h2>
        </div>
        <p className="text-xs text-neutral-400">
          火山方舟 Seedance 2.0：模特图 + 舞蹈视频 → AI 带货视频。需代理连接，需安装 opencv-python + ffmpeg。
        </p>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-medium text-neutral-600 mb-1">
              模特图路径 <span className="text-red-400">*</span>
            </label>
            <input type="text" value={modelImagePath} onChange={e => setModelImagePath(e.target.value)}
              placeholder="C:\Users\...\model.png" className="dd-input w-full px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-medium text-neutral-600 mb-1">
              舞蹈视频路径 <span className="text-red-400">*</span>
            </label>
            <input type="text" value={danceVideoPath} onChange={e => setDanceVideoPath(e.target.value)}
              placeholder="C:\Users\...\dance.mp4" className="dd-input w-full px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-medium text-neutral-600 mb-1">视频比例</label>
            <select value={ratio} onChange={e => setRatio(e.target.value)}
              className="dd-input w-full px-3 py-2 text-sm">
              {RATIOS.map(r => (
                <option key={r.value} value={r.value}>{r.label}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-neutral-600 mb-1">视频时长（秒）</label>
            <input type="number" value={duration}
              onChange={e => setDuration(Math.max(5, Math.min(10, Number(e.target.value) || 5)))}
              min={5} max={10} className="dd-input w-full px-3 py-2 text-sm" />
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-neutral-600 mb-1">Prompt（英文）</label>
          <textarea value={prompt} onChange={e => setPrompt(e.target.value)} rows={3}
            className="dd-input w-full px-3 py-2 text-xs font-mono" />
        </div>

        <div className="flex items-center gap-4">
          <button onClick={handleCreate} disabled={creating} className="dd-button text-xs gap-1.5">
            <Sparkles className="w-3.5 h-3.5" />
            {creating ? "创建中..." : "开始生成视频"}
          </button>
          <span className="text-xs text-neutral-400">Pro 720p ≈ ¥6/段（资源包可抵扣）</span>
        </div>
      </div>

      {/* Task list */}
      {loading ? (
        <div className="py-16 text-center text-sm text-neutral-400">加载中...</div>
      ) : tasks.length === 0 ? (
        <div className="py-16 text-center text-sm text-neutral-400">
          还没有视频生成任务，填写上方表单开始。
        </div>
      ) : (
        <div className="space-y-3">
          {tasks.map(t => {
            const isExpanded = expandedId === t.id;
            const config = parseConfig(t.config_json);
            const r = parseResult(t.result_json);

            return (
              <div key={t.id} className="dd-panel overflow-hidden">
                <div
                  className="flex items-center gap-3 px-4 py-3 cursor-pointer hover:bg-neutral-50/50 transition-colors"
                  onClick={() => setExpandedId(isExpanded ? null : t.id)}
                >
                  <span className="dd-badge dd-badge-gradient text-[11px]">视频生成</span>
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
                        <span className="text-neutral-500">
                          输出: <span className="font-mono text-xs text-neutral-700">{r.output_path}</span>
                        </span>
                        <span className="text-neutral-500">
                          成本: <span className="font-semibold text-[#4158d0]">~¥{r.cost_rmb}</span>
                        </span>
                      </div>
                    )}

                    {t.error_msg && (
                      <p className="text-red-500 text-sm bg-red-50 rounded-lg p-3">{t.error_msg}</p>
                    )}

                    {config && (
                      <div className="text-xs text-neutral-400 space-y-0.5">
                        <p>模特: {config.model_image_path}</p>
                        <p>视频: {config.dance_video_path}</p>
                        <p>{config.ratio} | {config.duration}s | Pro 720p</p>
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
