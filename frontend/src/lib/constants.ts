export const AGENT_DOWNLOAD_URL =
  "https://jvlangai-downloads.oss-cn-hangzhou.aliyuncs.com/jvlang-agent.exe";

export const TOKEN_KEY = "jvlang_auth_token";
export const REFRESH_TOKEN_KEY = "jvlang_refresh_token";

export const PLATFORMS = [
  { code: "doudian", name: "抖店" },
  { code: "xiaohongshu", name: "小红书" },
  { code: "shipinhao", name: "视频号" },
  { code: "qianniu", name: "千牛" },
  { code: "pinduoduo", name: "拼多多" },
  { code: "3e3e", name: "3e3e" },
  { code: "taobao", name: "淘宝" },
] as const;

export type PlatformCode = (typeof PLATFORMS)[number]["code"];

export const TASK_STATUS = {
  pending: { label: "等待中", tone: "muted" },
  running: { label: "运行中", tone: "warning" },
  completed: { label: "已完成", tone: "success" },
  failed: { label: "失败", tone: "danger" },
  cancelled: { label: "已取消", tone: "muted" },
  partial: { label: "部分完成", tone: "warning" },
} as const;
