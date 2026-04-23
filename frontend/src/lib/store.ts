import { create } from "zustand";
import { persist } from "zustand/middleware";

import type { Task } from "@/types";

interface AppState {
  currentTaskId: number | null;
  setCurrentTaskId: (id: number | null) => void;
  tasks: Task[];
  setTasks: (tasks: Task[]) => void;
  upsertTask: (task: Task) => void;
  removeTask: (id: number) => void;
  currentTask: Task | null;
  setCurrentTask: (t: Task | null) => void;
}

export const useAppStore = create<AppState>()(
  persist(
    (set, get) => ({
      currentTaskId: null,
      setCurrentTaskId: (id) => set({ currentTaskId: id }),
      tasks: [],
      setTasks: (tasks) => set({ tasks }),
      upsertTask: (task) => {
        const tasks = [...get().tasks];
        const i = tasks.findIndex((t) => t.id === task.id);
        if (i >= 0) tasks[i] = task;
        else tasks.unshift(task);
        set({ tasks });
      },
      removeTask: (id) => set({ tasks: get().tasks.filter((t) => t.id !== id) }),
      currentTask: null,
      setCurrentTask: (t) => set({ currentTask: t }),
    }),
    {
      name: "kidswear-app-v1",
      partialize: (s) => ({ currentTaskId: s.currentTaskId }),
    },
  ),
);
