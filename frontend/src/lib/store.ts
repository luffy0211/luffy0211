import { create } from "zustand";
import { persist } from "zustand/middleware";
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

  // Hero text overlay
  heroTexts: string[];
  setHeroTexts: (texts: string[]) => void;

  // Model photos (preset, auto-matched by gender)
  models: ModelPhoto[];

  // Backgrounds (multi select)
  backgrounds: BackgroundItem[];
  selectedBgIds: string[];
  addBackground: (bg: BackgroundItem) => void;
  addBackgrounds: (bgs: BackgroundItem[]) => void;
  toggleBackground: (id: string) => void;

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

export const useAppStore = create<AppState>()(
  persist(
    (set) => ({
      skus: [],
      addSku: (sku) => set((s) => ({ skus: [...s.skus, sku] })),
      removeSku: (id) =>
        set((s) => {
          const target = s.skus.find((x) => x.id === id);
          if (target?.previewUrl) {
            URL.revokeObjectURL(target.previewUrl);
          }
          return { skus: s.skus.filter((x) => x.id !== id) };
        }),
      updateSku: (id, updates) =>
        set((s) => ({
          skus: s.skus.map((x) => (x.id === id ? { ...x, ...updates } : x)),
        })),
      clearSkus: () =>
        set((s) => {
          s.skus.forEach((sku) => {
            if (sku.previewUrl) {
              URL.revokeObjectURL(sku.previewUrl);
            }
          });
          return { skus: [], batchResult: null };
        }),

      selectedCategory: "tops",
      setCategory: (c) => set({ selectedCategory: c }),

      heroTexts: [],
      setHeroTexts: (texts) => set({ heroTexts: texts }),

      models: defaultModels,

      backgrounds: [],
      selectedBgIds: [],
      addBackground: (bg) =>
        set((s) => ({
          backgrounds: [...s.backgrounds, bg],
          selectedBgIds: s.selectedBgIds.length === 0 ? [bg.id] : s.selectedBgIds,
        })),
      addBackgrounds: (bgs) =>
        set((s) => ({
          backgrounds: [...s.backgrounds, ...bgs],
        })),
      toggleBackground: (id) =>
        set((s) => ({
          selectedBgIds: s.selectedBgIds.includes(id)
            ? s.selectedBgIds.filter((x) => x !== id)
            : [...s.selectedBgIds, id],
        })),

      isGenerating: false,
      setGenerating: (v) => set({ isGenerating: v }),
      globalProgress: 0,
      setGlobalProgress: (v) => set({ globalProgress: v }),
      globalStatus: "",
      setGlobalStatus: (v) => set({ globalStatus: v }),

      batchResult: null,
      setBatchResult: (result) => set({ batchResult: result }),
    }),
    {
      name: "ecom-optimizer-store",
      partialize: (state) => ({
        batchResult: state.batchResult,
        selectedCategory: state.selectedCategory,
        heroTexts: state.heroTexts,
      }),
    }
  )
);
