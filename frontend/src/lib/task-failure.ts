export interface FailureHint {
  title: string;
  description: string;
  actionHref?: string;
  actionLabel?: string;
}

export function classifyFailureMessage(error: string): FailureHint | null {
  const normalized = (error || "").toLowerCase();
  if (!normalized) return null;

  if (
    normalized.includes("本地代理未连接") ||
    (normalized.includes("agent") && (normalized.includes("offline") || normalized.includes("未连接")))
  ) {
    return {
      title: "Agent 未在线",
      description: "任务没有拿到本机 Agent，请先确认当前电脑的 Agent 已连接，再重新执行任务。",
      actionHref: "/jvlang/platforms",
      actionLabel: "查看 Agent",
    };
  }

  if (
    normalized.includes("登录态") ||
    normalized.includes("未登录") ||
    normalized.includes("重新登录") ||
    normalized.includes("login required") ||
    normalized.includes("login page") ||
    normalized.includes("passport") ||
    normalized.includes("扫码") ||
    normalized.includes("订单管理")
  ) {
    return {
      title: "店铺登录态可能已失效",
      description: "请到账号管理重新登录这个店铺，登录完成后再重新创建任务。",
      actionHref: "/jvlang/accounts",
      actionLabel: "去重新登录",
    };
  }

  if (
    normalized.includes("target page") ||
    normalized.includes("browser has been closed") ||
    normalized.includes("context or browser has been closed")
  ) {
    return {
      title: "浏览器被关闭或会话中断",
      description: "请重新执行任务；如果连续出现，先到账号管理重新登录对应店铺。",
      actionHref: "/jvlang/accounts",
      actionLabel: "检查登录态",
    };
  }

  return null;
}
