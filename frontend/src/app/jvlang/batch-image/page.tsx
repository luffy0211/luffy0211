"use client";

import { useState } from "react";
import {
  Camera,
  CheckCircle,
  ChevronDown,
  ChevronRight,
  Sparkles,
  Trash2,
  XCircle,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Checkbox } from "@/components/ui/checkbox";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { TaskStatusBadge } from "@/components/tasks/task-status-badge";
import { ErrorState } from "@/components/jvlang/state-views";
import {
  useBatchImageTasks,
  useCancelBatchImage,
  useCreateBatchImage,
  useDeleteBatchImage,
} from "@/hooks/use-batch-image-tasks";
import { formatDateTime } from "@/lib/format";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";
import type {
  BatchImageJob,
  BatchImageTask,
  CreateBatchImageBody,
} from "@/lib/types";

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

export default function BatchImagePage() {
  const [clothingFolder, setClothingFolder] = useState("");
  const [modelPath, setModelPath] = useState("");
  const [refFolder, setRefFolder] = useState("");
  const [prompt, setPrompt] = useState(DEFAULT_PROMPT);
  const [perItem, setPerItem] = useState("1");
  const [concurrency, setConcurrency] = useState("5");
  const [allRefs, setAllRefs] = useState(false);

  const create = useCreateBatchImage();
  const { data, isLoading, isError, error } = useBatchImageTasks({ page_size: 50 });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!clothingFolder.trim()) return toast.error("请填写衣服图片文件夹路径");
    if (!modelPath.trim()) return toast.error("请填写模特图路径");
    try {
      await create.mutateAsync({
        clothing_folder: clothingFolder.trim(),
        model_path: modelPath.trim(),
        ref_folder: refFolder.trim() || undefined,
        prompt: prompt.trim() || DEFAULT_PROMPT,
        all_refs: allRefs,
        per_item: allRefs ? 1 : Number(perItem),
        concurrency: Number(concurrency),
        retries: 2,
        timeout: 180,
      });
      toast.success("批量生图任务已创建");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "创建失败");
    }
  }

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Camera className="h-4 w-4 text-brand-500" /> 批量 AI 模特生图
          </CardTitle>
          <p className="text-xs text-slate-400 mt-0.5">
            三图模式：衣服 (IMAGE 1) + 模特 (IMAGE 2) + 场景参考 (IMAGE 3)。需 Agent 在线。
          </p>
        </CardHeader>
        <CardContent>
          <form onSubmit={submit} className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <Label>
                衣服图片文件夹 <span className="text-danger">*</span>
              </Label>
              <Input
                className="mt-1.5 font-mono text-xs"
                value={clothingFolder}
                onChange={(e) => setClothingFolder(e.target.value)}
                placeholder="C:\Users\...\clothes"
              />
            </div>
            <div>
              <Label>
                模特图路径 <span className="text-danger">*</span>
              </Label>
              <Input
                className="mt-1.5 font-mono text-xs"
                value={modelPath}
                onChange={(e) => setModelPath(e.target.value)}
                placeholder="C:\Users\...\model.png"
              />
            </div>
            <div>
              <Label>参考场景图文件夹</Label>
              <Input
                className="mt-1.5 font-mono text-xs"
                value={refFolder}
                onChange={(e) => setRefFolder(e.target.value)}
                placeholder="C:\Users\...\scenes"
              />
            </div>
            <div>
              <Label>并发数</Label>
              <Input
                type="number"
                min={1}
                max={20}
                className="mt-1.5"
                value={concurrency}
                onChange={(e) => setConcurrency(e.target.value)}
              />
            </div>
            <div className="md:col-span-2 flex items-center gap-6">
              <label className="flex items-center gap-2 text-sm">
                <Checkbox checked={allRefs} onCheckedChange={(c) => setAllRefs(!!c)} />
                每件衣服 × 全部参考图
              </label>
              {!allRefs && (
                <div className="flex items-center gap-2 text-xs text-slate-500">
                  每件生成
                  <Input
                    className="w-16 h-7 text-center"
                    value={perItem}
                    onChange={(e) =>
                      setPerItem(e.target.value.replace(/\D/g, "") || "1")
                    }
                  />
                  张
                </div>
              )}
            </div>
            <div className="md:col-span-2">
              <Label>生图 Prompt（英文）</Label>
              <Textarea
                className="mt-1.5 font-mono text-xs min-h-[100px]"
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
              />
            </div>
            <div className="md:col-span-2">
              <Button type="submit" size="sm" disabled={create.isPending}>
                <Sparkles className="h-3.5 w-3.5" />
                {create.isPending ? "创建中…" : "开始批量生图"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm">任务列表</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-10" />
                <TableHead className="w-16">ID</TableHead>
                <TableHead>进度</TableHead>
                <TableHead className="w-24">状态</TableHead>
                <TableHead className="w-44">创建时间</TableHead>
                <TableHead className="w-32">操作</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isLoading ? (
                <TableRow>
                  <TableCell colSpan={6}>
                    <Skeleton className="h-9" />
                  </TableCell>
                </TableRow>
              ) : isError ? (
                <TableRow>
                  <TableCell colSpan={6}>
                    <ErrorState title="批量生图任务加载失败" error={error} className="min-h-20" />
                  </TableCell>
                </TableRow>
              ) : (
                (data?.items ?? []).map((t) => <BatchImageRow key={t.id} task={t} />)
              )}
              {!isLoading && !isError && (data?.items.length ?? 0) === 0 && (
                <TableRow>
                  <TableCell
                    colSpan={6}
                    className="h-20 text-center text-xs text-muted-foreground"
                  >
                    还没有批量生图任务，填写上方表单开始
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}

function BatchImageRow({ task }: { task: BatchImageTask }) {
  const [expanded, setExpanded] = useState(false);
  const cancel = useCancelBatchImage();
  const del = useDeleteBatchImage();
  const canCancel = ["pending", "running"].includes(task.status);

  let jobs: BatchImageJob[] = [];
  let result: { total?: number; success?: number; failed?: number } = {};
  let config: Partial<CreateBatchImageBody> = {};
  try {
    const r = JSON.parse(task.result_json || "{}");
    if (Array.isArray(r.jobs)) jobs = r.jobs;
    result = r;
  } catch {}
  try {
    config = JSON.parse(task.config_json || "{}");
  } catch {}

  return (
    <>
      <TableRow>
        <TableCell>
          <button
            onClick={() => setExpanded((p) => !p)}
            className="text-slate-400 hover:text-slate-700"
          >
            {expanded ? (
              <ChevronDown className="h-4 w-4" />
            ) : (
              <ChevronRight className="h-4 w-4" />
            )}
          </button>
        </TableCell>
        <TableCell className="font-mono text-xs text-slate-500">#{task.id}</TableCell>
        <TableCell>
          <div className="flex items-center gap-2">
            <Progress value={task.progress_pct} className="w-32" />
            <span className="text-xs text-slate-500 tabular-nums">
              {Math.round(task.progress_pct)}%
            </span>
          </div>
        </TableCell>
        <TableCell>
          <TaskStatusBadge status={task.status} />
        </TableCell>
        <TableCell className="text-xs text-slate-500">
          {formatDateTime(task.created_at)}
        </TableCell>
        <TableCell>
          <div className="flex items-center gap-1">
            {canCancel && (
              <Button
                size="sm"
                variant="outline"
                onClick={() => cancel.mutate(task.id)}
              >
                取消
              </Button>
            )}
            {!canCancel && (
              <Button
                size="sm"
                variant="ghost"
                onClick={() => del.mutate(task.id)}
                className="text-danger hover:text-danger hover:bg-danger-bg"
              >
                <Trash2 className="h-3 w-3" />
              </Button>
            )}
          </div>
        </TableCell>
      </TableRow>
      {expanded && (
        <TableRow className="bg-secondary/30 hover:bg-secondary/30">
          <TableCell colSpan={6} className="py-3">
            <div className="space-y-3">
              {(task.status === "done" || task.status === "completed") && (
                <div className="flex items-center gap-4 text-xs">
                  <span className="text-slate-500">
                    总计 <span className="font-semibold text-slate-700">{result.total ?? 0}</span>
                  </span>
                  <span className="flex items-center gap-1 text-success">
                    <CheckCircle className="h-3 w-3" />
                    <span className="font-semibold">{result.success ?? 0} 成功</span>
                  </span>
                  <span className="flex items-center gap-1 text-danger">
                    <XCircle className="h-3 w-3" />
                    <span className="font-semibold">{result.failed ?? 0} 失败</span>
                  </span>
                </div>
              )}

              {task.error_msg && (
                <div className="rounded-md bg-danger-bg border border-red-200 px-3 py-2 text-xs text-danger">
                  {task.error_msg}
                </div>
              )}

              <div className="text-[11px] text-slate-400 space-y-0.5">
                {config.clothing_folder && (
                  <div>
                    衣服：<span className="font-mono">{config.clothing_folder}</span>
                  </div>
                )}
                {config.model_path && (
                  <div>
                    模特：<span className="font-mono">{config.model_path}</span>
                  </div>
                )}
                {config.ref_folder && (
                  <div>
                    场景：<span className="font-mono">{config.ref_folder}</span>
                  </div>
                )}
              </div>

              {jobs.length > 0 && (
                <ul className="grid grid-cols-3 sm:grid-cols-4 md:grid-cols-6 gap-2 max-h-72 overflow-auto">
                  {jobs.map((j, i) => (
                    <li
                      key={`${j.cloth}-${i}`}
                      className={cn(
                        "rounded-md border text-center p-2 text-xs",
                        j.ok
                          ? "border-green-200 bg-success-bg"
                          : "border-red-200 bg-danger-bg",
                      )}
                    >
                      <div className="text-base mb-0.5">{j.ok ? "✅" : "❌"}</div>
                      <div className="font-medium text-slate-700 truncate" title={j.name}>
                        {j.name}
                      </div>
                      <div
                        className="text-[10px] text-slate-500 truncate mt-0.5"
                        title={j.output_path || j.error}
                      >
                        {j.ok
                          ? j.output_path?.split(/[\\/]/).pop() || "—"
                          : j.error || "失败"}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </TableCell>
        </TableRow>
      )}
    </>
  );
}
