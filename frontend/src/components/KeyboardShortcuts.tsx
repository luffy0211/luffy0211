"use client";

import { useEffect } from "react";

interface KeyboardShortcutsProps {
  onSwitchTab: (tab: string) => void;
}

export function KeyboardShortcuts({ onSwitchTab }: KeyboardShortcutsProps) {
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      // Don't trigger when typing in inputs
      const target = e.target as HTMLElement;
      if (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable) {
        return;
      }

      // 1/2 to switch tabs
      if (e.key === "1" && !e.ctrlKey && !e.metaKey) {
        e.preventDefault();
        onSwitchTab("image");
      }
      if (e.key === "2" && !e.ctrlKey && !e.metaKey) {
        e.preventDefault();
        onSwitchTab("dance");
      }
    };

    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [onSwitchTab]);

  return null;
}
