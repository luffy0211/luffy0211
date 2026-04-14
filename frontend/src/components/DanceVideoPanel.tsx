"use client";

import { useEffect, useRef, useCallback, useState } from "react";
import { useDanceStore } from "@/lib/dance-store";
import { useAppStore } from "@/lib/store";
import {
  generateDanceVideo,
  getDanceTaskStatus,
  getDanceTemplates,
  getDanceMusic,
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
} from "lucide-react";

export function DanceVideoPanel() {
  const {
    templates,
    setTemplates,
    selectedTemplateId,
    setSelectedTemplateId,
    musicList,
    setMusicList,
    selectedMusicId,
    setSelectedMusicId,
    inputImageUrl,
    setInputImageUrl,
    duration,
    setDuration,
    aspectRatio,
    setAspectRatio,
    quality,
    setQuality,
    currentTaskId,
    setCurrentTaskId,
    taskStatus,
    setTaskStatus,
    isGenerating,
    setIsGenerating,
    history,
    addHistory,
    clearHistory,
    resetTask,
  } = useDanceStore();

  const batchResult = useAppStore((s) => s.batchResult);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const templateInputRef = useRef<HTMLInputElement>(null);
  const musicInputRef = useRef<HTMLInputElement>(null);
  const [uploadingImage, setUploadingImage] = useState(false);

  // Load templates & music on mount
  useEffect(() => {
    getDanceTemplates()
      .then(setTemplates)
      .catch(() => {});
    getDanceMusic()
      .then(setMusicList)
      .catch(() => {});
  }, [setTemplates, setMusicList]);

  // Polling
  const startPolling = useCallback(
    (taskId: string) => {
      if (pollRef.current) clearInterval(pollRef.current);
      pollRef.current = setInterval(async () => {
        try {
          const status = await getDanceTaskStatus(taskId);
          setTaskStatus(status);
          if (status.status === "completed" || status.status === "failed") {
            if (pollRef.current) clearInterval(pollRef.current);
            pollRef.current = null;
            setIsGenerating(false);

            if (status.status === "completed" && status.video_url) {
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
    if (!selectedTemplateId) return;

    setIsGenerating(true);
    setTaskStatus(null);
    try {
      const result = await generateDanceVideo({
        image_url: inputImageUrl.startsWith("http")
          ? inputImageUrl
          : `${window.location.origin}${inputImageUrl}`,
        dance_template_id: selectedTemplateId,
        music_id: selectedMusicId || undefined,
        duration,
        aspect_ratio: aspectRatio,
        quality,
      });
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
      setIsGenerating(false);
      setTaskStatus({
        task_id: "",
        status: "failed",
        progress: 0,
        video_url: null,
        error: e.message || "提交失败",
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

  // Try-on results to pick from
  const tryonImages: string[] = [];
  if (batchResult?.mainImages) tryonImages.push(...batchResult.mainImages);

  const canGenerate = inputImageUrl && selectedTemplateId && !isGenerating;

  return (
    <div className="flex h-full">
      {/* Left sidebar - settings */}
      <aside className="w-72 border-r border-slate-200 bg-white p-4 overflow-y-auto space-y-5 flex-shrink-0">
        {/* Input image */}
        <section>
          <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">
            换装图片
          </h3>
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

          {/* Quick pick from try-on results */}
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
        </section>

        {/* Dance templates */}
        <section>
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
              舞蹈模板
            </h3>
            <button
              onClick={() => templateInputRef.current?.click()}
              className="text-xs text-indigo-500 hover:text-indigo-700 flex items-center gap-0.5"
            >
              <Plus className="w-3 h-3" /> 上传
            </button>
            <input
              ref={templateInputRef}
              type="file"
              accept="video/mp4"
              className="hidden"
              onChange={handleTemplateUpload}
            />
          </div>
          {templates.length === 0 ? (
            <p className="text-xs text-slate-400 text-center py-4">
              暂无模板，请上传 MP4 舞蹈视频
            </p>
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
        </section>

        {/* Music */}
        <section>
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
              配乐（可选）
            </h3>
            <button
              onClick={() => musicInputRef.current?.click()}
              className="text-xs text-indigo-500 hover:text-indigo-700 flex items-center gap-0.5"
            >
              <Plus className="w-3 h-3" /> 上传
            </button>
            <input
              ref={musicInputRef}
              type="file"
              accept=".mp3,.wav"
              className="hidden"
              onChange={handleMusicUpload}
            />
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
        </section>

        {/* Parameters */}
        <section>
          <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">
            生成参数
          </h3>
          <div className="space-y-3">
            {/* Duration */}
            <div>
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
            <div>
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
          </div>
        </section>

        {/* Generate button */}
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

        {/* Cost estimate */}
        <p className="text-[10px] text-slate-400 text-center">
          预估费用: ${(duration * (quality === "high" ? 0.1 : 0.081)).toFixed(2)}
        </p>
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

        {/* Empty state */}
        {!taskStatus && history.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full text-center">
            <Video className="w-16 h-16 text-slate-300 mb-4" />
            <h3 className="text-lg font-medium text-slate-500 mb-1">
              跳舞视频生成
            </h3>
            <p className="text-sm text-slate-400 max-w-sm">
              上传换装图片，选择舞蹈模板和配乐，AI 将生成穿着你的服装跳舞的视频
            </p>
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
