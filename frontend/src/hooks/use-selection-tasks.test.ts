import { describe, expect, it } from "vitest";
import { ApiError } from "@/lib/api/client";
import { shouldRetrySelectionTask } from "./use-selection-tasks";

describe("shouldRetrySelectionTask", () => {
  it("does not retry missing selection tasks", () => {
    expect(shouldRetrySelectionTask(0, new ApiError("任务不存在", 404))).toBe(false);
  });

  it("retries transient errors with a small cap", () => {
    expect(shouldRetrySelectionTask(0, new ApiError("server error", 500))).toBe(true);
    expect(shouldRetrySelectionTask(1, new Error("network error"))).toBe(true);
    expect(shouldRetrySelectionTask(2, new Error("network error"))).toBe(false);
  });
});
