import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FailureLedgerPanel } from "./failure-ledger-panel";
import type {
  FailureLedgerQuery,
  FailureLedgerResponse,
  FailureLedgerSummary,
  FailureLedgerSummaryQuery,
} from "@/lib/types";

const refetch = vi.fn();
const summaryRefetch = vi.fn();
const useFailuresMock = vi.fn();
const useFailureSummaryMock = vi.fn();
const exportFailuresMock = vi.fn();
const toastSuccessMock = vi.fn();
const toastErrorMock = vi.fn();

vi.mock("@/hooks/use-monitor", () => ({
  useFailures: (params: FailureLedgerQuery) => useFailuresMock(params),
  useFailureSummary: (params: FailureLedgerSummaryQuery) => useFailureSummaryMock(params),
}));

vi.mock("@/lib/api/monitor", () => ({
  exportFailures: (params: FailureLedgerSummaryQuery) => exportFailuresMock(params),
}));

vi.mock("@/lib/toast", () => ({
  toast: {
    success: (message: string) => toastSuccessMock(message),
    error: (message: string) => toastErrorMock(message),
  },
}));

function makeResponse(): FailureLedgerResponse {
  return {
    total: 2,
    items: [
      {
        id: 1,
        user_id: 1,
        task_id: 11,
        task_item_id: 21,
        task_type: "upload",
        platform: "doudian",
        shop_account_id: 8,
        shop_account_name: "抖店一号",
        operator_name: "运营 A",
        product_id: 101,
        product_title: "儿童短袖套装",
        status: "failed",
        failure_category: "agent_offline",
        failure_detail: "Agent not connected",
        retry_count: 0,
        retry_result: "not_retried",
        owner: "",
        manual_minutes: 0,
        screenshot_path: "",
        log_ref: "",
        next_action: "manual_recover",
        high_value: true,
        notified: true,
        fixed_at: null,
        created_at: "2026-06-03T08:20:00",
      },
      {
        id: 2,
        user_id: 1,
        task_id: 12,
        task_item_id: 22,
        task_type: "content_publish",
        platform: "xhs",
        shop_account_id: 9,
        shop_account_name: "小红书一号",
        operator_name: "运营 B",
        product_id: 102,
        product_title: "儿童防晒衣",
        status: "failed",
        failure_category: "unknown_field",
        failure_detail: "页面出现未知字段",
        retry_count: 1,
        retry_result: "failed",
        owner: "",
        manual_minutes: 0,
        screenshot_path: "",
        log_ref: "",
        next_action: "fix_rpc",
        high_value: false,
        notified: false,
        fixed_at: null,
        created_at: "2026-06-03T09:10:00",
      },
    ],
  };
}

function makeSummary(): FailureLedgerSummary {
  return {
    window: {
      days: 1,
      start_at: "2026-06-03T00:00:00",
      end_at: "2026-06-03T10:30:00",
    },
    total: 2,
    high_value: 1,
    notified: 1,
    fix_rpc: 1,
    manual_recover: 1,
    by_category: {
      agent_offline: 1,
      unknown_field: 1,
    },
    by_platform: {
      doudian: 1,
      xhs: 1,
    },
    by_next_action: {
      manual_recover: 1,
      fix_rpc: 1,
    },
    top_items: makeResponse().items,
  };
}

beforeEach(() => {
  refetch.mockReset();
  summaryRefetch.mockReset();
  useFailuresMock.mockReset();
  useFailureSummaryMock.mockReset();
  exportFailuresMock.mockReset();
  toastSuccessMock.mockReset();
  toastErrorMock.mockReset();
  Object.defineProperty(URL, "createObjectURL", {
    value: vi.fn(() => "blob:failure-ledger"),
    configurable: true,
  });
  Object.defineProperty(URL, "revokeObjectURL", {
    value: vi.fn(),
    configurable: true,
  });
  Object.defineProperty(HTMLAnchorElement.prototype, "click", {
    value: vi.fn(),
    configurable: true,
  });
  useFailuresMock.mockReturnValue({
    data: makeResponse(),
    error: null,
    isError: false,
    isFetching: false,
    isLoading: false,
    refetch,
  });
  useFailureSummaryMock.mockReturnValue({
    data: makeSummary(),
    error: null,
    isError: false,
    isFetching: false,
    isLoading: false,
    refetch: summaryRefetch,
  });
  exportFailuresMock.mockResolvedValue(new Blob(["id\n1"], { type: "text/csv" }));
});

describe("FailureLedgerPanel", () => {
  it("renders server summary, breakdowns, notification state, and repair counts", () => {
    render(<FailureLedgerPanel />);

    expect(screen.getByTestId("failure-ledger-panel")).toBeInTheDocument();
    expect(screen.getByText("失败台账")).toBeInTheDocument();
    expect(screen.getByTestId("failure-summary")).toBeInTheDocument();
    expect(screen.getByText("失败总数")).toBeInTheDocument();
    expect(screen.getByText("高价值告警")).toBeInTheDocument();
    expect(screen.getByText("飞书通知")).toBeInTheDocument();
    expect(screen.getByText("待修 RPC")).toBeInTheDocument();
    expect(screen.getAllByText("人工恢复").length).toBeGreaterThan(0);
    expect(screen.getByText("原因")).toBeInTheDocument();
    expect(screen.getByText("平台")).toBeInTheDocument();
    expect(screen.getByText("动作")).toBeInTheDocument();
    expect(screen.getByText("儿童短袖套装")).toBeInTheDocument();
    expect(screen.getAllByText("Agent 离线").length).toBeGreaterThan(0);
    expect(screen.getByText("已通知")).toBeInTheDocument();
    expect(screen.getByText("修 RPC")).toBeInTheDocument();
  });

  it("sends filter changes to the failure query", async () => {
    render(<FailureLedgerPanel />);

    fireEvent.change(screen.getByLabelText("平台筛选"), { target: { value: "xhs" } });

    await waitFor(() => {
      expect(useFailuresMock).toHaveBeenLastCalledWith(
        expect.objectContaining({ days: 1, platform: "xhs", status: "failed", failure_category: "" }),
      );
      expect(useFailureSummaryMock).toHaveBeenLastCalledWith(
        expect.objectContaining({ days: 1, platform: "xhs", status: "failed", failure_category: "" }),
      );
    });
  });

  it("refreshes the ledger on demand", () => {
    render(<FailureLedgerPanel />);

    fireEvent.click(screen.getByRole("button", { name: /刷新/ }));

    expect(refetch).toHaveBeenCalledTimes(1);
    expect(summaryRefetch).toHaveBeenCalledTimes(1);
  });

  it("exports the filtered failure summary as csv", async () => {
    render(<FailureLedgerPanel />);

    fireEvent.click(screen.getByRole("button", { name: /导出 CSV/ }));

    await waitFor(() => {
      expect(exportFailuresMock).toHaveBeenCalledWith(
        expect.objectContaining({ days: 1, status: "failed", platform: "", failure_category: "" }),
      );
    });
    expect(URL.createObjectURL).toHaveBeenCalled();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:failure-ledger");
    expect(toastSuccessMock).toHaveBeenCalledWith("已导出失败台账");
  });
});
