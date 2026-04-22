import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { getFullUrl, getApiBase, fetchWithRetry } from "@/lib/api";

describe("getFullUrl", () => {
  it("returns absolute URLs unchanged", () => {
    expect(getFullUrl("https://example.com/img.png")).toBe(
      "https://example.com/img.png"
    );
    expect(getFullUrl("http://localhost:8000/outputs/test.png")).toBe(
      "http://localhost:8000/outputs/test.png"
    );
  });

  it("prepends API_BASE to relative paths", () => {
    const base = getApiBase();
    expect(getFullUrl("/outputs/abc.png")).toBe(`${base}/outputs/abc.png`);
    expect(getFullUrl("/uploads/skus/img.jpg")).toBe(
      `${base}/uploads/skus/img.jpg`
    );
  });

  it("handles empty string", () => {
    const base = getApiBase();
    expect(getFullUrl("")).toBe(`${base}`);
  });
});

describe("getApiBase", () => {
  it("returns a string", () => {
    expect(typeof getApiBase()).toBe("string");
  });

  it("returns a URL-like value", () => {
    const base = getApiBase();
    expect(base).toMatch(/^https?:\/\//);
  });
});

describe("API functions throw on non-ok responses", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve({
          ok: false,
          statusText: "Bad Request",
          text: () => Promise.resolve("error detail"),
        })
      )
    );
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("uploadFile throws on error", async () => {
    const { uploadFile } = await import("@/lib/api");
    const file = new File(["x"], "test.jpg", { type: "image/jpeg" });
    // File is small enough to skip compression
    await expect(uploadFile(file, "skus")).rejects.toThrow("upload failed");
  });

  it("removeBg throws on error", async () => {
    const { removeBg } = await import("@/lib/api");
    const file = new File(["x"], "test.jpg", { type: "image/jpeg" });
    await expect(removeBg(file)).rejects.toThrow("removeBg failed");
  });

  it("downloadZip throws on error", async () => {
    const { downloadZip } = await import("@/lib/api");
    await expect(downloadZip(["/a.png"], ["A"])).rejects.toThrow(
      "downloadZip failed"
    );
  });

  it("getDanceTemplates throws on error", async () => {
    const { getDanceTemplates } = await import("@/lib/api");
    await expect(getDanceTemplates()).rejects.toThrow(
      "getDanceTemplates failed"
    );
  });

  it("getDanceMusic throws on error", async () => {
    const { getDanceMusic } = await import("@/lib/api");
    await expect(getDanceMusic()).rejects.toThrow("getDanceMusic failed");
  });
});

describe("API functions call correct endpoints", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn(() =>
      Promise.resolve({
        ok: true,
        json: () => Promise.resolve({ id: "123", url: "/test" }),
        blob: () => Promise.resolve(new Blob(["zip"])),
        text: () => Promise.resolve("ok"),
      })
    );
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("removeBg posts to /api/remove-bg", async () => {
    const { removeBg } = await import("@/lib/api");
    const file = new File(["x"], "test.jpg", { type: "image/jpeg" });
    await removeBg(file);
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/api/remove-bg"),
      expect.objectContaining({ method: "POST" })
    );
  });

  it("tryOn posts JSON to /api/try-on", async () => {
    const { tryOn } = await import("@/lib/api");
    await tryOn("/model.jpg", "/garment.jpg", "tops");
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/api/try-on"),
      expect.objectContaining({
        method: "POST",
        headers: { "Content-Type": "application/json" },
      })
    );
    const body = JSON.parse(fetchMock.mock.calls[0][1].body);
    expect(body.model_image_url).toBe("/model.jpg");
    expect(body.garment_image_url).toBe("/garment.jpg");
    expect(body.category).toBe("tops");
  });

  it("getDanceTemplates fetches /api/dance/templates", async () => {
    fetchMock.mockResolvedValueOnce({
      ok: true,
      json: () => Promise.resolve([]),
    });
    const { getDanceTemplates } = await import("@/lib/api");
    await getDanceTemplates();
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/api/dance/templates")
    );
  });

  it("splitScene posts to /api/upload/split-scene", async () => {
    const { splitScene } = await import("@/lib/api");
    await splitScene({
      image_url: "/img.jpg",
      parent_id: "p1",
      parent_label: "Scene",
    });
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/api/upload/split-scene"),
      expect.objectContaining({ method: "POST" })
    );
  });

  it("applyTemplate posts to /api/text-template/apply", async () => {
    fetchMock.mockResolvedValueOnce({
      ok: true,
      json: () => Promise.resolve({ success: true, url: "/result.png" }),
    });
    const { applyTemplate } = await import("@/lib/api");
    await applyTemplate({
      main_image_url: "/main.jpg",
      template_url: "/tpl.png",
      position_x: 0.5,
      position_y: 0.5,
      scale: 1.0,
    });
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/api/text-template/apply"),
      expect.objectContaining({ method: "POST" })
    );
  });
});

describe("generateDanceVideo", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("throws when backend returns failed status", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve({
              task_id: "t1",
              status: "failed",
              message: "GPU busy",
            }),
        })
      )
    );
    const { generateDanceVideo } = await import("@/lib/api");
    await expect(
      generateDanceVideo({
        image_url: "/img.jpg",
        dance_template_id: "d1",
      })
    ).rejects.toThrow("GPU busy");
  });

  it("returns task data on success", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve({
              task_id: "t1",
              status: "pending",
              message: "ok",
            }),
        })
      )
    );
    const { generateDanceVideo } = await import("@/lib/api");
    const result = await generateDanceVideo({
      image_url: "/img.jpg",
      dance_template_id: "d1",
    });
    expect(result.task_id).toBe("t1");
    expect(result.status).toBe("pending");
  });
});

describe("fetchWithRetry", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("returns response on first success", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve({ ok: true, status: 200 }))
    );
    const res = await fetchWithRetry("http://test/api", { retries: 2 });
    expect(res.ok).toBe(true);
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it("retries on 500 and succeeds on second attempt", async () => {
    const mockFetch = vi
      .fn()
      .mockResolvedValueOnce({ ok: false, status: 500 })
      .mockResolvedValueOnce({ ok: true, status: 200 });
    vi.stubGlobal("fetch", mockFetch);
    const res = await fetchWithRetry("http://test/api", { retries: 1 });
    expect(res.ok).toBe(true);
    expect(mockFetch).toHaveBeenCalledTimes(2);
  });

  it("retries on network error and succeeds", async () => {
    const mockFetch = vi
      .fn()
      .mockRejectedValueOnce(new Error("network error"))
      .mockResolvedValueOnce({ ok: true, status: 200 });
    vi.stubGlobal("fetch", mockFetch);
    const res = await fetchWithRetry("http://test/api", { retries: 1 });
    expect(res.ok).toBe(true);
    expect(mockFetch).toHaveBeenCalledTimes(2);
  });

  it("throws after all retries exhausted", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.reject(new Error("offline")))
    );
    await expect(
      fetchWithRetry("http://test/api", { retries: 1 })
    ).rejects.toThrow("offline");
    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it("returns 4xx without retrying", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve({ ok: false, status: 400 }))
    );
    const res = await fetchWithRetry("http://test/api", { retries: 2 });
    expect(res.status).toBe(400);
    expect(fetch).toHaveBeenCalledTimes(1);
  });
});
