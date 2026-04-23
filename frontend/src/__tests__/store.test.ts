import { describe, it, expect, beforeEach } from "vitest";
import { useAppStore } from "@/lib/store";
import type { Task } from "@/types";

const makeTask = (id: number, overrides: Partial<Task> = {}): Task =>
  ({
    id,
    type: "detail",
    title: `Task ${id}`,
    status: "collecting",
    plan_selected: null,
    upload_ids: [],
    settings: {
      floors_count: 4,
      aspect_ratio: "3:4",
      resolution: "2K",
      language: "中文",
      platform: "淘宝",
      extra: "",
      product_info: "",
    },
    product_info: null,
    plans: null,
    created_at: "2026-04-24T00:00:00",
    updated_at: "2026-04-24T00:00:00",
    floors: [],
    messages: [],
    ...overrides,
  }) as Task;

describe("useAppStore (v2)", () => {
  beforeEach(() => {
    useAppStore.setState({
      currentTaskId: null,
      tasks: [],
      currentTask: null,
    });
  });

  it("starts with null currentTaskId and empty tasks", () => {
    const s = useAppStore.getState();
    expect(s.currentTaskId).toBeNull();
    expect(s.tasks).toEqual([]);
    expect(s.currentTask).toBeNull();
  });

  it("setCurrentTaskId updates id", () => {
    useAppStore.getState().setCurrentTaskId(42);
    expect(useAppStore.getState().currentTaskId).toBe(42);
    useAppStore.getState().setCurrentTaskId(null);
    expect(useAppStore.getState().currentTaskId).toBeNull();
  });

  it("setTasks replaces the list", () => {
    const a = makeTask(1);
    const b = makeTask(2);
    useAppStore.getState().setTasks([a, b]);
    expect(useAppStore.getState().tasks).toHaveLength(2);
    expect(useAppStore.getState().tasks[0].id).toBe(1);
  });

  it("upsertTask inserts new tasks at the front", () => {
    useAppStore.getState().upsertTask(makeTask(1));
    useAppStore.getState().upsertTask(makeTask(2));
    const ids = useAppStore.getState().tasks.map((t) => t.id);
    expect(ids).toEqual([2, 1]);
  });

  it("upsertTask updates existing task in place", () => {
    useAppStore.getState().upsertTask(makeTask(1, { status: "collecting" }));
    useAppStore.getState().upsertTask(makeTask(2));
    useAppStore.getState().upsertTask(makeTask(1, { status: "done" }));
    const tasks = useAppStore.getState().tasks;
    expect(tasks).toHaveLength(2);
    const t1 = tasks.find((t) => t.id === 1)!;
    expect(t1.status).toBe("done");
  });

  it("removeTask filters by id", () => {
    useAppStore.getState().setTasks([makeTask(1), makeTask(2), makeTask(3)]);
    useAppStore.getState().removeTask(2);
    const ids = useAppStore.getState().tasks.map((t) => t.id);
    expect(ids).toEqual([1, 3]);
  });

  it("setCurrentTask stores and clears", () => {
    const t = makeTask(7, { status: "generating" });
    useAppStore.getState().setCurrentTask(t);
    expect(useAppStore.getState().currentTask?.id).toBe(7);
    expect(useAppStore.getState().currentTask?.status).toBe("generating");
    useAppStore.getState().setCurrentTask(null);
    expect(useAppStore.getState().currentTask).toBeNull();
  });
});
