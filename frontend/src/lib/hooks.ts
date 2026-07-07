import { useState, useEffect } from "react";

export function useCheckboxSelection<T extends { id: number }>(items: T[]) {
  const [selected, setSelected] = useState<Set<number>>(new Set());

  const toggle = (id: number) => {
    setSelected((prev) => {
      const n = new Set(prev);
      n.has(id) ? n.delete(id) : n.add(id);
      return n;
    });
  };

  const toggleAll = () => {
    setSelected(
      selected.size === items.length
        ? new Set()
        : new Set(items.map((i) => i.id))
    );
  };

  const isAllSelected = selected.size === items.length && items.length > 0;

  return { selected, toggle, toggleAll, isAllSelected, setSelected };
}

export function usePolling(
  fetchFn: () => void,
  hasActive: boolean,
  intervalMs = 5000
) {
  useEffect(() => {
    if (!hasActive) return;
    const timer = setInterval(fetchFn, intervalMs);
    return () => clearInterval(timer);
  }, [fetchFn, hasActive, intervalMs]);
}
