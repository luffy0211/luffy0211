import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import SelectionPage from "./page";

const mocks = vi.hoisted(() => ({
  push: vi.fn(),
  useSelectionTasks: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mocks.push }),
}));

vi.mock("@/hooks/use-selection-tasks", () => ({
  useSelectionTasks: (params?: unknown) => mocks.useSelectionTasks(params),
}));

vi.mock("@/components/selection/selection-create-form", () => ({
  SelectionCreateForm: ({ onCreated }: { onCreated?: (task: { id: number }) => void }) => (
    <button onClick={() => onCreated?.({ id: 88 })}>create selection task</button>
  ),
}));

vi.mock("@/components/selection/selection-task-table", () => ({
  SelectionTaskTable: ({
    onSelect,
    tasks,
  }: {
    onSelect?: (id: number) => void;
    tasks: { id: number }[];
  }) => (
    <div>
      <span>tasks: {tasks.length}</span>
      <button onClick={() => onSelect?.(42)}>open task 42</button>
    </div>
  ),
}));

beforeEach(() => {
  mocks.push.mockReset();
  mocks.useSelectionTasks.mockReset();
  mocks.useSelectionTasks.mockReturnValue({
    data: { total: 1, items: [{ id: 42 }] },
    error: null,
    isError: false,
    isLoading: false,
  });
});

describe("SelectionPage routing", () => {
  it("opens selected tasks through the static detail route", () => {
    render(<SelectionPage />);

    fireEvent.click(screen.getByText("open task 42"));

    expect(mocks.push).toHaveBeenCalledWith("/jvlang/selection/detail?taskId=42");
  });

  it("opens newly created tasks through the static detail route", () => {
    render(<SelectionPage />);

    fireEvent.click(screen.getByText("create selection task"));

    expect(mocks.push).toHaveBeenCalledWith("/jvlang/selection/detail?taskId=88");
  });
});
