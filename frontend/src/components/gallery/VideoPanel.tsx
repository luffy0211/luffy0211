"use client";

import { useState, useEffect, useRef, useMemo } from "react";
import { Loader2, Video, Download, Upload, Bot, Plus } from "lucide-react";
import * as api from "@/lib/api";
import { toast } from "sonner";
import type { Task } from "@/types";

interface VideoPanelProps {
  /** 'new' 显示提交表单;'view' 显示已有任务详情 */
  mode: "new" | "view";
  /** mode='view' 时传入 */
  task?: Task | null;
  /** mode='new' 提交成功后回调,父组件切换到 view */
  onCreated?: (taskId: number) => void;
  /** 切回新建表单(view 模式右上角"新建" 按钮) */
  onNew?: () => void;
}

export function VideoPanel({ mode, task, onCreated, onNew }: VideoPanelProps) {
  if (mode === "view" && task) {
    return <VideoTaskView task={task} onNew={onNew} />;
  }
  return <VideoNewForm onCreated={onCreated} />;
}

// ── 新建模式:表单 ──────────────────────────────────────────────────

function VideoNewForm({ onCreated }: { onCreated?: (taskId: number) => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [prompt, setPrompt] = useState(
    "这个人物开始跳舞，动作流畅自然，表情愉悦。背景简洁干净，光线柔和。高清画质。"
  );
  const [aspectRatio, setAspectRatio] = useState("9:16");
  const [duration, setDuration] = useState(5);
  const [quality, setQuality] = useState<"basic" | "high">("basic");
  const [submitting, setSubmitting] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const previewUrl = useMemo(
    () => (file ? URL.createObjectURL(file) : null),
    [file]
  );
  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  async function handleSubmit() {
    if (!file) return toast.warning("请先上传一张图片");
    if (!prompt.trim()) return toast.warning("请填写视频描述");
    setSubmitting(true);
    try {
      const upload = await api.uploadImage(file, "skus");
      const fullUrl = api.apiUrl(upload.url);
      const res = await api.submitVideo({
        image_url: fullUrl,
        prompt,
        aspect_ratio: aspectRatio,
        duration,
        quality,
        title: prompt.slice(0, 30),
      });
      if (!res.task_id) throw new Error("视频任务返回缺少 task_id");
      toast.success("视频任务已提交");
      onCreated?.(res.task_id);
    } catch (e: any) {
      const msg =
        e instanceof api.ApiError ? e.friendly : e?.message || "提交失败";
      toast.error("视频生成提交失败: " + msg);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex h-full">
      {/* 左:表单 */}
      <div className="w-[440px] min-w-[440px] border-r border-[rgba(199,210,254,0.5)] bg-white/40 flex flex-col">
        <div className="px-4 py-3 border-b border-[rgba(199,210,254,0.5)] bg-white/60 flex items-center gap-2">
          <div className="w-7 h-7 rounded-full bg-gradient-to-br from-[#4158d0] to-[#c850c0] flex items-center justify-center text-white">
            <Bot className="w-4 h-4" />
          </div>
          <div className="text-sm text-neutral-700">
            上传商品图片，AI 将生成动态展示视频
          </div>
        </div>

        <div className="flex-1 overflow-y-auto px-4 py-4">
          <div className="dd-card p-4 space-y-4">
            <div className="flex items-center gap-2">
              <div className="h-8 px-4 rounded-lg text-xs font-semibold bg-gradient-to-br from-[#4158d0] to-[#c850c0] text-white flex items-center gap-1">
                <Video className="w-3.5 h-3.5" />
                AI 视频
              </div>
              <span className="text-[10px] px-1.5 py-0.5 rounded bg-[rgba(200,80,192,0.1)] text-[#c850c0] font-semibold">
                巨浪 V1
              </span>
            </div>

            {/* 上传 */}
            <div>
              <div className="text-[13px] text-neutral-700 mb-1.5 font-medium">
                商品图<span className="text-red-500 ml-0.5">*</span>
              </div>
              <div
                onClick={() => fileRef.current?.click()}
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  const f = Array.from(e.dataTransfer.files).find((f) =>
                    f.type.startsWith("image/")
                  );
                  if (f) setFile(f);
                }}
                className="border-2 border-dashed border-[rgba(65,88,208,0.3)] rounded-xl p-6 text-center cursor-pointer hover:border-[#756aff] bg-[#f7f8ff] transition"
              >
                {previewUrl ? (
                  <div className="flex items-center justify-center gap-4">
                    <img
                      src={previewUrl}
                      alt="preview"
                      className="w-20 h-28 object-cover rounded-lg border border-[rgba(199,210,254,0.5)]"
                    />
                    <div className="text-left">
                      <div className="text-xs font-semibold text-neutral-700 truncate max-w-[180px]">
                        {file?.name}
                      </div>
                      <div className="text-[10px] text-neutral-400 mt-1">
                        点击更换图片
                      </div>
                    </div>
                  </div>
                ) : (
                  <>
                    <Upload className="w-6 h-6 mx-auto text-[#756aff] mb-1.5" />
                    <div className="text-xs text-neutral-500">
                      拖拽文件或点击上传
                    </div>
                    <div className="text-[10px] text-neutral-400 mt-1">
                      支持 JPG/PNG，建议使用换装图或模特图
                    </div>
                  </>
                )}
              </div>
              <input
                ref={fileRef}
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) setFile(f);
                }}
              />
            </div>

            {/* 描述 */}
            <div>
              <div className="text-[13px] text-neutral-700 mb-1.5 font-medium">
                视频描述
              </div>
              <textarea
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                rows={3}
                className="w-full rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] p-2.5 text-sm focus:outline-none focus:border-[#756aff] focus:bg-white"
                placeholder="描述你想要的视频效果..."
              />
            </div>

            {/* 设置 */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <div className="text-[13px] text-neutral-700 mb-1.5 font-medium">
                  画面比例
                </div>
                <select
                  value={aspectRatio}
                  onChange={(e) => setAspectRatio(e.target.value)}
                  className="w-full h-10 rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] pl-3 pr-8 text-sm focus:outline-none focus:border-[#756aff] appearance-none"
                >
                  <option value="9:16">9:16 竖屏</option>
                  <option value="16:9">16:9 横屏</option>
                  <option value="4:3">4:3</option>
                  <option value="3:4">3:4</option>
                  <option value="1:1">1:1</option>
                </select>
              </div>
              <div>
                <div className="text-[13px] text-neutral-700 mb-1.5 font-medium">
                  时长
                </div>
                <select
                  value={duration}
                  onChange={(e) => setDuration(Number(e.target.value))}
                  className="w-full h-10 rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] pl-3 pr-8 text-sm focus:outline-none focus:border-[#756aff] appearance-none"
                >
                  <option value={5}>5 秒</option>
                  <option value={10}>10 秒</option>
                </select>
              </div>
              <div>
                <div className="text-[13px] text-neutral-700 mb-1.5 font-medium">
                  画质
                </div>
                <select
                  value={quality}
                  onChange={(e) => setQuality(e.target.value as "basic" | "high")}
                  className="w-full h-10 rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] pl-3 pr-8 text-sm focus:outline-none focus:border-[#756aff] appearance-none"
                >
                  <option value="basic">标准 720p</option>
                  <option value="high">高清 1080p</option>
                </select>
              </div>
            </div>
          </div>
        </div>

        <div className="p-3 border-t border-[rgba(199,210,254,0.5)] bg-white/60">
          <button
            onClick={handleSubmit}
            disabled={submitting || !file}
            className="dd-btn-primary w-full h-11 rounded-xl text-sm font-bold text-white flex items-center justify-center gap-2 disabled:opacity-50"
          >
            {submitting && <Loader2 className="w-4 h-4 animate-spin" />}
            生成视频
          </button>
          <div className="text-center text-[11px] text-neutral-400 mt-1.5">
            视频生成通常需要 30-90 秒
          </div>
        </div>
      </div>

      {/* 右:空态 */}
      <div className="flex-1 overflow-hidden flex items-center justify-center">
        <div className="text-center text-neutral-400">
          <div className="w-28 h-28 mx-auto mb-3 rounded-full bg-gradient-to-br from-[#edeefe] to-[#f6f4ff] flex items-center justify-center">
            <Video className="w-12 h-12 text-[#756aff]" />
          </div>
          <div className="text-sm font-semibold dd-gradient-text">AI 视频生成</div>
          <div className="text-xs mt-1.5">
            上传图片并提交后，将自动保存为任务并开始生成
          </div>
        </div>
      </div>
    </div>
  );
}

