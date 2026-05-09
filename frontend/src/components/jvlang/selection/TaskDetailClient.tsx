"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";
import { jvlangFetchTask, jvlangFetchTaskCandidates, type SelectionTask, type CandidateSummary } from "@/lib/jvlang-api";
import { CandidateCard } from "./CandidateCard";
import { CandidateDetailModal } from "./CandidateDetailModal";

const POLLING_STATES = ["pending", "crawling", "scoring", "llm_analyzing"];

export function SelectionTaskDetailClient() {
  const params = useParams();
  const taskId = Number(params.taskId);
  const [task, setTask] = useState<SelectionTask | null>(null);
  const [candidates, setCandidates] = useState<CandidateSummary[]>([]);
  const [openCandidate, setOpenCandidate] = useState<number | null>(null);

  const fetchAll = useCallback(async () => {
    const t = await jvlangFetchTask(taskId);
    setTask(t.data);
    if (t.data.status === "done" || t.data.status === "partial") {
      const c = await jvlangFetchTaskCandidates(taskId);
      setCandidates(c.data.items);
    }
  }, [taskId]);

  useEffect(() => { fetchAll(); }, [fetchAll]);

  useEffect(() => {
    if (!task || !POLLING_STATES.includes(task.status)) return;
    const id = setInterval(fetchAll, 5000);
    return () => clearInterval(id);
  }, [task, fetchAll]);

  if (!task) return <div className="p-8 text-center text-neutral-400">加载中...</div>;

  const isRunning = POLLING_STATES.includes(task.status);

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-7xl mx-auto px-5 py-6 space-y-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h1 className="text-xl font-bold">选品任务 #{task.id}</h1>
            <div className="mt-1 flex flex-wrap gap-2 text-xs text-neutral-500">
              <span>策略：{task.strategy_label}</span>
              <span>性别：{task.gender}</span>
              <span>年龄：{task.age_segment === "xiao" ? "小童" : "大童"}</span>
              <span>平台：{task.platforms.join("、")}</span>
            </div>
          </div>
          <StatusBadge status={task.status} />
        </div>

        {isRunning && (
          <div className="bg-white rounded-xl border border-[rgba(199,210,254,0.5)] p-4">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm font-bold">{task.progress_stage || task.status}</span>
              <span className="text-sm text-[#4158d0]">{task.progress_pct}%</span>
            </div>
            <div className="h-2 bg-neutral-100 rounded-full overflow-hidden">
              <div className="h-full bg-gradient-to-r from-[#4158d0] to-[#c850c0] transition-all" style={{ width: `${task.progress_pct}%` }} />
            </div>
          </div>
        )}

        {task.sources_failed.length > 0 && (
          <div className="bg-amber-50 border border-amber-200 rounded-xl px-4 py-3 text-sm text-amber-800">
            ⚠ 部分数据源未成功：{task.sources_failed.join("、")}（仍按可用数据出结果）
          </div>
        )}

        {candidates.length > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {candidates.map((c, i) => (
              <CandidateCard key={c.candidate_id} c={c} rank={i + 1} onOpen={() => setOpenCandidate(c.candidate_id)} />
            ))}
          </div>
        )}

        {(task.status === "done" || task.status === "partial") && candidates.length === 0 && (
          <div className="py-16 text-center text-neutral-400">
            <p>本次任务没有产出符合质量要求的候选。</p>
            <p className="text-xs mt-2">建议：换个策略，或扩大平台选择</p>
          </div>
        )}
      </div>

      {openCandidate !== null && (
        <CandidateDetailModal
          candidateId={openCandidate}
          onClose={() => setOpenCandidate(null)}
          onPicked={() => { setOpenCandidate(null); fetchAll(); }}
        />
      )}
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  const m: Record<string, { l: string; c: string }> = {
    pending: { l: "排队中", c: "bg-neutral-200 text-neutral-700" },
    crawling: { l: "采集数据中", c: "bg-blue-100 text-blue-700" },
    scoring: { l: "规则评分中", c: "bg-blue-100 text-blue-700" },
    llm_analyzing: { l: "AI 分析中", c: "bg-purple-100 text-purple-700" },
    done: { l: "已完成", c: "bg-emerald-100 text-emerald-700" },
    partial: { l: "部分完成", c: "bg-amber-100 text-amber-700" },
    failed: { l: "失败", c: "bg-red-100 text-red-700" },
  };
  const s = m[status] || m.pending;
  return <span className={`px-2 py-1 rounded-full text-xs font-bold ${s.c}`}>{s.l}</span>;
}
