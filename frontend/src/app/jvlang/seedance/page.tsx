"use client";

import { useState } from "react";
import {
  ChevronDown,
  ChevronRight,
  Sparkles,
  Trash2,
  Video,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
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
  useCancelSeedance,
  useCreateSeedance,
  useDeleteSeedance,
  useSeedanceTasks,
} from "@/hooks/use-seedance-tasks";
import { formatDateTime } from "@/lib/format";
import { toast } from "@/lib/toast";
import type { CreateSeedanceBody, SeedanceTask } from "@/lib/types";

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

export default function SeedancePage() {
  const [modelImagePath, setModelImagePath] = useState("");
  const [danceVideoPath, setDanceVideoPath] = useState("");
  const [prompt, setPrompt] = useState(DEFAULT_PROMPT);
  const [ratio, setRatio] = useState("9:16");
  const [duration, setDuration] = useState("5");

  const create = useCreateSeedance();
  const { data, isLoading, isError, error } = useSeedanceTasks({ page_size: 50 });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!modelImagePath.trim()) return toast.error("请填写模特图路径");
    if (!danceVideoPath.trim()) return toast.error("请填写舞蹈视频路径");
    const dur = Math.max(5, Math.min(10, Number(duration) || 5));
    try {
      await create.mutateAsync({
        model_image_path: modelImagePath.trim(),
        dance_video_path: danceVideoPath.trim(),
        prompt: prompt.trim() || DEFAULT_PROMPT,
        ratio,
        duration: dur,
        resolution: "720p",
      });
      toast.success("视频生成任务已创建");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "创建失败");
    }
  }

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Video className="h-4 w-4 text-brand-500" /> AI 商品视频生成
          </CardTitle>
          <p className="text-xs text-slate-400 mt-0.5">
            火山方舟 Seedance 2.0：模特图 + 舞蹈视频 → AI 带货视频。需 Agent 在线，需 opencv-python + ffmpeg。
          </p>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={submit}
            className="grid grid-cols-1 md:grid-cols-2 gap-3"
          >
            <div>
              <Label>
                模特图路径 <span className="text-danger">*</span>
              </Label>
              <Input
                className="mt-1.5 font-mono text-xs"
                value={modelImagePath}
                onChange={(e) => setModelImagePath(e.target.value)}
                placeholder="C:\Users\...\model.png"
              />
            </div>
            <div>
              <Label>
                舞蹈视频路径 <span className="text-danger">*</span>
              </Label>
              <Input
                className="mt-1.5 font-mono text-xs"
                value={danceVideoPath}
                onChange={(e) => setDanceVideoPath(e.target.value)}
                placeholder="C:\Users\...\dance.mp4"
              />
            </div>
            <div>
              <Label>视频比例</Label>
              <Select value={ratio} onValueChange={setRatio}>
                <SelectTrigger className="mt-1.5">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {RATIOS.map((r) => (
                    <SelectItem key={r.value} value={r.value}>
                      {r.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label>视频时长（秒）</Label>
              <Input
                type="number"
                min={5}
                max={10}
                className="mt-1.5"
                value={duration}
                onChange={(e) => setDuration(e.target.value)}
              />
              <p className="text-[10px] text-slate-400 mt-1">5–10 秒</p>
            </div>
            <div className="md:col-span-2">
              <Label>Prompt（英文）</Label>
              <Textarea
                className="mt-1.5 font-mono text-xs min-h-[80px]"
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
              />
            </div>
            <div className="md:col-span-2 flex items-center gap-3">
              <Button type="submit" size="sm" disabled={create.isPending}>
                <Sparkles className="h-3.5 w-3.5" />
                {create.isPending ? "创建中…" : "开始生成视频"}
              </Button>
              <span className="text-[11px] text-slate-400">
                Pro 720p ≈ ¥6/段（资源包可抵扣）
              </span>
            </div>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm">视频任务列表</CardTitle>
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
                    <ErrorState title="视频任务加载失败" error={error} className="min-h-20" />
                  </TableCell>
                </TableRow>
              ) : (
                (data?.items ?? []).map((t) => <SeedanceRow key={t.id} task={t} />)
              )}
              {!isLoading && !isError && (data?.items.length ?? 0) === 0 && (
                <TableRow>
                  <TableCell
                    colSpan={6}
                    className="h-20 text-center text-xs text-muted-foreground"
                  >
                    还没有视频生成任务，填写上方表单开始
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

function SeedanceRow({ task }: { task: SeedanceTask }) {
  const [expanded, setExpanded] = useState(false);
  const cancel = useCancelSeedance();
  const del = useDeleteSeedance();
  const canCancel = ["pending", "running"].includes(task.status);

  let result: { output_path?: string; cost_rmb?: number } = {};
  let config: Partial<CreateSeedanceBody> = {};
  try {
    result = JSON.parse(task.result_json || "{}");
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
            {canCancel ? (
              <Button
                size="sm"
                variant="outline"
                onClick={() => cancel.mutate(task.id)}
              >
                取消
              </Button>
            ) : (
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
            <div className="space-y-2 text-xs">
              {(task.status === "done" || task.status === "completed") && result.output_path && (
                <div className="flex flex-wrap items-center gap-4">
                  <span className="text-slate-500">
                    输出：
                    <span className="font-mono text-slate-700">{result.output_path}</span>
                  </span>
                  {result.cost_rmb !== undefined && (
                    <span className="text-slate-500">
                      成本：
                      <span className="font-semibold text-brand-700">
                        ~¥{result.cost_rmb}
                      </span>
                    </span>
                  )}
                </div>
              )}

              {task.error_msg && (
                <div className="rounded-md bg-danger-bg border border-red-200 px-3 py-2 text-danger">
                  {task.error_msg}
                </div>
              )}

              <div className="text-[11px] text-slate-400 space-y-0.5">
                {config.model_image_path && (
                  <div>
                    模特：<span className="font-mono">{config.model_image_path}</span>
                  </div>
                )}
                {config.dance_video_path && (
                  <div>
                    视频：<span className="font-mono">{config.dance_video_path}</span>
                  </div>
                )}
                {(config.ratio || config.duration) && (
                  <div>
                    {config.ratio} · {config.duration}s · {config.resolution || "Pro 720p"}
                  </div>
                )}
              </div>
            </div>
          </TableCell>
        </TableRow>
      )}
    </>
  );
}