// ── 查看模式:已有任务详情 + 视频播放 ─────────────────────────────

function VideoTaskView({ task, onNew }: { task: Task; onNew?: () => void }) {
  const settings = (task.settings || {}) as Record<string, any>;
  const floor = task.floors?.[0];
  const currentVariant = floor?.variants.find((v) => v.is_current);
  const errorVariant = floor?.variants.find(
    (v) => !v.video_url && !v.image_url && (v.quality as any)?.error
  );
  const errorMsg = (errorVariant?.quality as any)?.error || null;

  const isGenerating = task.status === "generating";
  const isDone = task.status === "done";
  const isFailed = task.status === "failed";

  const sourceImageUrl: string | undefined =
    settings.video_image_url || (task.upload_ids?.[0] as any);

  return (
    <div className="flex h-full">
      {/* 左:任务详情 */}
      <div className="w-[440px] min-w-[440px] border-r border-[rgba(199,210,254,0.5)] bg-white/40 flex flex-col">
        <div className="px-4 py-3 border-b border-[rgba(199,210,254,0.5)] bg-white/60 flex items-center gap-2">
          <div className="w-7 h-7 rounded-full bg-gradient-to-br from-[#4158d0] to-[#c850c0] flex items-center justify-center text-white">
            <Video className="w-4 h-4" />
          </div>
          <div className="text-sm text-neutral-700 flex-1 truncate">{task.title}</div>
          {onNew && (
            <button
              onClick={onNew}
              className="dd-button-soft !h-7 !min-h-7 !px-2 gap-1 !text-xs"
              title="新建视频"
            >
              <Plus className="w-3 h-3" />
              新建
            </button>
          )}
        </div>

        <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4">
          <div className="dd-card p-4 space-y-3">
            <div className="flex items-center gap-2">
              <span className="text-[10px] px-1.5 py-0.5 rounded bg-[rgba(200,80,192,0.1)] text-[#c850c0] font-semibold">
                巨浪 V1
              </span>
              <span
                className={`text-[10px] px-1.5 py-0.5 rounded font-semibold ${
                  isDone
                    ? "bg-[#d1fae5] text-[#059669]"
                    : isFailed
                    ? "bg-[#fecaca] text-[#b91c1c]"
                    : "bg-[#fed7aa] text-[#c2410c]"
                }`}
              >
                {isDone ? "已完成" : isFailed ? "失败" : "生成中"}
              </span>
            </div>

            {sourceImageUrl && (
              <div>
                <div className="text-[12px] text-neutral-500 mb-1">原图</div>
                <img
                  src={api.apiUrl(sourceImageUrl)}
                  alt="source"
                  className="w-full max-h-48 object-contain rounded-lg border border-[rgba(199,210,254,0.5)] bg-neutral-50"
                />
              </div>
            )}

            <div>
              <div className="text-[12px] text-neutral-500 mb-1">视频描述</div>
              <div className="text-[13px] text-neutral-700 whitespace-pre-wrap break-words">
                {settings.video_prompt || floor?.prompt || "—"}
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2 text-center">
              <Stat label="画面比例" value={settings.video_ratio || "—"} />
              <Stat
                label="时长"
                value={
                  currentVariant?.duration_sec
                    ? `${currentVariant.duration_sec}s`
                    : settings.video_duration
                    ? `${settings.video_duration}s`
                    : "—"
                }
              />
              <Stat label="画质" value={settings.video_resolution || "—"} />
            </div>

            {isFailed && errorMsg && (
              <div className="rounded-lg bg-[#fff5f5] border border-[#fecaca] px-3 py-2 text-xs text-[#b91c1c] break-words">
                {errorMsg}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* 右:视频播放区 */}
      <div className="flex-1 overflow-hidden flex flex-col">
        <div className="px-5 py-3 border-b border-[rgba(199,210,254,0.5)] bg-white/70 flex items-center justify-between">
          <div className="text-sm font-semibold">视频成品</div>
          {currentVariant?.video_url && (
            <a
              href={currentVariant.video_url}
              download
              target="_blank"
              rel="noopener noreferrer"
              className="dd-button-soft !h-8 !min-h-8 !px-3 gap-1.5 !text-xs"
            >
              <Download className="w-3.5 h-3.5" />
              下载
            </a>
          )}
        </div>

        <div className="flex-1 overflow-y-auto p-6 flex items-center justify-center bg-[#f7f8ff]">
          {isDone && currentVariant?.video_url ? (
            <video
              src={currentVariant.video_url}
              controls
              loop
              className="max-h-full max-w-full rounded-xl shadow-lg bg-black"
              poster={sourceImageUrl ? api.apiUrl(sourceImageUrl) : undefined}
            />
          ) : isGenerating ? (
            <div className="text-center">
              <Loader2 className="w-10 h-10 animate-spin text-[#756aff] mx-auto mb-3" />
              <div className="text-sm text-[#4158d0] font-semibold">
                视频生成中…
              </div>
              <div className="text-xs text-neutral-400 mt-1">
                通常 30-90 秒，刷新页面也不会丢
              </div>
            </div>
          ) : isFailed ? (
            <div className="text-center max-w-md">
              <div className="text-4xl mb-3">⚠️</div>
              <div className="text-sm text-[#b91c1c] font-semibold mb-2">
                视频生成失败
              </div>
              <div className="text-xs text-neutral-500 break-words">
                {errorMsg || "未知错误"}
              </div>
              {onNew && (
                <button
                  onClick={onNew}
                  className="dd-button mt-4 !h-8 !min-h-8 !px-3 !text-xs gap-1"
                >
                  <Plus className="w-3.5 h-3.5" />
                  重新创建
                </button>
              )}
            </div>
          ) : (
            <div className="text-center text-neutral-400">
              <Video className="w-12 h-12 mx-auto mb-2 text-neutral-300" />
              <div className="text-xs">暂无视频</div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-[#f0f2ff] px-2 py-1.5">
      <div className="text-[10px] text-neutral-400">{label}</div>
      <div className="text-xs font-semibold text-neutral-700 mt-0.5">{value}</div>
    </div>
  );
}
