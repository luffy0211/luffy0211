"use client";

import { useState } from "react";
import {
  Camera,
  CheckCircle,
  ChevronDown,
  ChevronRight,
  FolderOpen,
  Sparkles,
  Trash2,
  XCircle,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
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

const FIXED_CONCURRENCY = 5;

type BatchImageConfig = Partial<CreateBatchImageBody> & {
  model_path?: string;
  concurrency?: number;
};

type BatchImageResult = {
  total?: number;
  success?: number;
  failed?: number;
  output_dir?: string;
  top_anchor?: string;
  pants_anchor?: string;
  jobs?: BatchImageJob[];
};

function basename(path?: string) {
  return path?.split(/[\\/]/).pop() || "—";
}

export default function BatchImagePage() {
  const [clothingFolder, setClothingFolder] = useState("");
  const [refFolder, setRefFolder] = useState("");

  const create = useCreateBatchImage();
  const { data, isLoading, isError, error } = useBatchImageTasks({ page_size: 50 });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!clothingFolder.trim()) return toast.error("请填写服装锚点文件夹");
    if (!refFolder.trim()) return toast.error("请填写参考图文件夹");
    try {
      await create.mutateAsync({
        clothing_folder: clothingFolder.trim(),
        ref_folder: refFolder.trim(),
        retries: 2,
        timeout: 240,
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
          <p className="mt-0.5 text-xs text-slate-400">
            服装锚点文件夹 + 参考图文件夹，并发固定 5，任务完成后显示输出文件夹。
          </p>
        </CardHeader>
        <CardContent>
          <form onSubmit={submit} className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div>
              <Label>
                服装锚点文件夹 <span className="text-danger">*</span>
              </Label>
              <Input
                className="mt-1.5 font-mono text-xs"
                value={clothingFolder}
                onChange={(e) => setClothingFolder(e.target.value)}
                placeholder="C:\Users\...\test2\cl"
              />
            </div>
            <div>
              <Label>
                参考图文件夹 <span className="text-danger">*</span>
              </Label>
              <Input
                className="mt-1.5 font-mono text-xs"
                value={refFolder}
                onChange={(e) => setRefFolder(e.target.value)}
                placeholder="C:\Users\...\test2"
              />
            </div>
            <div>
              <Label>并发数</Label>
              <Input className="mt-1.5" value={`${FIXED_CONCURRENCY}（固定）`} disabled />
            </div>
            <div>
              <Label>输出文件夹</Label>
              <div className="mt-1.5 flex h-10 items-center gap-2 rounded-md border border-input bg-muted/40 px-3 text-xs text-muted-foreground">
                <FolderOpen className="h-3.5 w-3.5" />
                任务完成后显示实际路径
              </div>
            </div>
            <div className="md:col-span-2">
              <Button type="submit" size="sm" disabled={create.isPending}>
                <Sparkles className="h-3.5 w-3.5" />
                {create.isPending ? "创建中..." : "开始批量生图"}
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
                    还没有批量生图任务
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
  let result: BatchImageResult = {};
  let config: BatchImageConfig = {};
  try {
    const parsed = JSON.parse(task.result_json || "{}") as BatchImageResult;
    if (Array.isArray(parsed.jobs)) jobs = parsed.jobs;
    result = parsed;
  } catch {}
  try {
    config = JSON.parse(task.config_json || "{}") as BatchImageConfig;
  } catch {}

  const outputDir = result.output_dir || config.output_dir || "";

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
            <span className="text-xs tabular-nums text-slate-500">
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
              <Button size="sm" variant="outline" onClick={() => cancel.mutate(task.id)}>
                取消
              </Button>
            )}
            {!canCancel && (
              <Button
                size="sm"
                variant="ghost"
                onClick={() => del.mutate(task.id)}
                className="text-danger hover:bg-danger-bg hover:text-danger"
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
                <div className="flex flex-wrap items-center gap-4 text-xs">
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

              {outputDir && (
                <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
                  输出文件夹：<span className="break-all font-mono text-slate-800">{outputDir}</span>
                </div>
              )}

              {task.error_msg && (
                <div className="rounded-md border border-red-200 bg-danger-bg px-3 py-2 text-xs text-danger">
                  {task.error_msg}
                </div>
              )}

              <div className="space-y-0.5 text-[11px] text-slate-400">
                {config.clothing_folder && (
                  <div>
                    服装锚点：<span className="break-all font-mono">{config.clothing_folder}</span>
                  </div>
                )}
                {config.ref_folder && (
                  <div>
                    参考图：<span className="break-all font-mono">{config.ref_folder}</span>
                  </div>
                )}
                {config.model_path && (
                  <div>
                    旧模特：<span className="break-all font-mono">{config.model_path}</span>
                  </div>
                )}
                <div>并发数：{config.concurrency ?? FIXED_CONCURRENCY}</div>
              </div>

              {jobs.length > 0 && (
                <ul className="grid max-h-72 grid-cols-3 gap-2 overflow-auto sm:grid-cols-4 md:grid-cols-6">
                  {jobs.map((j, i) => (
                    <li
                      key={`${j.top ?? j.cloth ?? "job"}-${j.ref}-${i}`}
                      className={cn(
                        "rounded-md border p-2 text-center text-xs",
                        j.ok
                          ? "border-green-200 bg-success-bg"
                          : "border-red-200 bg-danger-bg",
                      )}
                    >
                      <div className="mb-0.5 text-base">{j.ok ? "✓" : "✕"}</div>
                      <div className="truncate font-medium text-slate-700" title={j.name}>
                        {j.name}
                      </div>
                      <div
                        className="mt-0.5 truncate text-[10px] text-slate-500"
                        title={j.output_path || j.error}
                      >
                        {j.ok ? basename(j.output_path) : j.error || "失败"}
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
