import { create } from "zustand";
import type { SkuItem, SkuCategory, ModelPhoto, BackgroundItem, BatchResult } from "@/types";

interface AppState {
  // SKU list
  skus: SkuItem[];
  addSku: (sku: SkuItem) => void;
  removeSku: (id: string) => void;
  updateSku: (id: string, updates: Partial<SkuItem>) => void;
  clearSkus: () => void;

  // Global category
  selectedCategory: SkuCategory;
  setCategory: (c: SkuCategory) => void;

  // Model photos (preset, auto-matched by gender)
  models: ModelPhoto[];

  // Backgrounds (single select)
  backgrounds: BackgroundItem[];
  selectedBgId: string | null;
  addBackground: (bg: BackgroundItem) => void;
  addBackgrounds: (bgs: BackgroundItem[]) => void;
  selectBackground: (id: string) => void;

  // Generation state
  isGenerating: boolean;
  setGenerating: (v: boolean) => void;
  globalProgress: number;
  setGlobalProgress: (v: number) => void;
  globalStatus: string;
  setGlobalStatus: (v: string) => void;

  // Batch result
  batchResult: BatchResult | null;
  setBatchResult: (result: BatchResult | null) => void;
}

const defaultModels: ModelPhoto[] = [
  { id: "model-female", url: "/models/female.jpg", gender: "female", label: "女模特" },
  { id: "model-male", url: "/models/male.jpeg", gender: "male", label: "男模特" },
];

export const useAppStore = create<AppState>((set) => ({
  skus: [],
  addSku: (sku) => set((s) => ({ skus: [...s.skus, sku] })),
  removeSku: (id) => set((s) => ({ skus: s.skus.filter((x) => x.id !== id) })),
  updateSku: (id, updates) =>
    set((s) => ({
      skus: s.skus.map((x) => (x.id === id ? { ...x, ...updates } : x)),
    })),
  clearSkus: () => set({ skus: [], batchResult: null }),

  selectedCategory: "tops",
  setCategory: (c) => set({ selectedCategory: c }),

  models: defaultModels,

  backgrounds: [],
  selectedBgId: null,
  addBackground: (bg) =>
    set((s) => ({
      backgrounds: [...s.backgrounds, bg],
      selectedBgId: s.selectedBgId ?? bg.id,
    })),
  addBackgrounds: (bgs) =>
    set((s) => ({
      backgrounds: [...s.backgrounds, ...bgs],
    })),
  selectBackground: (id) => set({ selectedBgId: id }),

  isGenerating: false,
  setGenerating: (v) => set({ isGenerating: v }),
  globalProgress: 0,
  setGlobalProgress: (v) => set({ globalProgress: v }),
  globalStatus: "",
  setGlobalStatus: (v) => set({ globalStatus: v }),

  batchResult: null,
  setBatchResult: (result) => set({ batchResult: result }),
}));
