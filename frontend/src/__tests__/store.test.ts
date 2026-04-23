import { describe, it, expect, beforeEach } from "vitest";
import { useAppStore } from "@/lib/store";

describe("useAppStore", () => {
  beforeEach(() => {
    // Reset store to initial state between tests
    const { setState } = useAppStore;
    setState({
      skus: [],
      selectedCategory: "",
      heroTexts: [],
      defaultInputType: "flat-lay",
      backgrounds: [],
      selectedBgIds: [],
      isGenerating: false,
      globalProgress: 0,
      globalStatus: "",
      batchResult: null,
    });
  });

  it("starts with empty skus", () => {
    expect(useAppStore.getState().skus).toEqual([]);
  });

  it("addSku appends a sku", () => {
    const sku = {
      id: "s1",
      fileName: "test.jpg",
      previewUrl: "blob:test",
      status: "uploaded" as const,
      uploadedUrl: "/uploads/skus/test.jpg",
      inputType: "flat-lay" as const,
    };
    useAppStore.getState().addSku(sku);
    expect(useAppStore.getState().skus).toHaveLength(1);
    expect(useAppStore.getState().skus[0].id).toBe("s1");
  });

  it("removeSku removes by id", () => {
    const sku1 = { id: "s1", fileName: "a.jpg", status: "uploaded" as const };
    const sku2 = { id: "s2", fileName: "b.jpg", status: "uploaded" as const };
    useAppStore.getState().addSku(sku1 as any);
    useAppStore.getState().addSku(sku2 as any);
    useAppStore.getState().removeSku("s1");
    expect(useAppStore.getState().skus).toHaveLength(1);
    expect(useAppStore.getState().skus[0].id).toBe("s2");
  });

  it("updateSku merges partial updates", () => {
    const sku = { id: "s1", fileName: "a.jpg", status: "uploaded" as const };
    useAppStore.getState().addSku(sku as any);
    useAppStore.getState().updateSku("s1", { status: "processing" as any });
    expect(useAppStore.getState().skus[0].status).toBe("processing");
  });

  it("clearSkus resets skus and batchResult", () => {
    useAppStore.getState().addSku({ id: "s1", fileName: "a.jpg" } as any);
    useAppStore.getState().setBatchResult({ batchId: "b1", mainImages: [], skuImages: [] } as any);
    useAppStore.getState().clearSkus();
    expect(useAppStore.getState().skus).toEqual([]);
    expect(useAppStore.getState().batchResult).toBeNull();
  });

  it("setCategory updates selectedCategory", () => {
    useAppStore.getState().setCategory("tops");
    expect(useAppStore.getState().selectedCategory).toBe("tops");
  });

  it("addBackground adds and auto-selects first bg", () => {
    const bg = { id: "bg1", url: "/bg1.jpg", label: "BG1" };
    useAppStore.getState().addBackground(bg as any);
    expect(useAppStore.getState().backgrounds).toHaveLength(1);
    expect(useAppStore.getState().selectedBgIds).toEqual(["bg1"]);
  });

  it("toggleBackground toggles selection", () => {
    const bg1 = { id: "bg1", url: "/bg1.jpg" };
    const bg2 = { id: "bg2", url: "/bg2.jpg" };
    useAppStore.getState().addBackground(bg1 as any);
    useAppStore.getState().addBackground(bg2 as any);
    // bg1 was auto-selected, bg2 was not
    expect(useAppStore.getState().selectedBgIds).toEqual(["bg1"]);
    // toggle bg2 on
    useAppStore.getState().toggleBackground("bg2");
    expect(useAppStore.getState().selectedBgIds).toContain("bg2");
    // toggle bg1 off
    useAppStore.getState().toggleBackground("bg1");
    expect(useAppStore.getState().selectedBgIds).not.toContain("bg1");
  });

  it("setGenerating / setGlobalProgress / setGlobalStatus update state", () => {
    useAppStore.getState().setGenerating(true);
    useAppStore.getState().setGlobalProgress(50);
    useAppStore.getState().setGlobalStatus("处理中...");
    const s = useAppStore.getState();
    expect(s.isGenerating).toBe(true);
    expect(s.globalProgress).toBe(50);
    expect(s.globalStatus).toBe("处理中...");
  });

  it("setBatchResult stores result", () => {
    const result = {
      batchId: "b1",
      mainImages: ["/m1.jpg"],
      skuImages: ["/sk1.jpg"],
      whiteBg: "/wb.jpg",
    };
    useAppStore.getState().setBatchResult(result as any);
    expect(useAppStore.getState().batchResult?.batchId).toBe("b1");
  });

  it("setHeroTexts updates heroTexts", () => {
    useAppStore.getState().setHeroTexts(["Hello", "World"]);
    expect(useAppStore.getState().heroTexts).toEqual(["Hello", "World"]);
  });

  it("defaultInputType defaults to flat-lay", () => {
    expect(useAppStore.getState().defaultInputType).toBe("flat-lay");
  });

  it("setDefaultInputType updates defaultInputType", () => {
    useAppStore.getState().setDefaultInputType("mannequin");
    expect(useAppStore.getState().defaultInputType).toBe("mannequin");
    useAppStore.getState().setDefaultInputType("model-wearing");
    expect(useAppStore.getState().defaultInputType).toBe("model-wearing");
  });

  it("has default models", () => {
    expect(useAppStore.getState().models).toHaveLength(2);
    expect(useAppStore.getState().models[0].id).toBe("model-female");
    expect(useAppStore.getState().models[1].id).toBe("model-male");
  });
});
