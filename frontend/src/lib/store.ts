import { create } from "zustand";
import { persist } from "zustand/middleware";

import type { Task, UserAccount } from "@/types";

interface AppState {
  currentTaskId: number | null;
  setCurrentTaskId: (id: number | null) => void;
  tasks: Task[];
  setTasks: (tasks: Task[]) => void;
  upsertTask: (task: Task) => void;
  removeTask: (id: number) => void;
  currentTask: Task | null;
  setCurrentTask: (t: Task | null) => void;
  currentUser: UserAccount | null;
  setCurrentUser: (user: UserAccount | null) => void;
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
      removeTask: (id) => {
        const { currentTaskId } = get();
        set({
          tasks: get().tasks.filter((t) => t.id !== id),
          ...(currentTaskId === id ? { currentTaskId: null } : {}),
        });
      },
      currentTask: null,
      setCurrentTask: (t) => set({ currentTask: t }),
      currentUser: null,
      setCurrentUser: (user) => set({ currentUser: user }),
    }),
    {
      name: "kidswear-app-v1",
      partialize: (s) => ({ currentTaskId: s.currentTaskId }),
    },
  ),
);
