"use client";

import { useEffect, useRef, useCallback, useState } from "react";
import { useDanceStore } from "@/lib/dance-store";
import { useAppStore } from "@/lib/store";
import {
  generateDanceVideo,
  getDanceTaskStatus,
  getDanceTemplates,
  getDanceMusic,
  getDancePrompts,
  uploadDanceTemplate,
  uploadDanceMusic,
  getFullUrl,
  uploadFile,
} from "@/lib/api";
import { Button } from "@/components/ui/button";
import {
  Video,
  Upload,
  Play,
  Loader2,
  Music,
  Download,
  Trash2,
  ImageIcon,
  Check,
  Clock,
  AlertCircle,
  Plus,
  Sparkles,
} from "lucide-react";

const sidebarSteps = [
  { key: "image", label: "上传服装图", num: 1 },
  { key: "template", label: "选择舞蹈模板", num: 2 },
  { key: "params", label: "配乐 & 参数", num: 3 },
  { key: "generate", label: "生成", num: 4 },
] as const;

export function DanceVideoPanel() {
  const templates = useDanceStore((s) => s.templates);
  const setTemplates = useDanceStore((s) => s.setTemplates);
  const selectedTemplateId = useDanceStore((s) => s.selectedTemplateId);
  const setSelectedTemplateId = useDanceStore((s) => s.setSelectedTemplateId);
  const uploadedVideoUrl = useDanceStore((s) => s.uploadedVideoUrl);
  const setUploadedVideoUrl = useDanceStore((s) => s.setUploadedVideoUrl);
  const musicList = useDanceStore((s) => s.musicList);
  const setMusicList = useDanceStore((s) => s.setMusicList);
  const selectedMusicId = useDanceStore((s) => s.selectedMusicId);
  const setSelectedMusicId = useDanceStore((s) => s.setSelectedMusicId);
  const uploadedMusicUrl = useDanceStore((s) => s.uploadedMusicUrl);
  const setUploadedMusicUrl = useDanceStore((s) => s.setUploadedMusicUrl);
  const inputImageUrl = useDanceStore((s) => s.inputImageUrl);
  const setInputImageUrl = useDanceStore((s) => s.setInputImageUrl);
  const duration = useDanceStore((s) => s.duration);
  const setDuration = useDanceStore((s) => s.setDuration);
  const aspectRatio = useDanceStore((s) => s.aspectRatio);
  const setAspectRatio = useDanceStore((s) => s.setAspectRatio);
  const quality = useDanceStore((s) => s.quality);
  const setQuality = useDanceStore((s) => s.setQuality);
  const currentTaskId = useDanceStore((s) => s.currentTaskId);
  const setCurrentTaskId = useDanceStore((s) => s.setCurrentTaskId);
  const taskStatus = useDanceStore((s) => s.taskStatus);
  const setTaskStatus = useDanceStore((s) => s.setTaskStatus);
  const isGenerating = useDanceStore((s) => s.isGenerating);
  const setIsGenerating = useDanceStore((s) => s.setIsGenerating);
  const history = useDanceStore((s) => s.history);
  const addHistory = useDanceStore((s) => s.addHistory);
  const clearHistory = useDanceStore((s) => s.clearHistory);
  const resetTask = useDanceStore((s) => s.resetTask);

  const batchResult = useAppStore((s) => s.batchResult);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const templateInputRef = useRef<HTMLInputElement>(null);
  const videoInputRef = useRef<HTMLInputElement>(null);
  const musicInputRef = useRef<HTMLInputElement>(null);
  const audioInputRef = useRef<HTMLInputElement>(null);
  const [uploadingImage, setUploadingImage] = useState(false);
  const [uploadingVideo, setUploadingVideo] = useState(false);
  const [uploadingAudio, setUploadingAudio] = useState(false);
  const [promptTemplates, setPromptTemplates] = useState<any[]>([]);
  const [selectedPromptId, setSelectedPromptId] = useState("");
  const [customPrompt, setCustomPrompt] = useState("");

  useEffect(() => {
    getDanceTemplates()
      .then(setTemplates)
      .catch(() => {});
    getDanceMusic()
      .then(setMusicList)
      .catch(() => {});
    getDancePrompts()
      .then((data) => setPromptTemplates(data.templates || []))
      .catch(() => {});
  }, [setTemplates, setMusicList]);

  const startPolling = useCallback(
    (taskId: string) => {
      if (pollRef.current) clearInterval(pollRef.current);
      pollRef.current = setInterval(async () => {
        try {
          const status = await getDanceTaskStatus(taskId);
          setTaskStatus(status);
          if (status.status === "completed" || status.status === "succeeded" || status.status === "failed") {
            if (pollRef.current) clearInterval(pollRef.current);
            pollRef.current = null;
            setIsGenerating(false);

            if ((status.status === "completed" || status.status === "succeeded") && status.video_url) {
              addHistory({
                id: taskId,
                imageUrl: inputImageUrl,
                templateId: selectedTemplateId || "",
                musicId: selectedMusicId || null,
                videoUrl: status.video_url,
                createdAt: Date.now(),
              });
            }
          }
        } catch {
          // keep polling on transient errors
        }
      }, 5000);
    },
    [setTaskStatus, setIsGenerating, addHistory, inputImageUrl, selectedTemplateId, selectedMusicId]
  );

  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  const handleGenerate = async () => {
    if (!inputImageUrl) return;

    setIsGenerating(true);
    setTaskStatus(null);
    try {
      // 获取提示词
      let finalPrompt = customPrompt;
      if (!finalPrompt && selectedPromptId) {
        const template = promptTemplates.find(t => t.id === selectedPromptId);
        if (template) finalPrompt = template.prompt;
      }
      
      const result = await generateDanceVideo({
        image_url: inputImageUrl.startsWith("http")
          ? inputImageUrl
          : `${window.location.origin}${inputImageUrl}`,
        dance_template_id: selectedTemplateId || "custom",
        dance_video_url: uploadedVideoUrl || undefined,
        music_id: selectedMusicId || undefined,
        music_url: uploadedMusicUrl || undefined,
        duration,
        aspect_ratio: aspectRatio,
        quality,
        prompt: finalPrompt || undefined,
      });
      
      // Check if task_id is empty (indicates failure)
      if (!result.task_id) {
        throw new Error(result.message || "任务提交失败，未返回任务ID");
      }
      
      setCurrentTaskId(result.task_id);
      setTaskStatus({
        task_id: result.task_id,
        status: "pending",
        progress: 0,
        video_url: null,
        error: null,
      });
      startPolling(result.task_id);
    } catch (e: any) {
      console.error("Dance video generation failed:", e);
      setIsGenerating(false);
      setTaskStatus({
        task_id: "",
        status: "failed",
        progress: 0,
        video_url: null,
        error: e.message || "生成失败，请检查输入参数和后端服务状态",
      });
    }
  };

  const handleImageUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingImage(true);
    try {
      const res = await uploadFile(file, "dance");
      setInputImageUrl(res.url);
    } catch {
    } finally {
      setUploadingImage(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const handleVideoUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingVideo(true);
    try {
      const res = await uploadDanceTemplate(file);
      const fullUrl = getFullUrl(res.video_url);
      setUploadedVideoUrl(fullUrl);
    } catch {
    } finally {
      setUploadingVideo(false);
      if (videoInputRef.current) videoInputRef.current.value = "";
    }
  };

  const handleAudioUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingAudio(true);
    try {
      const res = await uploadDanceMusic(file);
      const fullUrl = getFullUrl(res.url);
      setUploadedMusicUrl(fullUrl);
    } catch {
    } finally {
      setUploadingAudio(false);
      if (audioInputRef.current) audioInputRef.current.value = "";
    }
  };

  const handleTemplateUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const res = await uploadDanceTemplate(file);
      setTemplates([...templates, {
        id: res.id,
        name: res.name,
        preview_url: res.preview_url,
        video_url: res.video_url,
        duration: 10,
        description: "自定义模板",
      }]);
      setSelectedTemplateId(res.id);
    } catch {}
    if (templateInputRef.current) templateInputRef.current.value = "";
  };

  const handleMusicUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const res = await uploadDanceMusic(file);
      setMusicList([...musicList, {
        id: res.id,
        name: res.name,
        url: res.url,
        duration: 15,
        description: "自定义配乐",
      }]);
      setSelectedMusicId(res.id);
    } catch {}
    if (musicInputRef.current) musicInputRef.current.value = "";
  };

  const tryonImages: string[] = [];
  if (batchResult?.mainImages) tryonImages.push(...batchResult.mainImages);

  const canGenerate = inputImageUrl && !isGenerating;

  // Determine step completion
  const stepDone = {
    image: !!inputImageUrl,
    template: !!selectedTemplateId || !!uploadedVideoUrl,
    params: true,
    generate: false,
  };

  return (
    <div className="flex h-full">
      {/* Left sidebar - step wizard */}
      <aside className="w-72 border-r border-slate-200 bg-white overflow-y-auto flex-shrink-0">
        <div className="relative">
          {sidebarSteps.map((step, idx) => {
            const done = stepDone[step.key];
            const isLast = idx === sidebarSteps.length - 1;

            return (
              <div key={step.key} className="relative">
                {/* Step header with indicator */}
                <div className="flex items-center gap-3 px-4 pt-4 pb-2">
                  {/* Step circle */}
                  <div
                    className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold flex-shrink-0 transition-all ${
                      done
                        ? "bg-emerald-500 text-white"
                        : "bg-indigo-500 text-white"
                    }`}
                  >
                    {done ? (
                      <Check className="w-3.5 h-3.5" />
                    ) : (
                      step.num
                    )}
                  </div>
                  {/* Step label */}
                  <span
                    className={`text-xs font-semibold uppercase tracking-wider ${
                      done ? "text-emerald-600" : "text-slate-600"
                    }`}
                  >
                    {step.label}
                  </span>
                </div>

                {/* Connector line on the left */}
                {!isLast && (
                  <div
                    className={`absolute left-[2.05rem] top-[2.75rem] w-0.5 h-full ${
                      done ? "bg-emerald-300" : "bg-slate-200"
                    }`}
                    style={{ zIndex: 0 }}
                  />
                )}

                {/* Step content */}
                <div className="pl-[3.25rem] pr-4 pb-4 relative z-10">
                  {step.key === "image" && (
                    <>
                      {inputImageUrl ? (
                        <div className="relative group">
                          <img
                            src={getFullUrl(inputImageUrl)}
                            alt="输入图"
                            className="w-full aspect-[3/4] object-cover rounded-lg border border-slate-200"
                          />
                          <button
                            onClick={() => setInputImageUrl("")}
                            className="absolute top-1 right-1 bg-black/50 text-white rounded-full p-1 opacity-0 group-hover:opacity-100 transition-opacity"
                          >
                            <Trash2 className="w-3 h-3" />
                          </button>
                        </div>
                      ) : (
                        <div className="space-y-2">
                          <button
                            onClick={() => fileInputRef.current?.click()}
                            className="w-full h-28 border-2 border-dashed border-slate-300 rounded-lg flex flex-col items-center justify-center gap-1 text-slate-400 hover:border-indigo-400 hover:text-indigo-500 transition-colors"
                          >
                            {uploadingImage ? (
                              <Loader2 className="w-5 h-5 animate-spin" />
                            ) : (
                              <>
                                <Upload className="w-5 h-5" />
                                <span className="text-xs">上传图片</span>
                              </>
                            )}
                          </button>
                          <input
                            ref={fileInputRef}
                            type="file"
                            accept="image/*"
                            className="hidden"
                            onChange={handleImageUpload}
                          />
                        </div>
                      )}

                      {tryonImages.length > 0 && !inputImageUrl && (
                        <div className="mt-2">
                          <p className="text-xs text-slate-400 mb-1">或从试穿结果选择：</p>
                          <div className="grid grid-cols-3 gap-1">
                            {tryonImages.slice(0, 6).map((url, i) => (
                              <button
                                key={i}
                                onClick={() => setInputImageUrl(url)}
                                className="aspect-square rounded border border-slate-200 overflow-hidden hover:border-indigo-400 transition-colors"
                              >
                                <img
                                  src={getFullUrl(url)}
                                  alt={`试穿 ${i + 1}`}
                                  className="w-full h-full object-cover"
                                />
                              </button>
                            ))}
                          </div>
                        </div>
                      )}
                    </>
                  )}

                  {step.key === "template" && (
                    <>
                      {/* 纯服装图模式开关 */}
                      <div className="flex items-center justify-end mb-2">
                        <button
                          onClick={() => templateInputRef.current?.click()}
                          className="text-xs text-indigo-500 hover:text-indigo-700 flex items-center gap-0.5"
                        >
                          <Plus className="w-3 h-3" /> 上传到模板库
                        </button>
                        <input
                          ref={templateInputRef}
                          type="file"
                          accept="video/mp4"
                          className="hidden"
                          onChange={handleTemplateUpload}
                        />
                      </div>
                      
                      {/* 直接上传参考视频 */}
                      <div className="mb-3">
                        <button
                          onClick={() => videoInputRef.current?.click()}
                          className="w-full py-2.5 px-3 border-2 border-dashed border-indigo-300 rounded-lg text-sm text-indigo-600 hover:bg-indigo-50 transition-colors flex items-center justify-center gap-2"
                        >
                          {uploadingVideo ? (
                            <>
                              <Loader2 className="w-4 h-4 animate-spin" />
                              上传中...
                            </>
                          ) : (
                            <>
                              <Upload className="w-4 h-4" />
                              直接上传参考视频
                            </>
                          )}
                        </button>
                        <input
                          ref={videoInputRef}
                          type="file"
                          accept="video/*"
                          className="hidden"
                          onChange={handleVideoUpload}
                        />
                        {uploadedVideoUrl && (
                          <div className="mt-1 text-xs text-green-600 flex items-center gap-1">
                            <Check className="w-3 h-3" />
                            参考视频已上传
                          </div>
                        )}
                      </div>
                      
                      {templates.length === 0 ? (
                        <button
                          onClick={() => templateInputRef.current?.click()}
                          className="w-full h-32 border-2 border-dashed border-slate-300 rounded-lg flex flex-col items-center justify-center gap-2 text-slate-400 hover:border-indigo-400 hover:text-indigo-500 transition-colors"
                        >
                          <Video className="w-8 h-8" />
                          <span className="text-xs font-medium">拖拽 MP4 视频到此处</span>
                          <span className="text-[10px]">或点击上传</span>
                          <span className="text-[10px] text-slate-300">支持 MP4 格式, 建议 10-15 秒</span>
                        </button>
                      ) : (
                        <div className="grid grid-cols-2 gap-1.5">
                          {templates.map((t) => (
                            <button
                              key={t.id}
                              onClick={() => setSelectedTemplateId(t.id)}
                              className={`relative aspect-video rounded-lg overflow-hidden border-2 transition-all ${
                                selectedTemplateId === t.id
                                  ? "border-indigo-500 ring-2 ring-indigo-200"
                                  : "border-slate-200 hover:border-slate-300"
                              }`}
                            >
                              {t.preview_url.endsWith(".mp4") ? (
                                <video
                                  src={getFullUrl(t.preview_url)}
                                  className="w-full h-full object-cover"
                                  muted
                                  loop
                                  onMouseEnter={(e) => (e.target as HTMLVideoElement).play()}
                                  onMouseLeave={(e) => {
                                    const v = e.target as HTMLVideoElement;
                                    v.pause();
                                    v.currentTime = 0;
                                  }}
                                />
                              ) : (
                                <img
                                  src={getFullUrl(t.preview_url)}
                                  alt={t.name}
                                  className="w-full h-full object-cover"
                                />
                              )}
                              {selectedTemplateId === t.id && (
                                <div className="absolute top-0.5 right-0.5 bg-indigo-500 rounded-full p-0.5">
                                  <Check className="w-2.5 h-2.5 text-white" />
                                </div>
                              )}
                              <div className="absolute bottom-0 inset-x-0 bg-gradient-to-t from-black/60 to-transparent px-1 py-0.5">
                                <span className="text-[10px] text-white font-medium">{t.name}</span>
                              </div>
                            </button>
                          ))}
                        </div>
                      )}

                      {/* 提示词选择 */}
                      <div className="space-y-2 mb-3">
                        <label className="text-xs font-medium text-slate-600">选择提示词模板</label>
                        <select
                          value={selectedPromptId}
                          onChange={(e) => setSelectedPromptId(e.target.value)}
                          className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                        >
                          <option value="">选择模板...</option>
                          {promptTemplates.map((t) => (
                            <option key={t.id} value={t.id}>{t.name}</option>
                          ))}
                        </select>
                        
                        <div>
                          <label className="text-xs font-medium text-slate-600">或自定义提示词</label>
                          <textarea
                            value={customPrompt}
                            onChange={(e) => setCustomPrompt(e.target.value)}
                            placeholder="描述你想要的视频效果..."
                            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 mt-1"
                            rows={3}
                          />
                        </div>
                      </div>
                    </>
                  )}

                  {step.key === "params" && (
                    <>
                      {/* Music */}
                      <div className="mb-3">
                        <div className="flex items-center justify-between mb-1.5">
                          <span className="text-xs text-slate-500">配乐（可选）</span>
                          <button
                            onClick={() => musicInputRef.current?.click()}
                            className="text-xs text-indigo-500 hover:text-indigo-700 flex items-center gap-0.5"
                          >
                            <Plus className="w-3 h-3" /> 上传到库
                          </button>
                          <input
                            ref={musicInputRef}
                            type="file"
                            accept=".mp3,.wav"
                            className="hidden"
                            onChange={handleMusicUpload}
                          />
                        </div>
                        
                        {/* 直接上传配乐 */}
                        <div className="mb-2">
                          <button
                            onClick={() => audioInputRef.current?.click()}
                            className="w-full py-2 px-3 border-2 border-dashed border-indigo-300 rounded-lg text-sm text-indigo-600 hover:bg-indigo-50 transition-colors flex items-center justify-center gap-2"
                          >
                            {uploadingAudio ? (
                              <>
                                <Loader2 className="w-4 h-4 animate-spin" />
                                上传中...
                              </>
                            ) : (
                              <>
                                <Music className="w-4 h-4" />
                                直接上传配乐
                              </>
                            )}
                          </button>
                          <input
                            ref={audioInputRef}
                            type="file"
                            accept="audio/*"
                            className="hidden"
                            onChange={handleAudioUpload}
                          />
                          {uploadedMusicUrl && (
                            <div className="mt-1 text-xs text-green-600 flex items-center gap-1">
                              <Check className="w-3 h-3" />
                              配乐已上传
                            </div>
                          )}
                        </div>
                        
                        <div className="space-y-1">
                          <button
                            onClick={() => setSelectedMusicId(null)}
                            className={`w-full text-left px-2 py-1.5 rounded text-xs transition-colors ${
                              selectedMusicId === null
                                ? "bg-indigo-50 text-indigo-700"
                                : "text-slate-500 hover:bg-slate-50"
                            }`}
                          >
                            无配乐（使用 AI 自动音频）
                          </button>
                          {musicList.map((m) => (
                            <button
                              key={m.id}
                              onClick={() => setSelectedMusicId(m.id)}
                              className={`w-full text-left px-2 py-1.5 rounded text-xs flex items-center gap-1.5 transition-colors ${
                                selectedMusicId === m.id
                                  ? "bg-indigo-50 text-indigo-700"
                                  : "text-slate-500 hover:bg-slate-50"
                              }`}
                            >
                              <Music className="w-3 h-3 flex-shrink-0" />
                              {m.name}
                            </button>
                          ))}
                        </div>
                      </div>

                      {/* Duration */}
                      <div className="mb-3">
                        <label className="text-xs text-slate-500 mb-1 block">
                          时长: {duration}秒
                        </label>
                        <input
                          type="range"
                          min={4}
                          max={15}
                          value={duration}
                          onChange={(e) => setDuration(Number(e.target.value))}
                          className="w-full h-1.5 accent-indigo-500"
                        />
                        <div className="flex justify-between text-[10px] text-slate-400">
                          <span>4s</span>
                          <span>15s</span>
                        </div>
                      </div>

                      {/* Aspect ratio */}
                      <div className="mb-3">
                        <label className="text-xs text-slate-500 mb-1 block">画面比例</label>
                        <div className="grid grid-cols-3 gap-1">
                          {["9:16", "16:9", "1:1"].map((r) => (
                            <button
                              key={r}
                              onClick={() => setAspectRatio(r)}
                              className={`text-xs py-1 rounded border transition-colors ${
                                aspectRatio === r
                                  ? "border-indigo-500 bg-indigo-50 text-indigo-700"
                                  : "border-slate-200 text-slate-500 hover:border-slate-300"
                              }`}
                            >
                              {r}
                            </button>
                          ))}
                        </div>
                      </div>

                      {/* Quality */}
                      <div>
                        <label className="text-xs text-slate-500 mb-1 block">视频质量</label>
                        <div className="grid grid-cols-2 gap-1">
                          {[
                            { value: "basic", label: "标准" },
                            { value: "high", label: "高清 (2K)" },
                          ].map((q) => (
                            <button
                              key={q.value}
                              onClick={() => setQuality(q.value)}
                              className={`text-xs py-1 rounded border transition-colors ${
                                quality === q.value
                                  ? "border-indigo-500 bg-indigo-50 text-indigo-700"
                                  : "border-slate-200 text-slate-500 hover:border-slate-300"
                              }`}
                            >
                              {q.label}
                            </button>
                          ))}
                        </div>
                      </div>
                    </>
                  )}

                  {step.key === "generate" && (
                    <>
                      <Button
                        onClick={handleGenerate}
                        disabled={!canGenerate}
                        className="w-full bg-gradient-to-r from-indigo-500 to-purple-500 hover:from-indigo-600 hover:to-purple-600 text-white"
                      >
                        {isGenerating ? (
                          <>
                            <Loader2 className="w-4 h-4 mr-1.5 animate-spin" />
                            生成中...
                          </>
                        ) : (
                          <>
                            <Video className="w-4 h-4 mr-1.5" />
                            生成跳舞视频
                          </>
                        )}
                      </Button>
                      <p className="text-[10px] text-slate-400 text-center mt-1.5">
                        预估费用: ${(duration * (quality === "high" ? 0.1 : 0.081)).toFixed(2)}
                      </p>
                    </>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </aside>

      {/* Main area */}
      <main className="flex-1 p-6 overflow-y-auto">
        {/* Current task status */}
        {taskStatus && (
          <div className="mb-6">
            <h2 className="text-sm font-semibold text-slate-700 mb-3">当前任务</h2>
            <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
              {taskStatus.status === "completed" && taskStatus.video_url ? (
                <div className="space-y-4">
                  <div className="flex justify-center">
                    <video
                      src={taskStatus.video_url}
                      controls
                      autoPlay
                      loop
                      className="max-h-[500px] rounded-lg shadow-lg"
                    />
                  </div>
                  <div className="flex justify-center gap-2">
                    <a
                      href={taskStatus.video_url}
                      download
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      <Button variant="outline" size="sm">
                        <Download className="w-3.5 h-3.5 mr-1" />
                        下载视频
                      </Button>
                    </a>
                    <Button variant="ghost" size="sm" onClick={resetTask}>
                      生成新视频
                    </Button>
                  </div>
                </div>
              ) : taskStatus.status === "failed" ? (
                <div className="text-center py-6">
                  <AlertCircle className="w-10 h-10 text-red-400 mx-auto mb-2" />
                  <p className="text-sm text-red-600 font-medium">生成失败</p>
                  <p className="text-xs text-red-400 mt-1">{taskStatus.error}</p>
                  <Button
                    variant="outline"
                    size="sm"
                    className="mt-3"
                    onClick={resetTask}
                  >
                    重试
                  </Button>
                </div>
              ) : (
                <div className="text-center py-6">
                  <Loader2 className="w-10 h-10 text-indigo-400 mx-auto mb-3 animate-spin" />
                  <p className="text-sm text-slate-600 font-medium">
                    视频生成中...
                  </p>
                  <div className="mt-3 max-w-xs mx-auto">
                    <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                      <div
                        className="h-full bg-gradient-to-r from-indigo-500 to-purple-500 rounded-full transition-all duration-500"
                        style={{ width: `${taskStatus.progress}%` }}
                      />
                    </div>
                    <p className="text-xs text-slate-400 mt-1">
                      {taskStatus.progress.toFixed(0)}% - 预计需要 30-90 秒
                    </p>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {/* Empty state with guide cards */}
        {!taskStatus && history.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full text-center">
            <div className="relative mb-6">
              <div className="absolute inset-0 bg-gradient-to-br from-indigo-200/40 to-purple-200/40 rounded-full blur-2xl scale-150" />
              <Video className="relative w-16 h-16 text-indigo-400" />
            </div>
            <h3 className="text-lg font-medium text-slate-600 mb-1">
              跳舞视频生成
            </h3>
            <p className="text-sm text-slate-400 max-w-sm mb-8">
              上传换装图片，选择舞蹈模板和配乐，AI 将生成穿着你的服装跳舞的视频
            </p>

            {/* Quick start cards */}
            <div className="grid grid-cols-3 gap-4 max-w-lg">
              {[
                { icon: Upload, title: "上传换装图", desc: "选择模特试穿后的服装图片", num: "1" },
                { icon: Video, title: "选择舞蹈模板", desc: "从模板库中选择或上传 MP4", num: "2" },
                { icon: Sparkles, title: "一键生成", desc: "AI 自动生成跳舞视频", num: "3" },
              ].map((card) => (
                <div
                  key={card.num}
                  className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm hover:shadow-md transition-shadow"
                >
                  <div className="w-10 h-10 rounded-full bg-indigo-50 flex items-center justify-center mx-auto mb-3">
                    <card.icon className="w-5 h-5 text-indigo-500" />
                  </div>
                  <p className="text-xs font-semibold text-slate-700 mb-1">
                    <span className="text-indigo-500 mr-1">{card.num}.</span>
                    {card.title}
                  </p>
                  <p className="text-[10px] text-slate-400">{card.desc}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* History */}
        {history.length > 0 && (
          <div>
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold text-slate-700">
                生成历史 ({history.length})
              </h2>
              <Button
                variant="ghost"
                size="sm"
                className="text-xs text-slate-400 hover:text-red-500"
                onClick={clearHistory}
              >
                清空历史
              </Button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {history.map((item) => (
                <div
                  key={item.id}
                  className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-sm hover:shadow-md transition-shadow"
                >
                  <video
                    src={item.videoUrl}
                    className="w-full aspect-video object-cover"
                    muted
                    loop
                    onMouseEnter={(e) => (e.target as HTMLVideoElement).play()}
                    onMouseLeave={(e) => {
                      const v = e.target as HTMLVideoElement;
                      v.pause();
                      v.currentTime = 0;
                    }}
                  />
                  <div className="p-3 flex items-center justify-between">
                    <div className="flex items-center gap-1.5 text-xs text-slate-400">
                      <Clock className="w-3 h-3" />
                      {new Date(item.createdAt).toLocaleString("zh-CN", {
                        month: "short",
                        day: "numeric",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </div>
                    <a
                      href={item.videoUrl}
                      download
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      <Button variant="ghost" size="sm" className="h-7 px-2">
                        <Download className="w-3 h-3" />
                      </Button>
                    </a>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
