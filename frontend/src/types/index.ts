export type SkuCategory = "tops" | "bottoms" | "suits" | "homewear" | "dresses";

export interface SkuItem {
  id: string;
  file: File;
  previewUrl: string;
  gender: "male" | "female";
  status: "pending" | "processing" | "done" | "error";
  progress: number;
  error?: string;
  transparentUrl?: string;
  tryOnUrl?: string;
}

export interface BatchResult {
  batchId: string;
  mainImages: string[];
  whiteBg: string | null;
  skuImages: string[];
}

export interface ModelPhoto {
  id: string;
  url: string;
  gender: "male" | "female";
  label: string;
}

export interface BackgroundItem {
  id: string;
  url: string;
  label: string;
  category: string;
  isPreset: boolean;
}
