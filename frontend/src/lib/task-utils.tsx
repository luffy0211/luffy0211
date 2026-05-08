export function statusBadge(s: string) {
  const map: Record<string, { label: string; cls: string }> = {
    pending: { label: "等待中", cls: "dd-badge-warning" },
    running: { label: "执行中", cls: "dd-badge-info" },
    done: { label: "已完成", cls: "dd-badge-success" },
    failed: { label: "失败", cls: "dd-badge-danger" },
    cancelled: { label: "已取消", cls: "dd-badge-muted" },
  };
  const b = map[s] || { label: s, cls: "" };
  return <span className={`dd-badge text-[11px] ${b.cls}`}>{b.label}</span>;
}
