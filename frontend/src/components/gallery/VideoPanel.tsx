"use client";

import { useState, useEffect, useRef, useCallback, useMemo } from "react";
import { X, Loader2, Play, Video, Download, Upload, Bot } from "lucide-react";
import * as api from "@/lib/api";
import { toast } from "sonner";

interface VideoHistory {
  id: string;
  requestId: string;
  imageUrl: string;
  prompt: string;
  status: string;
  videoUrl: string | null;
  error: string | null;
  createdAt: number;
}

export function VideoPanel({ onBack }: { onBack: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [prompt, setPrompt] = useState(
    "这个人物开始跳舞，动作流畅自然，表情愉悦。背景简洁干净，光线柔和。高清画质。"
  );
  const [aspectRatio, setAspectRatio] = useState("9:16");
  const [duration, setDuration] = useState(5);
  const [quality, setQuality] = useState("basic");
  const [submitting, setSubmitting] = useState(false);

  const [history, setHistory] = useState<VideoHistory[]>([]);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const previewUrl = useMemo(
    () => (file ? URL.createObjectURL(file) : null),
    [file]
  );
  useEffect(() => {
    return () => { if (previewUrl) URL.revokeObjectURL(previewUrl); };
  }, [previewUrl]);

  const stopPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  useEffect(() => {
    return () => stopPolling();
  }, [stopPolling]);

  useEffect(() => {
    const pending = history.filter(
      (h) => h.status !== "completed" && h.status !== "failed"
    );
    if (pending.length === 0) {
      stopPolling();
      return;
    }
    stopPolling();
    pollRef.current = setInterval(async () => {
      let changed = false;
      for (const item of pending) {
        try {
          const s = await api.getVideoStatus(item.requestId);
          if (s.status !== item.status || s.video_url !== item.videoUrl) {
            changed = true;
            item.status = s.status;
            item.videoUrl = s.video_url ?? null;
            item.error = s.error ?? null;
            if (s.status === "completed") toast.success("视频生成完成！");
            if (s.status === "failed") toast.error("视频生成失败: " + (s.error || "未知错误"));
          }
        } catch {
          // transient error, keep polling
        }
      }
      if (changed) setHistory((h) => [...h]);
    }, 5000);
  }, [history, stopPolling]);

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
      });
      const newRequestId = res.request_id || res.task_id;
      if (!newRequestId) throw new Error("视频任务返回缺少 request_id");
      const newItem: VideoHistory = {
        id: newRequestId,
        requestId: newRequestId,
        imageUrl: api.apiUrl(upload.url),
        prompt,
        status: "submitted",
        videoUrl: null,
        error: null,
        createdAt: Date.now(),
      };
      setHistory((h) => [newItem, ...h]);
      toast.success("视频任务已提交");
    } catch (e: any) {
      const msg =
        e instanceof api.ApiError ? e.friendly : e?.message || "提交失败";
      toast.error("视频生成提交失败: " + msg);
    } finally {
      setSubmitting(false);
    }
  }

  const pending = history.filter(
    (h) => h.status !== "completed" && h.status !== "failed"
  );

  return (
    <div className="flex h-full">
      {/* 左侧:表单 */}
      <div className="w-[440px] min-w-[440px] border-r border-[rgba(199,210,254,0.5)] bg-white/40 flex flex-col">
        {/* Header */}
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
            {/* Type badge */}
            <div className="flex items-center gap-2">
              <div className="h-8 px-4 rounded-lg text-xs font-semibold bg-gradient-to-br from-[#4158d0] to-[#c850c0] text-white flex items-center gap-1">
                <Video className="w-3.5 h-3.5" />
                AI 视频
              </div>
              <span className="text-[10px] px-1.5 py-0.5 rounded bg-[rgba(200,80,192,0.1)] text-[#c850c0] font-semibold">
                Seedance 2.0
              </span>
            </div>

            {/* Image upload */}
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

            {/* Prompt */}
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

            {/* Settings */}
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
                  onChange={(e) => setQuality(e.target.value)}
                  className="w-full h-10 rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] pl-3 pr-8 text-sm focus:outline-none focus:border-[#756aff] appearance-none"
                >
                  <option value="basic">标准</option>
                  <option value="high">高清 (2K)</option>
                </select>
              </div>
            </div>
          </div>
        </div>

        {/* Submit */}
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
            {pending.length > 0 && ` · ${pending.length} 个任务进行中`}
          </div>
        </div>
      </div>

      {/* 右侧:结果画廊 */}
      <div className="flex-1 overflow-hidden flex flex-col">
        <div className="px-5 py-3 border-b border-[rgba(199,210,254,0.5)] bg-white/70 flex items-center justify-between">
          <div className="text-sm font-semibold">
            视频画廊 · {history.length} 个
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-5">
          {history.length === 0 ? (
            <div className="h-full flex items-center justify-center">
              <div className="text-center text-neutral-400">
                <div className="w-28 h-28 mx-auto mb-3 rounded-full bg-gradient-to-br from-[#edeefe] to-[#f6f4ff] flex items-center justify-center">
                  <Video className="w-12 h-12 text-[#756aff]" />
                </div>
                <div className="text-sm font-semibold dd-gradient-text">
                  AI 视频生成
                </div>
                <div className="text-xs mt-1.5">
                  上传图片并提交后，生成的视频将在此展示
                </div>
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-4">
              {history.map((item) => (
                <VideoCard key={item.id} item={item} />
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function VideoCard({ item }: { item: VideoHistory }) {
  const isPolling =
    item.status !== "completed" && item.status !== "failed";

  const statusLabel = (() => {
    const m: Record<string, string> = {
      submitted: "已提交",
      queued: "排队中",
      processing: "生成中",
      completed: "已完成",
      failed: "失败",
    };
    return m[item.status] || item.status;
  })();

  return (
    <div className="dd-floor-card">
      <div className="px-3 py-2 border-b border-[rgba(199,210,254,0.4)] bg-white/60 flex items-center justify-between text-xs">
        <div className="font-semibold truncate max-w-[200px]">
          {item.prompt.slice(0, 30)}…
        </div>
        <span
          className={`dd-badge ${
            item.status === "completed"
              ? "success"
              : item.status === "failed"
              ? ""
              : "warning"
          } flex items-center gap-1`}
        >
          {isPolling && <Loader2 className="w-2.5 h-2.5 animate-spin" />}
          {statusLabel}
        </span>
      </div>

      <div className="relative bg-neutral-50">
        {item.videoUrl ? (
          <video
            src={item.videoUrl}
            controls
            loop
            className="w-full block"
            poster={item.imageUrl}
          />
        ) : isPolling ? (
          <div className="aspect-[9/16] max-h-[320px] flex items-center justify-center bg-gradient-to-br from-[#eef0ff] to-[#f6f4ff] relative overflow-hidden">
            <img
              src={item.imageUrl}
              alt="source"
              className="absolute inset-0 w-full h-full object-cover opacity-20"
            />
            <div className="relative text-center">
              <Loader2 className="w-8 h-8 animate-spin text-[#756aff] mx-auto mb-2" />
              <div className="text-xs text-[#4158d0] font-semibold">
                视频生成中…
              </div>
              <div className="text-[10px] text-neutral-400 mt-0.5">
                约需 30-90 秒
              </div>
            </div>
          </div>
        ) : item.error ? (
          <div className="aspect-[9/16] max-h-[320px] flex items-center justify-center bg-gradient-to-br from-[#ffecec] to-[#fff5f5]">
            <div className="text-center px-4">
              <div className="text-2xl mb-2">⚠️</div>
              <div className="text-xs text-[#c53030] font-semibold mb-1">
                生成失败
              </div>
              <div className="text-[10px] text-neutral-500 break-words">
                {item.error}
              </div>
            </div>
          </div>
        ) : (
          <img
            src={item.imageUrl}
            alt="source"
            className="w-full block opacity-50"
          />
        )}
      </div>

      {item.videoUrl && (
        <div className="px-3 py-2 bg-white border-t border-[rgba(199,210,254,0.4)]">
          <a
            href={item.videoUrl}
            download
            target="_blank"
            rel="noopener noreferrer"
            className="dd-btn-primary h-7 w-full rounded text-[11px] font-semibold text-white flex items-center justify-center gap-1"
          >
            <Download className="w-3.5 h-3.5" />
            下载视频
          </a>
        </div>
      )}
    </div>
  );
}
