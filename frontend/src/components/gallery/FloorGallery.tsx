"use client";

import { useState, useEffect } from "react";
import type { Task, Floor, DynamicReview, SuggestionItem } from "@/types";
import * as api from "@/lib/api";
import { RefreshCw, Edit3, Download, Loader2, Image as ImageIcon, Inbox, X, Star, Check, FileImage, FileJson, GripVertical } from "lucide-react";
import {
  DndContext,
  closestCenter,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  rectSortingStrategy,
  useSortable,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { toast } from "sonner";

interface Props {
  task: Task;
  onRefresh: () => Promise<void>;
}

const STEPS = [
  { id: "input", label: "输入信息" },
  { id: "plan", label: "定制方案" },
  { id: "confirm", label: "确认方案" },
  { id: "generate", label: "生成图片" },
  { id: "download", label: "打包下载" },
];

function isDeliverableVariant(v: Floor["variants"][number]) {
  return Boolean(v.image_url) && !v.quality?.preview && !v.quality?.fatal;
}

function visibleVariants(floor: Floor) {
  return floor.variants.filter(isDeliverableVariant);
}

function currentVisibleVariant(floor: Floor) {
  const visible = visibleVariants(floor);
  return visible.find((v) => v.is_current) || visible[visible.length - 1] || null;
}

function finalFailedVariant(floor: Floor) {
  return floor.variants.find((v) => !v.image_url && v.quality?.fatal);
}

function stageVariant(floor: Floor) {
  return floor.variants.find((v) => !v.image_url && v.quality?.stage && !v.quality?.fatal) ?? null;
}

function isFloorGenerating(floor: Floor, taskStatus?: string) {
  return taskStatus === "generating" && visibleVariants(floor).length === 0 && !finalFailedVariant(floor);
}

function doneFloorCount(floors: Floor[]) {
  return floors.filter((f) => visibleVariants(f).length > 0 || Boolean(finalFailedVariant(f))).length;
}

function activeStep(task: Task): number {
  if (task.status === "collecting") return task.product_info ? 1 : 0;
  if (task.status === "planning") return 1;
  if (task.status === "confirmed") return 2;
  if (task.status === "generating") return 3;
  if (task.status === "done") return 4;
  return 0;
}

export function FloorGallery({ task, onRefresh }: Props) {
  const [localFloors, setLocalFloors] = useState<Floor[]>(task.floors || []);
  const [showSteps, setShowSteps] = useState(true);
  const [showLong, setShowLong] = useState(false);
  const apiBase = "";
  const step = activeStep(task);
  const isHero = task.type === "hero";

  useEffect(() => {
    setLocalFloors(task.floors || []);
  }, [task.floors]);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );

  async function handleDragEnd(e: DragEndEvent) {
    const { active, over } = e;
    if (!over || active.id === over.id) return;
    const oldIdx = localFloors.findIndex((f) => f.id === active.id);
    const newIdx = localFloors.findIndex((f) => f.id === over.id);
    if (oldIdx < 0 || newIdx < 0) return;
    const next = arrayMove(localFloors, oldIdx, newIdx);
    setLocalFloors(next);
    try {
      await api.reorderFloors(task.id, next.map((f) => f.id));
      await onRefresh();
    } catch (err: any) {
      toast.error("排序失败: " + (err instanceof api.ApiError ? err.friendly : err.message));
      setLocalFloors(task.floors || []);
    }
  }

  const floors = localFloors;
  const hasImages = floors.some((f) => visibleVariants(f).length > 0);

  return (
    <div className="h-full flex flex-col">
      {/* 顶部步骤条 */}
      {showSteps && (
        <div className="px-5 py-3 border-b border-[rgba(199,210,254,0.5)] bg-white/70 flex items-center gap-3">
          <div className="text-xs font-semibold text-neutral-500 flex-shrink-0">操作引导:</div>
          <div className="flex-1 flex items-center gap-1 text-xs">
            {STEPS.map((s, i) => (
              <div key={s.id} className="flex items-center gap-1">
                <div
                  className={`w-5 h-5 rounded-full flex items-center justify-center text-[10px] font-bold ${
                    i < step ? "bg-[#10b981] text-white" :
                    i === step ? "bg-gradient-to-br from-[#4158d0] to-[#c850c0] text-white" :
                    "bg-neutral-200 text-neutral-400"
                  }`}
                >
                  {i < step ? <Check className="w-3 h-3" /> : i + 1}
                </div>
                <span className={i <= step ? "text-neutral-700 font-medium" : "text-neutral-400"}>{s.label}</span>
                {i < STEPS.length - 1 && (
                  <div className={`w-6 h-0.5 mx-1 ${i < step ? "bg-[#10b981]" : "bg-neutral-200"}`} />
                )}
              </div>
            ))}
          </div>
          <button onClick={() => setShowSteps(false)} className="text-neutral-400 hover:text-neutral-600">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* 任务元信息 */}
      <div className="px-5 py-2 border-b border-[rgba(199,210,254,0.3)] flex items-center gap-3 bg-white/40 text-xs">
        <div className="text-neutral-500">{isHero ? "主图任务ID:" : "详情任务ID:"}</div>
        <div className="font-mono text-neutral-700">{task.id}</div>
        <div className="flex-1" />
        <button className="flex items-center gap-1 text-neutral-400 hover:text-[#fabe51]">
          <Star className="w-3.5 h-3.5" />未收藏
        </button>
        <div className="px-2 h-5 rounded-full bg-neutral-100 text-neutral-500 flex items-center">
          {task.status === "done" ? "已完成" : task.status === "generating" ? "生成中" : "未提交"}
        </div>
      </div>

      {/* 画廊主体 */}
      <div className="flex-1 overflow-y-auto p-5">
        {floors.length === 0 ? (
          <EmptyGallery status={task.status} />
        ) : (
          <>
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <div className="text-sm font-semibold">{isHero ? `主图画廊 · 共 ${floors.length} 张` : `楼层画廊 · 共 ${floors.length} 层`}</div>
                {task.status === "generating" && (
                  <GeneratingBadge floors={floors} />
                )}
                {task.status === "done" && (
                  <span className="dd-badge success">✓ 生成完成</span>
                )}
              </div>
              <div className="flex items-center gap-2">
                {hasImages && (
                  <button
                    onClick={() => setShowLong(true)}
                    className="h-8 px-3 rounded-lg text-xs font-semibold bg-white border border-[#c7d2fe] text-[#4158d0] hover:bg-[#eef0ff] flex items-center gap-1"
                  >
                    <FileImage className="w-3.5 h-3.5" />
                    长图预览
                  </button>
                )}
                <a
                  href={api.apiUrl(`/api/tasks/${task.id}/export`)}
                  download={`task_${task.id}_export.json`}
                  className="h-8 px-3 rounded-lg text-xs font-semibold bg-white border border-[#c7d2fe] text-[#4158d0] hover:bg-[#eef0ff] flex items-center gap-1"
                  title="导出任务完整数据(含 QC 细节、prompt、消息),方便调试和复现"
                >
                  <FileJson className="w-3.5 h-3.5" />
                  导出 JSON
                </a>
                <a
                  href={api.apiUrl(`/api/tasks/${task.id}/download`)}
                  download
                  className="dd-btn-primary h-8 px-4 rounded-lg text-xs font-semibold text-white flex items-center gap-1"
                >
                  <Download className="w-3.5 h-3.5" />
                  打包下载
                </a>
              </div>
            </div>

            {/* 生成中进度条 */}
            {task.status === "generating" && (
              <GeneratingProgress floors={floors} taskStatus={task.status} />
            )}

            <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={handleDragEnd}>
              <SortableContext items={floors.map((f) => f.id)} strategy={rectSortingStrategy}>
                <div className="grid grid-cols-2 gap-4">
                  {floors.map((f) => (
                    <SortableFloorCard key={f.id} floor={f} taskId={task.id} apiBase={apiBase} onRefresh={onRefresh} taskStatus={task.status} taskType={task.type} />
                  ))}
                </div>
              </SortableContext>
            </DndContext>
          </>
        )}
      </div>

      {showLong && (
        <LongImageModal taskId={task.id} onClose={() => setShowLong(false)} />
      )}
    </div>
  );
}

function LongImageModal({ taskId, onClose }: { taskId: number; onClose: () => void }) {
  const src = api.apiUrl(`/api/tasks/${taskId}/longimage`) + `?t=${Date.now()}`;
  return (
    <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-6" onClick={onClose}>
      <div className="bg-white rounded-xl shadow-2xl flex flex-col max-h-[92vh] w-[min(720px,92vw)]" onClick={(e) => e.stopPropagation()}>
        <div className="px-5 py-3 border-b flex items-center justify-between">
          <div className="font-semibold text-sm">详情页长图预览</div>
          <div className="flex items-center gap-2">
            <a href={src} download={`task_${taskId}_long.jpg`} className="dd-btn-primary h-7 px-3 rounded text-xs font-semibold text-white flex items-center gap-1">
              <Download className="w-3.5 h-3.5" /> 下载长图
            </a>
            <button onClick={onClose} className="w-7 h-7 rounded-full hover:bg-neutral-100 flex items-center justify-center">
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
        <div className="flex-1 overflow-auto p-4 bg-neutral-50">
          <img src={src} alt="长图预览" className="w-full block rounded shadow" />
        </div>
      </div>
    </div>
  );
}

function GeneratingBadge({ floors }: { floors: Floor[] }) {
  const done = doneFloorCount(floors);
  const total = floors.length;
  return (
    <span className="dd-badge warning flex items-center gap-1">
      <Loader2 className="w-3 h-3 animate-spin" />
      生成中 {done}/{total}
    </span>
  );
}

function GeneratingProgress({ floors, taskStatus }: { floors: Floor[]; taskStatus?: string }) {
  const done = doneFloorCount(floors);
  const total = floors.length;
  const pct = total > 0 ? Math.round((done / total) * 100) : 0;
  const failed = floors.filter((f) => Boolean(finalFailedVariant(f))).length;
  const inProgress = floors.filter((f) => isFloorGenerating(f, taskStatus ?? "generating")).length;

  return (
    <div className="mb-4 p-3 dd-card space-y-2.5">
      {/* 顶部：标题 + 计数 */}
      <div className="flex items-center justify-between text-xs">
        <div className="flex items-center gap-2">
          <Loader2 className="w-3.5 h-3.5 animate-spin text-[#756aff]" />
          <span className="font-semibold text-[#4158d0]">AI 生成中</span>
        </div>
        <span className="text-neutral-500 tabular-nums">
          {done} 完成 · {inProgress} 进行中 · {failed > 0 ? `${failed} 失败 · ` : ""}{total} 总计
        </span>
      </div>

      {/* 进度条 */}
      <div className="h-1.5 rounded-full bg-[#eef0ff] overflow-hidden">
        <div
          className="h-full bg-gradient-to-r from-[#4158d0] to-[#c850c0] transition-all duration-500"
          style={{ width: `${pct}%` }}
        />
      </div>

      {/* 逐楼层状态列表 */}
      <div className="grid grid-cols-1 gap-1">
        {floors.map((floor) => {
          const sv = stageVariant(floor);
          const isGen = isFloorGenerating(floor, taskStatus ?? "generating");
          const isFailed = Boolean(finalFailedVariant(floor));
          const isDone = visibleVariants(floor).length > 0;
          const stageLabel: string = sv?.quality?.stage_label ?? (isGen ? "生成中…" : "等待中");
          const stage: string = sv?.quality?.stage ?? "";
          return (
            <div key={floor.id} className="flex items-center gap-2 text-[11px]">
              {isDone ? (
                <span className="w-3.5 h-3.5 flex-shrink-0 rounded-full bg-green-500 flex items-center justify-center">
                  <Check className="w-2 h-2 text-white" />
                </span>
              ) : isFailed ? (
                <span className="w-3.5 h-3.5 flex-shrink-0 rounded-full bg-red-400 flex items-center justify-center text-white font-bold leading-none" style={{ fontSize: 9 }}>✕</span>
              ) : (sv || isGen) ? (
                <Loader2 className="w-3.5 h-3.5 flex-shrink-0 animate-spin text-[#756aff]" />
              ) : (
                <span className="w-3.5 h-3.5 flex-shrink-0 rounded-full border border-neutral-300" />
              )}
              <span className={isDone ? "text-neutral-600" : isFailed ? "text-red-500" : (sv || isGen) ? "text-[#4158d0] font-medium" : "text-neutral-400"}>
                {floor.name}
              </span>
              <span className="ml-auto text-neutral-400 tabular-nums">
                {isDone
                  ? `✓ ${visibleVariants(floor).length} 张`
                  : isFailed
                  ? "失败"
                  : stage === "building_prompt"
                  ? "⚙ 制作提示词"
                  : stage === "calling"
                  ? "⚡ 调用模型中"
                  : isGen
                  ? "🔄 生成中…"
                  : "⏳ 等待中"}
              </span>
            </div>
          );
        })}
      </div>

      <div className="text-[10px] text-neutral-400 pt-0.5 border-t border-[rgba(65,88,208,0.08)]">
        并发生成 · 单张约 1-3 分钟 · 完成后自动刷新
      </div>
    </div>
  );
}

function EmptyGallery({ status }: { status: string }) {
  return (
    <div className="h-full flex items-center justify-center">
      <div className="text-center text-neutral-400">
        <div className="w-28 h-28 mx-auto mb-3 rounded-full bg-gradient-to-br from-[#edeefe] to-[#f6f4ff] flex items-center justify-center">
          <Inbox className="w-12 h-12 text-[#756aff]" />
        </div>
        <div className="text-sm font-semibold dd-gradient-text">智能详情生成</div>
        <div className="text-xs mt-1.5">
          {status === "generating" ? "AI 正在生成中,请稍候…" : "确认方案后即可在此查看生成结果"}
        </div>
      </div>
    </div>
  );
}

function SortableFloorCard(props: {
  floor: Floor;
  taskId: number;
  apiBase: string;
  onRefresh: () => Promise<void>;
  taskStatus?: string;
  taskType?: string;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: props.floor.id });
  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.5 : 1,
    zIndex: isDragging ? 10 : "auto",
  } as React.CSSProperties;
  return (
    <div ref={setNodeRef} style={style} className="relative">
      <button
        {...attributes}
        {...listeners}
        className="absolute top-1.5 right-1.5 z-10 w-6 h-6 rounded bg-white/80 hover:bg-white shadow border flex items-center justify-center cursor-grab active:cursor-grabbing"
        title="拖拽排序"
        onClick={(e) => e.preventDefault()}
      >
        <GripVertical className="w-3.5 h-3.5 text-neutral-500" />
      </button>
      <FloorCard {...props} />
    </div>
  );
}

