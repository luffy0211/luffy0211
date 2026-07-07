// @ts-nocheck
"use client";

import { useState, useEffect, useRef, useMemo } from "react";
import { Loader2, Video, Download, Upload, Bot, Plus, Film } from "lucide-react";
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
  /** 返回上级页面（ecom 页面嵌入时使用） */
  onBack?: () => void;
}

export function VideoPanel({ mode, task, onCreated, onNew }: VideoPanelProps) {
  if (mode === "view" && task) {
    return <VideoTaskView task={task} onNew={onNew} />;
  }
  return <VideoNewForm onCreated={onCreated} />;
}

// ── 新建模式:表单 ──────────────────────────────────────────────────

function VideoNewForm({ onCreated }: { onCreated?: (taskId: number) => void }) {
  const [mode, setMode] = useState<"simple" | "storyboard" | "animate">("simple");
  const [file, setFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  // 单片段模式字段
  const [prompt, setPrompt] = useState(
    "这个人物开始跳舞，动作流畅自然，表情愉悦。背景简洁干净，光线柔和。高清画质。"
  );
  const [aspectRatio, setAspectRatio] = useState("9:16");
  const [duration, setDuration] = useState(5);
  const [quality, setQuality] = useState<"basic" | "high">("basic");

  // 分镜脚本模式字段
  const [productInfo, setProductInfo] = useState("");
  const [sellingPoints, setSellingPoints] = useState("");
  const [nScenes, setNScenes] = useState(3);
  const [totalDuration, setTotalDuration] = useState(15);

  // 动作驱动模式字段
  const [selectedTemplateId, setSelectedTemplateId] = useState("");
  const [customVideoUrl, setCustomVideoUrl] = useState("");
  const [customVideoFile, setCustomVideoFile] = useState<File | null>(null);
  const [uploadingCustomVideo, setUploadingCustomVideo] = useState(false);
  const videoRef = useRef<HTMLInputElement>(null);
  const [danceTemplates, setDanceTemplates] = useState<Array<{id: string; name: string; preview_url: string}>>([]);
  const [loadingTemplates, setLoadingTemplates] = useState(false);

  // 加载舞蹈模板列表
  useEffect(() => {
    if (mode !== "animate" || danceTemplates.length > 0) return;
    setLoadingTemplates(true);
    api.listAnimateDanceTemplates()
      .then(ts => setDanceTemplates(ts))
      .catch(() => {})
      .finally(() => setLoadingTemplates(false));
  }, [mode]);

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
    if (mode === "storyboard") {
      if (!productInfo.trim()) return toast.warning("请填写商品描述");
      if (!sellingPoints.trim()) return toast.warning("请填写卖点描述");
    } else if (mode === "animate") {
      const tid = selectedTemplateId || customVideoUrl.trim() || customVideoFile;
      if (!tid) return toast.warning("请选择舞蹈模板、填写参考视频 URL 或上传参考视频");
    } else {
      if (!prompt.trim()) return toast.warning("请填写视频描述");
    }
    setSubmitting(true);
    try {
      const upload = await api.uploadImage(file, "skus");
      const fullUrl = api.apiUrl(upload.url);

      let res: { task_id: number; status: string };
      if (mode === "storyboard") {
        res = await api.submitStoryboard({
          image_url: fullUrl,
          product_info: productInfo,
          selling_points: sellingPoints,
          n_scenes: nScenes,
          total_duration: totalDuration,
          title: productInfo.slice(0, 20) + " 分镜视频",
        });
        toast.success("分镜视频任务已提交，预计 3-5 分钟");
      } else if (mode === "animate") {
        let templateId = selectedTemplateId;
        if (!templateId) {
          let videoUrl = customVideoUrl.trim();
          // 如果有本地视频文件，先上传
          if (customVideoFile) {
            toast.info("正在上传参考视频…");
            setUploadingCustomVideo(true);
            try {
              const up = await api.uploadVideo(customVideoFile);
              videoUrl = api.apiUrl(up.url);
            } catch (e: any) {
              toast.error(e?.message || "视频上传失败");
              setSubmitting(false);
              return;
            } finally {
              setUploadingCustomVideo(false);
            }
          }
          if (videoUrl) {
            toast.info("正在从参考视频提取骨架模板，请稍候…");
            const r = await api.extractDanceTemplate({ video_url: videoUrl });
            templateId = r.template_id;
          }
        }
        res = await api.submitAnimate({
          image_url: fullUrl,
          template_id: templateId,
          video_ratio: aspectRatio,
          title: "动作驱动视频",
        });
        toast.success("动作驱动视频已提交，预计 1-3 分钟");
      } else {
        res = await api.submitVideo({
          image_url: fullUrl,
          prompt,
          aspect_ratio: aspectRatio,
          duration,
          quality,
          title: prompt.slice(0, 30),
        });
        toast.success("视频任务已提交");
      }
      if (!res.task_id) throw new Error("视频任务返回缺少 task_id");
      onCreated?.(res.task_id);
    } catch (e: any) {
      const msg = e instanceof api.ApiError ? e.friendly : e?.message || "提交失败";
      toast.error("提交失败: " + msg);
    } finally {
      setSubmitting(false);
    }
  }

  const selectCls = "w-full h-10 rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] pl-3 pr-8 text-sm focus:outline-none focus:border-[#756aff] appearance-none";
  const labelCls = "text-[13px] text-neutral-700 mb-1.5 font-medium";

  return (
    <div className="flex h-full">
      {/* 左:表单 */}
      <div className="w-[440px] min-w-[440px] border-r border-[rgba(199,210,254,0.5)] bg-white/40 flex flex-col">
        <div className="px-4 py-3 border-b border-[rgba(199,210,254,0.5)] bg-white/60 flex items-center gap-2">
          <div className="w-7 h-7 rounded-full bg-gradient-to-br from-[#4158d0] to-[#c850c0] flex items-center justify-center text-white">
            <Bot className="w-4 h-4" />
          </div>
          <div className="text-sm text-neutral-700">
            上传商品图片，AI 生成动态展示视频
          </div>
        </div>

        {/* 模式切换 */}
        <div className="px-4 pt-3 pb-0 flex gap-1 flex-wrap">
          {([["simple", "单片段", Video], ["storyboard", "分镜脚本", Film], ["animate", "动作驱动", Bot]] as const).map(([m, label, Icon]) => (
            <button
              key={m}
              onClick={() => setMode(m)}
              className={`flex items-center gap-1.5 h-8 px-3 rounded-lg text-xs font-semibold transition ${
                mode === m
                  ? "bg-gradient-to-br from-[#4158d0] to-[#c850c0] text-white shadow"
                  : "bg-[#f0f2ff] text-neutral-500 hover:text-[#4158d0]"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {label}
            </button>
          ))}
          {mode === "storyboard" && (
            <span className="ml-auto text-[10px] px-1.5 py-0.5 rounded bg-[rgba(200,80,192,0.1)] text-[#c850c0] font-semibold self-center">
              LLM+TTS+合成
            </span>
          )}
          {mode === "animate" && (
            <span className="ml-auto text-[10px] px-1.5 py-0.5 rounded bg-[rgba(65,88,208,0.1)] text-[#4158d0] font-semibold self-center">
              骨架驱动·童装友好
            </span>
          )}
        </div>

        <div className="flex-1 overflow-y-auto px-4 py-4">
          <div className="dd-card p-4 space-y-4">
            {/* 上传（两种模式共用） */}
            <div>
              <div className={labelCls}>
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
                    <div className="text-xs text-neutral-500">拖拽文件或点击上传</div>
                    <div className="text-[10px] text-neutral-400 mt-1">支持 JPG/PNG</div>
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

            {/* 单片段模式字段 */}
            {mode === "simple" && (<>
              <div>
                <div className={labelCls}>视频描述</div>
                <textarea
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  rows={3}
                  className="w-full rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] p-2.5 text-sm focus:outline-none focus:border-[#756aff] focus:bg-white"
                  placeholder="描述你想要的视频效果..."
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <div className={labelCls}>画面比例</div>
                  <select value={aspectRatio} onChange={(e) => setAspectRatio(e.target.value)} className={selectCls}>
                    <option value="9:16">9:16 竖屏</option>
                    <option value="16:9">16:9 横屏</option>
                    <option value="4:3">4:3</option>
                    <option value="3:4">3:4</option>
                    <option value="1:1">1:1</option>
                  </select>
                </div>
                <div>
                  <div className={labelCls}>时长</div>
                  <select value={duration} onChange={(e) => setDuration(Number(e.target.value))} className={selectCls}>
                    <option value={5}>5 秒</option>
                    <option value={10}>10 秒</option>
                  </select>
                </div>
                <div>
                  <div className={labelCls}>画质</div>
                  <select value={quality} onChange={(e) => setQuality(e.target.value as "basic" | "high")} className={selectCls}>
                    <option value="basic">标准 720p</option>
                    <option value="high">高清 1080p</option>
                  </select>
                </div>
              </div>
            </>)}

            {/* 动作驱动模式字段 */}
            {mode === "animate" && (<>
              <div>
                <div className={labelCls}>舞蹈动作模板<span className="text-red-500 ml-0.5">*</span></div>
                {loadingTemplates ? (
                  <div className="flex items-center gap-2 text-xs text-neutral-400 py-2"><Loader2 className="w-3 h-3 animate-spin" />加载模板中…</div>
                ) : danceTemplates.length > 0 ? (
                  <div className="grid grid-cols-2 gap-2">
                    {danceTemplates.map(t => (
                      <button
                        key={t.id}
                        onClick={() => { setSelectedTemplateId(t.id); setCustomVideoUrl(""); setCustomVideoFile(null); }}
                        className={`rounded-lg border p-2 text-left text-xs transition ${
                          selectedTemplateId === t.id
                            ? "border-[#756aff] bg-[#edeefe] text-[#4158d0] font-semibold"
                            : "border-[rgba(199,210,254,0.5)] bg-white/60 hover:border-[#756aff]"
                        }`}
                      >
                        <div className="font-medium truncate">{t.name}</div>
                        {t.preview_url && <div className="text-[10px] text-neutral-400 mt-0.5 truncate">有预览</div>}
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="text-[11px] text-neutral-400 py-1">暂无预设模板，请在下方填写参考视频 URL</div>
                )}
              </div>
              <div>
                <div className={labelCls}>或自定义参考视频</div>
                <div className="flex gap-2">
                  <input
                    type="url"
                    value={customVideoUrl}
                    onChange={(e) => { setCustomVideoUrl(e.target.value); setSelectedTemplateId(""); setCustomVideoFile(null); }}
                    placeholder="https://... （成人舞蹈视频，只提取骨架）"
                    disabled={!!customVideoFile}
                    className="flex-1 h-10 rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] px-3 text-sm focus:outline-none focus:border-[#756aff] disabled:opacity-50"
                  />
                  <input
                    ref={videoRef}
                    type="file"
                    accept="video/mp4,video/avi,video/mov,video/webm,.mp4,.avi,.mov,.webm"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) {
                        setCustomVideoFile(f);
                        setCustomVideoUrl("");
                        setSelectedTemplateId("");
                      }
                    }}
                  />
                  <button
                    type="button"
                    onClick={() => videoRef.current?.click()}
                    disabled={!!customVideoUrl}
                    className="h-10 px-3 rounded-lg border border-[rgba(65,88,208,0.3)] bg-white/60 text-xs font-medium text-[#4158d0] hover:bg-[#edeefe] disabled:opacity-50 flex items-center gap-1.5 shrink-0"
                  >
                    <Upload className="w-3.5 h-3.5" />
                    本地上传
                  </button>
                </div>
                {customVideoFile && (
                  <div className="text-[11px] text-[#059669] mt-1 truncate">
                    已选择: {customVideoFile.name}
                  </div>
                )}
              </div>
              <div>
                <div className={labelCls}>视频比例</div>
                <select value={aspectRatio} onChange={(e) => setAspectRatio(e.target.value)} className={selectCls}>
                  <option value="9:16">竖屏 9:16（推荐）</option>
                  <option value="1:1">方形 1:1</option>
                  <option value="16:9">横屏 16:9</option>
                </select>
              </div>
              <div className="rounded-lg bg-[#edfdf5] border border-[rgba(5,150,105,0.2)] px-3 py-2 text-[11px] text-[#059669]">
                💡 骨架驱动方式：参考视频只提取姿态骨架，不涉及人物内容，适合童装展示且无内容审核限制。
              </div>
            </>)}

            {/* 分镜脚本模式字段 */}
            {mode === "storyboard" && (<>
              <div>
                <div className={labelCls}>商品描述<span className="text-red-500 ml-0.5">*</span></div>
                <textarea
                  value={productInfo}
                  onChange={(e) => setProductInfo(e.target.value)}
                  rows={2}
                  className="w-full rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] p-2.5 text-sm focus:outline-none focus:border-[#756aff] focus:bg-white"
                  placeholder="例：纯棉儿童连衣裙，适合3-8岁，蓝白条纹…"
                />
              </div>
              <div>
                <div className={labelCls}>核心卖点<span className="text-red-500 ml-0.5">*</span></div>
                <textarea
                  value={sellingPoints}
                  onChange={(e) => setSellingPoints(e.target.value)}
                  rows={2}
                  className="w-full rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] p-2.5 text-sm focus:outline-none focus:border-[#756aff] focus:bg-white"
                  placeholder="例：纯棉亲肤、A字版型显瘦、手工刺绣细节"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <div className={labelCls}>分镜数</div>
                  <select value={nScenes} onChange={(e) => setNScenes(Number(e.target.value))} className={selectCls}>
                    <option value={3}>3 个分镜</option>
                    <option value={4}>4 个分镜</option>
                    <option value={5}>5 个分镜</option>
                  </select>
                </div>
                <div>
                  <div className={labelCls}>总时长</div>
                  <select value={totalDuration} onChange={(e) => setTotalDuration(Number(e.target.value))} className={selectCls}>
                    <option value={15}>约 15 秒</option>
                    <option value={30}>约 30 秒</option>
                  </select>
                </div>
              </div>
              <div className="rounded-lg bg-[#f0f8ff] border border-[rgba(65,88,208,0.2)] px-3 py-2 text-[11px] text-[#4158d0]">
                分镜模式将自动生成脚本 + 口播配音 + 多段视频，最终合成完整带货短视频，约需 3-5 分钟。
              </div>
            </>)}

          </div>
        </div>

        <div className="p-3 border-t border-[rgba(199,210,254,0.5)] bg-white/60">
          <button
            onClick={handleSubmit}
            disabled={submitting || uploadingCustomVideo || !file}
            className="dd-btn-primary w-full h-11 rounded-xl text-sm font-bold text-white flex items-center justify-center gap-2 disabled:opacity-50"
          >
            {submitting && <Loader2 className="w-4 h-4 animate-spin" />}
            生成视频
          </button>
          <div className="text-center text-[11px] text-neutral-400 mt-1.5">
            {mode === "storyboard" ? "分镜模式约需 3-5 分钟" : mode === "animate" ? "动作驱动约需 1-3 分钟" : "单片段约需 30-90 秒"}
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
  const isStoryboard = settings.video_mode === "storyboard";

  if (isStoryboard) {
    return <StoryboardTaskView task={task} settings={settings} onNew={onNew} />;
  }
  return <SimpleVideoTaskView task={task} settings={settings} onNew={onNew} />;
}

// ── 单片段视频查看 ─────────────────────────────────────────────────

function SimpleVideoTaskView({ task, settings, onNew }: { task: Task; settings: Record<string, any>; onNew?: () => void }) {
  const floor = task.floors?.[0];
  const currentVariant = floor?.variants.find((v) => v.is_current);
  const errorVariant = floor?.variants.find(
    (v: any) => !v.video_url && !v.image_url && (v.quality as any)?.error
  );
  const errorMsg = (errorVariant?.quality as any)?.error || null;

  const isGenerating = task.status === "generating";
  const isDone = task.status === "done";
  const isFailed = task.status === "failed";
  const sourceImageUrl: string | undefined = settings.video_image_url || (task.upload_ids?.[0] as any);

  return (
    <div className="flex h-full">
      <div className="w-[440px] min-w-[440px] border-r border-[rgba(199,210,254,0.5)] bg-white/40 flex flex-col">
        <TaskViewHeader task={task} onNew={onNew} icon={<Video className="w-4 h-4" />} />
        <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4">
          <div className="dd-card p-4 space-y-3">
            <StatusBadge task={task} />
            {sourceImageUrl && (
              <div>
                <div className="text-[12px] text-neutral-500 mb-1">原图</div>
                <img src={api.apiUrl(sourceImageUrl)} alt="source"
                  className="w-full max-h-48 object-contain rounded-lg border border-[rgba(199,210,254,0.5)] bg-neutral-50" />
              </div>
            )}
            <div>
              <div className="text-[12px] text-neutral-500 mb-1">视频描述</div>
              <div className="text-[13px] text-neutral-700 whitespace-pre-wrap break-words">
                {settings.video_prompt || floor?.prompt || "—"}
              </div>
            </div>
            <div className="grid grid-cols-3 gap-2 text-center">
              <Stat label="比例" value={settings.video_ratio || "—"} />
              <Stat label="时长" value={(currentVariant as any)?.duration_sec ? `${currentVariant.duration_sec}s` : settings.video_duration ? `${settings.video_duration}s` : "—"} />
              <Stat label="画质" value={settings.video_resolution || "—"} />
            </div>
            {isFailed && errorMsg && (
              <div className="rounded-lg bg-[#fff5f5] border border-[#fecaca] px-3 py-2 text-xs text-[#b91c1c] break-words">{errorMsg}</div>
            )}
          </div>
        </div>
      </div>

      <div className="flex-1 overflow-hidden flex flex-col">
        <div className="px-5 py-3 border-b border-[rgba(199,210,254,0.5)] bg-white/70 flex items-center justify-between">
          <div className="text-sm font-semibold">视频成品</div>
          {(currentVariant as any)?.video_url && (
            <a href={currentVariant.video_url} download target="_blank" rel="noopener noreferrer"
              className="dd-button-soft !h-8 !min-h-8 !px-3 gap-1.5 !text-xs">
              <Download className="w-3.5 h-3.5" />下载
            </a>
          )}
        </div>
        <div className="flex-1 overflow-y-auto p-6 flex items-center justify-center bg-[#f7f8ff]">
          {isDone && (currentVariant as any)?.video_url ? (
            <video src={currentVariant.video_url} controls loop
              className="max-h-full max-w-full rounded-xl shadow-lg bg-black"
              poster={sourceImageUrl ? api.apiUrl(sourceImageUrl) : undefined} />
          ) : isGenerating ? (
            <GeneratingPlaceholder message="视频生成中…" sub="通常 30-90 秒，刷新页面也不会丢" />
          ) : isFailed ? (
            <FailedPlaceholder msg={errorMsg} onNew={onNew} />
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

// ── 分镜脚本视频查看 ──────────────────────────────────────────────

function StoryboardTaskView({ task, settings, onNew }: { task: Task; settings: Record<string, any>; onNew?: () => void }) {
  const floors = task.floors || [];
  const finalVideoUrl: string | undefined = settings.final_video_url;
  const composeSkipped = !!settings.compose_skipped;
  const partialFailures: number = settings.partial_failures || 0;
  const isDone = task.status === "done";
  const isGenerating = task.status === "generating";
  const isFailed = task.status === "failed";
  const errorMsg: string | undefined = settings.error;
  const sourceImageUrl: string | undefined = settings.video_image_url || (task.upload_ids?.[0] as any);

  return (
    <div className="flex h-full">
      {/* 左:分镜列表 */}
      <div className="w-[440px] min-w-[440px] border-r border-[rgba(199,210,254,0.5)] bg-white/40 flex flex-col">
        <TaskViewHeader task={task} onNew={onNew} icon={<Film className="w-4 h-4" />} />
        <div className="flex-1 overflow-y-auto px-4 py-3 space-y-3">
          <div className="flex items-center gap-2 mb-1">
            <StatusBadge task={task} />
            <span className="text-[10px] text-neutral-400">{floors.length} 个分镜</span>
          </div>
          {isDone && partialFailures > 0 && (
            <div className="text-[11px] text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
              ⚠ {partialFailures} 个分镜生成失败，最终视频可能不完整
            </div>
          )}

          {floors.map((floor, i) => {
            const variant = floor.variants?.find((v) => v.is_current);
            const hasVideo = !!variant?.video_url;
            const hasAudio = !!(variant as any)?.audio_url;
            const qj = variant?.quality ? variant.quality as any : null;
            const voiceover = qj?.voiceover_text || "";
            return (
              <div key={floor.id} className="dd-card p-3 space-y-2">
                <div className="flex items-center gap-2">
                  <div className="w-5 h-5 rounded-full bg-gradient-to-br from-[#4158d0] to-[#c850c0] text-white text-[10px] font-bold flex items-center justify-center shrink-0">
                    {i + 1}
                  </div>
                  <div className="text-xs font-semibold text-neutral-700 flex-1 truncate">{floor.name}</div>
                  <div className="flex items-center gap-1">
                    {hasVideo
                      ? <span className="text-[10px] bg-[#d1fae5] text-[#059669] px-1.5 rounded font-semibold">视频 ✓</span>
                      : isGenerating
                      ? <Loader2 className="w-3 h-3 animate-spin text-[#756aff]" />
                      : <span className="text-[10px] bg-[#fee2e2] text-[#dc2626] px-1.5 rounded font-semibold">待生成</span>
                    }
                    {hasAudio && <span className="text-[10px] bg-[#dbeafe] text-[#1d4ed8] px-1.5 rounded font-semibold">配音 ✓</span>}
                  </div>
                </div>
                {floor.scene_brief && (
                  <div className="text-[11px] text-neutral-500 leading-relaxed">{floor.scene_brief}</div>
                )}
                {voiceover && (
                  <div className="text-[11px] text-[#4158d0] bg-[#f0f2ff] rounded px-2 py-1">
                    🎙 {voiceover}
                  </div>
                )}
                {hasVideo && variant?.video_url && (
                  <video src={variant.video_url} controls muted
                    className="w-full rounded-lg bg-black max-h-32 object-contain" />
                )}
              </div>
            );
          })}

          {isFailed && errorMsg && (
            <div className="rounded-lg bg-[#fff5f5] border border-[#fecaca] px-3 py-2 text-xs text-[#b91c1c] break-words">{errorMsg}</div>
          )}
        </div>
      </div>

      {/* 右:最终合成视频 */}
      <div className="flex-1 overflow-hidden flex flex-col">
        <div className="px-5 py-3 border-b border-[rgba(199,210,254,0.5)] bg-white/70 flex items-center justify-between">
          <div className="text-sm font-semibold">合成成片</div>
          {finalVideoUrl && (
            <a href={finalVideoUrl} download target="_blank" rel="noopener noreferrer"
              className="dd-button-soft !h-8 !min-h-8 !px-3 gap-1.5 !text-xs">
              <Download className="w-3.5 h-3.5" />下载
            </a>
          )}
        </div>
        <div className="flex-1 overflow-y-auto p-6 flex items-center justify-center bg-[#f7f8ff]">
          {isDone && finalVideoUrl ? (
            <video src={finalVideoUrl} controls loop
              className="max-h-full max-w-full rounded-xl shadow-lg bg-black"
              poster={sourceImageUrl ? api.apiUrl(sourceImageUrl) : undefined} />
          ) : isDone && composeSkipped ? (
            <div className="text-center max-w-sm">
              <Film className="w-10 h-10 mx-auto mb-3 text-[#756aff]" />
              <div className="text-sm text-neutral-700 font-semibold mb-1">分镜已完成（未合成）</div>
              <div className="text-xs text-neutral-400">服务器暂未安装 ffmpeg，各分镜视频可在左侧单独播放</div>
            </div>
          ) : isGenerating ? (
            <GeneratingPlaceholder message="分镜视频生成中…" sub="LLM 脚本 → TTS 配音 → Seedance 视频 → FFmpeg 合成，约需 3-5 分钟" />
          ) : isFailed ? (
            <FailedPlaceholder msg={errorMsg} onNew={onNew} />
          ) : (
            <div className="text-center text-neutral-400">
              <Film className="w-12 h-12 mx-auto mb-2 text-neutral-300" />
              <div className="text-xs">合成视频将在这里播放</div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// ── 共享子组件 ─────────────────────────────────────────────────────

function TaskViewHeader({ task, onNew, icon }: { task: Task; onNew?: () => void; icon: React.ReactNode }) {
  return (
    <div className="px-4 py-3 border-b border-[rgba(199,210,254,0.5)] bg-white/60 flex items-center gap-2">
      <div className="w-7 h-7 rounded-full bg-gradient-to-br from-[#4158d0] to-[#c850c0] flex items-center justify-center text-white">
        {icon}
      </div>
      <div className="text-sm text-neutral-700 flex-1 truncate">{task.title}</div>
      {onNew && (
        <button onClick={onNew} className="dd-button-soft !h-7 !min-h-7 !px-2 gap-1 !text-xs">
          <Plus className="w-3 h-3" />新建
        </button>
      )}
    </div>
  );
}

function StatusBadge({ task }: { task: Task }) {
  const isDone = task.status === "done";
  const isFailed = task.status === "failed";
  return (
    <span className={`text-[10px] px-1.5 py-0.5 rounded font-semibold ${
      isDone ? "bg-[#d1fae5] text-[#059669]" : isFailed ? "bg-[#fecaca] text-[#b91c1c]" : "bg-[#fed7aa] text-[#c2410c]"
    }`}>
      {isDone ? "已完成" : isFailed ? "失败" : "生成中"}
    </span>
  );
}

function GeneratingPlaceholder({ message, sub }: { message: string; sub: string }) {
  return (
    <div className="text-center">
      <Loader2 className="w-10 h-10 animate-spin text-[#756aff] mx-auto mb-3" />
      <div className="text-sm text-[#4158d0] font-semibold">{message}</div>
      <div className="text-xs text-neutral-400 mt-1">{sub}</div>
    </div>
  );
}

function FailedPlaceholder({ msg, onNew }: { msg?: string; onNew?: () => void }) {
  return (
    <div className="text-center max-w-md">
      <div className="text-4xl mb-3">⚠️</div>
      <div className="text-sm text-[#b91c1c] font-semibold mb-2">视频生成失败</div>
      <div className="text-xs text-neutral-500 break-words">{msg || "未知错误"}</div>
      {onNew && (
        <button onClick={onNew} className="dd-button mt-4 !h-8 !min-h-8 !px-3 !text-xs gap-1">
          <Plus className="w-3.5 h-3.5" />重新创建
        </button>
      )}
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
