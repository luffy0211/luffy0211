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
  currentStep?: string;
  retryCount?: number;
}

export interface BatchResult {
  batchId: string;
  mainImages: string[];
  whiteBg: string | null;
  skuImages: string[];
  // Original main images before text overlay (for undo)
  originalMainImages?: string[];
  // Context for regenerating individual hero images
  heroContext?: {
    sceneImageUrls: string[];
    modelImageUrl: string;
    clothingDesc: string;
  };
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
  parentId?: string;       // 裁切图指向原图 id
  sceneGroupId?: string;   // 同一组（原图+裁切）共享此 id
  isCrop?: boolean;        // true = 自动裁切生成
}

// Re-export API types
export * from './api';
