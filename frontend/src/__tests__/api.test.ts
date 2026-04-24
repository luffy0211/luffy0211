import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import {
  apiUrl,
  uploadImage,
  listTasks,
  createTask,
  getTask,
  deleteTask,
  reorderFloors,
  generatePlans,
  adjustPlans,
  confirmPlan,
  generateAll,
  regenerateFloor,
  editVariant,
  agentChat,
} from "@/lib/api";

function mockJsonResponse(body: unknown, init: Partial<Response> = {}) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
    ...(init as ResponseInit),
  });
}

function mockTextResponse(text: string, status = 500) {
  return new Response(text, { status });
}

describe("apiUrl", () => {
  it("passes through absolute URLs", () => {
    expect(apiUrl("http://x.com/a")).toBe("http://x.com/a");
    expect(apiUrl("https://x.com/a")).toBe("https://x.com/a");
  });

  it("prepends base for relative paths", () => {
    expect(apiUrl("/api/health")).toMatch(/\/api\/health$/);
    expect(apiUrl("api/health")).toMatch(/\/api\/health$/);
  });

  it("returns a string for empty path", () => {
    expect(typeof apiUrl("")).toBe("string");
  });
});

describe("v2 API functions — happy path", () => {
  let fetchSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(mockJsonResponse({}));
  });
  afterEach(() => {
    fetchSpy.mockRestore();
  });

  it("uploadImage posts FormData to /api/upload", async () => {
    fetchSpy.mockResolvedValueOnce(mockJsonResponse({ id: "abc", url: "/uploads/skus/abc.jpg" }));
    const f = new File(["x"], "t.jpg", { type: "image/jpeg" });
    const r = await uploadImage(f, "skus");
    expect(r.id).toBe("abc");
    const [url, init] = fetchSpy.mock.calls[0];
    expect(String(url)).toMatch(/\/api\/upload\?category=skus$/);
    expect((init as RequestInit).method).toBe("POST");
    expect((init as RequestInit).body).toBeInstanceOf(FormData);
  });

  it("listTasks GETs /api/tasks", async () => {
    fetchSpy.mockResolvedValueOnce(mockJsonResponse({ tasks: [] }));
    const r = await listTasks();
    expect(r.tasks).toEqual([]);
    expect(String(fetchSpy.mock.calls[0][0])).toMatch(/\/api\/tasks/);
  });

  it("createTask POSTs JSON payload", async () => {
    fetchSpy.mockResolvedValueOnce(mockJsonResponse({ id: 1 }));
    await createTask({
      type: "detail" as any,
      title: "t",
      upload_ids: ["a"],
      settings: {} as any,
    });
    const init = fetchSpy.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("POST");
    expect(String(init.body)).toContain('"title":"t"');
  });

  it("getTask GETs /api/tasks/{id}", async () => {
    fetchSpy.mockResolvedValueOnce(mockJsonResponse({ id: 42 }));
    await getTask(42);
    expect(String(fetchSpy.mock.calls[0][0])).toMatch(/\/api\/tasks\/42$/);
  });

  it("deleteTask sends DELETE", async () => {
    await deleteTask(5);
    const init = fetchSpy.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("DELETE");
    expect(String(fetchSpy.mock.calls[0][0])).toMatch(/\/api\/tasks\/5$/);
  });

  it("reorderFloors PATCHes ordered ids", async () => {
    await reorderFloors(3, [10, 11, 12]);
    const init = fetchSpy.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("PATCH");
    expect(String(init.body)).toContain('"floor_ids":[10,11,12]');
  });

  it("generatePlans returns plans array", async () => {
    fetchSpy.mockResolvedValueOnce(
      mockJsonResponse({ ok: true, plans: [{ id: "A" }, { id: "B" }, { id: "C" }] }),
    );
    const res = await generatePlans(1, "req");
    expect(res.plans).toHaveLength(3);
    expect(res.plans[0].id).toBe("A");
  });

  it("adjustPlans POSTs base_plan_id and feedback", async () => {
    fetchSpy.mockResolvedValueOnce(mockJsonResponse({ ok: true, plans: [] }));
    await adjustPlans(7, "A", "配色换马卡龙");
    const body = String((fetchSpy.mock.calls[0][1] as RequestInit).body);
    expect(body).toContain('"base_plan_id":"A"');
    expect(body).toContain("马卡龙");
  });

  it("confirmPlan POSTs plan_id", async () => {
    await confirmPlan(7, "C");
    expect(String(fetchSpy.mock.calls[0][0])).toMatch(/\/api\/agent\/confirm$/);
    expect(String((fetchSpy.mock.calls[0][1] as RequestInit).body)).toContain('"plan_id":"C"');
  });

  it("generateAll POSTs to /api/generate/all", async () => {
    fetchSpy.mockResolvedValueOnce(mockJsonResponse({ ok: 4, failed: 0 }));
    const r = await generateAll(1);
    expect(r.ok).toBe(4);
    expect(String(fetchSpy.mock.calls[0][0])).toMatch(/\/api\/generate\/all$/);
  });

  it("regenerateFloor POSTs floor_id and extra_prompt", async () => {
    await regenerateFloor(9, "更清新");
    const body = String((fetchSpy.mock.calls[0][1] as RequestInit).body);
    expect(body).toContain('"floor_id":9');
    expect(body).toContain("更清新");
  });

  it("editVariant POSTs variant_id and instruction", async () => {
    await editVariant(21, "把背景换成白色");
    const body = String((fetchSpy.mock.calls[0][1] as RequestInit).body);
    expect(body).toContain('"variant_id":21');
    expect(body).toContain("白色");
  });
});

