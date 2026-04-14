import { create } from "zustand";
import { persist } from "zustand/middleware";
import type {
  DanceTemplateItem,
  DanceMusicItem,
  DanceTaskStatusResponse,
} from "@/types/api";

interface DanceVideoHistory {
  id: string;
  imageUrl: string;
  templateId: string;
  musicId: string | null;
  videoUrl: string;
  createdAt: number;
}

interface DanceState {
  // Templates & music
  templates: DanceTemplateItem[];
  setTemplates: (t: DanceTemplateItem[]) => void;
  selectedTemplateId: string | null;
  setSelectedTemplateId: (id: string | null) => void;

  musicList: DanceMusicItem[];
  setMusicList: (m: DanceMusicItem[]) => void;
  selectedMusicId: string | null;
  setSelectedMusicId: (id: string | null) => void;

  // Input image
  inputImageUrl: string;
  setInputImageUrl: (url: string) => void;

  // Generation params
  duration: number;
  setDuration: (d: number) => void;
  aspectRatio: string;
  setAspectRatio: (r: string) => void;
  quality: string;
  setQuality: (q: string) => void;

  // Task state
  currentTaskId: string | null;
  setCurrentTaskId: (id: string | null) => void;
  taskStatus: DanceTaskStatusResponse | null;
  setTaskStatus: (s: DanceTaskStatusResponse | null) => void;
  isGenerating: boolean;
  setIsGenerating: (v: boolean) => void;

  // History
  history: DanceVideoHistory[];
  addHistory: (item: DanceVideoHistory) => void;
  clearHistory: () => void;

  // Reset current task
  resetTask: () => void;
}

export const useDanceStore = create<DanceState>()(
  persist(
    (set) => ({
      templates: [],
      setTemplates: (t) => set({ templates: t }),
      selectedTemplateId: null,
      setSelectedTemplateId: (id) => set({ selectedTemplateId: id }),

      musicList: [],
      setMusicList: (m) => set({ musicList: m }),
      selectedMusicId: null,
      setSelectedMusicId: (id) => set({ selectedMusicId: id }),

      inputImageUrl: "",
      setInputImageUrl: (url) => set({ inputImageUrl: url }),

      duration: 10,
      setDuration: (d) => set({ duration: d }),
      aspectRatio: "9:16",
      setAspectRatio: (r) => set({ aspectRatio: r }),
      quality: "basic",
      setQuality: (q) => set({ quality: q }),

      currentTaskId: null,
      setCurrentTaskId: (id) => set({ currentTaskId: id }),
      taskStatus: null,
      setTaskStatus: (s) => set({ taskStatus: s }),
      isGenerating: false,
      setIsGenerating: (v) => set({ isGenerating: v }),

      history: [],
      addHistory: (item) =>
        set((s) => ({ history: [item, ...s.history].slice(0, 50) })),
      clearHistory: () => set({ history: [] }),

      resetTask: () =>
        set({
          currentTaskId: null,
          taskStatus: null,
          isGenerating: false,
        }),
    }),
    {
      name: "dance-video-store",
      partialize: (state) => ({
        history: state.history,
        duration: state.duration,
        aspectRatio: state.aspectRatio,
        quality: state.quality,
      }),
    }
  )
);