function FloorCard({
  floor,
  taskId,
  apiBase,
  onRefresh,
  taskStatus,
  taskType,
}: {
  floor: Floor;
  taskId: number;
  apiBase: string;
  onRefresh: () => Promise<void>;
  taskStatus?: string;
  taskType?: string;
}) {
  const [busy, setBusy] = useState(false);
  const [showEdit, setShowEdit] = useState(false);
  const [editText, setEditText] = useState("");
  const [hover, setHover] = useState(false);

  const variants = visibleVariants(floor);
  const current = currentVisibleVariant(floor);
  const isHero = taskType === "hero";
  const failedVariant = finalFailedVariant(floor);
  const imgUrl = current && current.image_url ? api.apiUrl(current.image_url) : null;
  const isGenerating = isFloorGenerating(floor, taskStatus);

  async function handleSwitchByOffset(delta: number) {
    if (variants.length < 2 || !current) return;
    const idx = variants.findIndex((v) => v.id === current.id);
    const nextIdx = (idx + delta + variants.length) % variants.length;
    const nv = variants[nextIdx];
    if (nv && nv.id !== current.id) {
      await api.setCurrentVariant(taskId, nv.id);
      await onRefresh();
    }
  }

  useEffect(() => {
    if (!hover || variants.length < 2) return;
    const onKey = (e: KeyboardEvent) => {
      const ae = document.activeElement as HTMLElement | null;
      if (ae && (ae.tagName === "INPUT" || ae.tagName === "TEXTAREA" || ae.isContentEditable)) return;
      if (e.key === "ArrowLeft") { e.preventDefault(); handleSwitchByOffset(-1); }
      else if (e.key === "ArrowRight") { e.preventDefault(); handleSwitchByOffset(1); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [hover, variants, current?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  async function handleRegen(extraPrompt?: string) {
    setBusy(true);
    try { await api.regenerateFloor(floor.id, extraPrompt); await onRefresh(); }
    catch (e: any) { toast.error("重新生成失败: " + (e instanceof api.ApiError ? e.friendly : e.message)); }
    finally { setBusy(false); }
  }

  async function handleEdit(instruction?: string) {
    const text = instruction || editText.trim();
    if (!text || !current) return;
    setBusy(true);
    try {
      await api.editVariant(current.id, text);
      setEditText(""); setShowEdit(false);
      await onRefresh();
    } catch (e: any) { toast.error("修改失败: " + (e instanceof api.ApiError ? e.friendly : e.message)); }
    finally { setBusy(false); }
  }

  async function handleSwitch(vid: number) {
    await api.setCurrentVariant(taskId, vid);
    await onRefresh();
  }

  return (
    <div className="dd-floor-card" onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}>
      <div className="px-3 py-2 border-b border-[rgba(199,210,254,0.4)] bg-white/60 flex items-center justify-between text-xs">
        <div className="font-semibold">{isHero ? "主图" : "楼层"} {floor.order + 1}:{floor.name}</div>
        <div className="text-neutral-400">{floor.aspect_ratio} · {variants.length} 版</div>
      </div>

      <div className="relative bg-neutral-50">
        {imgUrl ? (
          <img src={imgUrl} alt={floor.name} className="w-full block" />
        ) : failedVariant && !isGenerating ? (
          <div className="aspect-[3/4] flex items-center justify-center bg-gradient-to-br from-[#ffecec] to-[#fff5f5] relative">
            <div className="relative text-center px-4">
              <div className="text-2xl mb-2">⚠️</div>
              <div className="text-xs text-[#c53030] font-semibold mb-1">本层生成失败</div>
              <div className="text-[10px] text-neutral-500 mb-3 break-words">
                可能是 AI 超时或文字排版难度过高,点下方重新生成
              </div>
              <button
                onClick={() => handleRegen()}
                disabled={busy}
                className="dd-btn-primary h-7 px-3 rounded text-[11px] font-semibold text-white inline-flex items-center gap-1 disabled:opacity-50"
              >
                {busy ? <Loader2 className="w-3 h-3 animate-spin" /> : <RefreshCw className="w-3 h-3" />}
                重新生成
              </button>
            </div>
          </div>
        ) : isGenerating ? (
          <div className="aspect-[3/4] flex items-center justify-center bg-gradient-to-br from-[#eef0ff] to-[#f6f4ff] relative overflow-hidden">
            <div className="absolute inset-0 animate-pulse-slow bg-[linear-gradient(110deg,transparent_30%,rgba(117,106,255,0.1)_50%,transparent_70%)] bg-[length:200%_100%]" />
            <div className="relative text-center">
              <Loader2 className="w-8 h-8 animate-spin text-[#756aff] mx-auto mb-2" />
              <div className="text-xs text-[#4158d0] font-semibold">生成中…</div>
              <div className="text-[10px] text-neutral-400 mt-0.5">保留原 SKU 样式</div>
            </div>
          </div>
        ) : (
          <div className="aspect-[3/4] flex items-center justify-center text-neutral-300">
            {busy ? <Loader2 className="w-6 h-6 animate-spin" /> : <ImageIcon className="w-10 h-10" />}
          </div>
        )}

        {/* Hover 操作条 */}
        {imgUrl && hover && (
          <div className="absolute bottom-0 left-0 right-0 p-2 bg-gradient-to-t from-black/70 to-transparent flex gap-1 justify-center">
            <ActionBtn onClick={() => handleRegen()} disabled={busy} icon={<RefreshCw className="w-3.5 h-3.5" />}>重生</ActionBtn>
            <ActionBtn onClick={() => setShowEdit((s) => !s)} disabled={busy} icon={<Edit3 className="w-3.5 h-3.5" />}>修改</ActionBtn>
            <a href={imgUrl} download className="dd-btn-primary h-7 px-2.5 rounded text-[11px] font-semibold text-white flex items-center gap-1">
              <Download className="w-3.5 h-3.5" />
            </a>
          </div>
        )}
      </div>

      {/* 历史缩略 */}
      {variants.length > 1 && (
        <div className="px-2 py-2 flex gap-1 overflow-x-auto bg-white">
          {variants.map((v) => (
            <img
              key={v.id}
              src={api.apiUrl(v.image_url)}
              onClick={() => handleSwitch(v.id)}
              className={`w-10 h-10 object-cover rounded cursor-pointer flex-shrink-0 ${v.is_current ? "ring-2 ring-[#756aff]" : "opacity-60 hover:opacity-100"}`}
            />
          ))}
        </div>
      )}

      {showEdit && (
        <div className="p-2 bg-[#fef3c7] border-t border-yellow-300 space-y-2">
          <textarea
            value={editText}
            onChange={(e) => setEditText(e.target.value)}
            rows={2}
            placeholder="修改意见,如:模特改长发 / 背景改户外 / 去掉文字"
            className="w-full text-xs border border-yellow-400 rounded p-2 bg-white"
          />
          <button
            onClick={() => handleEdit()}
            disabled={busy || !editText.trim()}
            className="dd-btn-primary w-full h-7 rounded text-xs font-semibold text-white flex items-center justify-center gap-1"
          >
            {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            提交修改
          </button>
        </div>
      )}

      {current?.quality_score !== null && current?.quality_score !== undefined && (
        <div className="px-3 py-1 text-[11px] text-neutral-500 border-t bg-white flex items-center justify-between">
          <span>AI 质检</span>
          <span className="font-semibold text-[#756aff]">{current.quality_score}/10</span>
        </div>
      )}

      {current?.quality?.review && (
        <ReviewPanel
          review={current.quality.review}
          busy={busy}
          onApply={(suggestion) => {
            const patch = suggestion.action?.prompt_patch || suggestion.advice;
            if (!patch) return;
            if (suggestion.action?.type === "edit") handleEdit(patch);
            else if (suggestion.action?.type === "regenerate") handleRegen(patch);
          }}
        />
      )}
    </div>
  );
}

function ReviewPanel({ review, busy, onApply }: { review: DynamicReview; busy: boolean; onApply: (suggestion: SuggestionItem) => void }) {
  const actionable = (review.suggestions || []).filter((s) => s.action?.type === "regenerate" || s.action?.type === "edit").slice(0, 2);
  return (
    <div className="px-3 py-2 border-t bg-[#f8f7ff] text-[11px] space-y-2">
      <div className="flex items-start justify-between gap-2">
        <div className="font-semibold text-[#4158d0]">Qwen 点评</div>
        {review.overall?.label && <div className="px-1.5 py-0.5 rounded bg-white text-[#756aff]">{review.overall.label}</div>}
      </div>
      {review.overall?.summary && <div className="text-neutral-600 leading-relaxed">{review.overall.summary}</div>}
      {review.issues?.length > 0 && (
        <ul className="list-disc pl-4 text-neutral-500 space-y-0.5">
          {review.issues.slice(0, 2).map((issue, i) => <li key={i}>{issue}</li>)}
        </ul>
      )}
      {actionable.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {actionable.map((s, i) => (
            <button
              key={s.id || i}
              onClick={() => onApply(s)}
              disabled={busy}
              className="h-6 px-2 rounded bg-white border border-[#c7d2fe] text-[#4158d0] font-semibold hover:bg-[#eef0ff] disabled:opacity-50"
              title={s.action?.prompt_patch || s.advice}
            >
              {s.action?.type === "edit" ? "按建议修改" : "按建议重生"}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function ActionBtn({ children, icon, onClick, disabled }: { children: React.ReactNode; icon: React.ReactNode; onClick: () => void; disabled?: boolean; }) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className="h-7 px-2.5 rounded bg-white/90 text-[11px] font-semibold text-neutral-700 hover:bg-white flex items-center gap-1 disabled:opacity-50"
    >
      {icon}
      {children}
    </button>
  );
}