describe("v2 API — error path", () => {
  let fetchSpy: ReturnType<typeof vi.spyOn>;
  beforeEach(() => {
    fetchSpy = vi.spyOn(globalThis, "fetch");
  });
  afterEach(() => {
    fetchSpy.mockRestore();
  });

  it("uploadImage throws on non-ok", async () => {
    fetchSpy.mockResolvedValueOnce(mockTextResponse("too big", 413));
    const f = new File(["x"], "t.jpg");
    await expect(uploadImage(f)).rejects.toThrow();
  });

  it("listTasks throws on 500", async () => {
    fetchSpy.mockResolvedValueOnce(mockTextResponse("boom", 500));
    await expect(listTasks()).rejects.toThrow();
  });
});

describe("agentChat SSE + retry", () => {
  let fetchSpy: ReturnType<typeof vi.spyOn>;

  function makeSseResponse(lines: string[]): Response {
    const encoder = new TextEncoder();
    const stream = new ReadableStream({
      start(controller) {
        for (const l of lines) controller.enqueue(encoder.encode(l));
        controller.close();
      },
    });
    return new Response(stream, {
      status: 200,
      headers: { "Content-Type": "text/event-stream" },
    });
  }

  beforeEach(() => {
    fetchSpy = vi.spyOn(globalThis, "fetch");
  });
  afterEach(() => {
    fetchSpy.mockRestore();
  });

  it("accumulates deltas from SSE stream", async () => {
    fetchSpy.mockResolvedValueOnce(
      makeSseResponse([
        'data: {"delta":"你"}\n\n',
        'data: {"delta":"好"}\n\n',
        "data: [DONE]\n\n",
      ]),
    );
    const received: string[] = [];
    await agentChat(1, "hi", (d) => received.push(d));
    expect(received.join("")).toBe("你好");
  });

  it("does NOT retry on HTTP 4xx", async () => {
    fetchSpy.mockResolvedValueOnce(mockTextResponse("bad request", 400));
    await expect(agentChat(1, "hi", () => {})).rejects.toThrow();
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });

  it("does NOT retry after AbortError", async () => {
    const ac = new AbortController();
    const abortErr = Object.assign(new Error("aborted"), { name: "AbortError" });
    fetchSpy.mockRejectedValueOnce(abortErr);
    ac.abort();
    await expect(agentChat(1, "hi", () => {}, ac.signal)).rejects.toThrow();
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });
});
