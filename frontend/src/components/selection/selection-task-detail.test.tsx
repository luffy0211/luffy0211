import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SelectionTaskDetail } from "./selection-task-detail";
import type { Platform, Product, SelectionTask, ShopAccount } from "@/lib/types";

const mocks = vi.hoisted(() => ({
  batchDeleteProducts: vi.fn(),
  createUploadTask: vi.fn(),
  getProductImageBlob: vi.fn(),
  toastError: vi.fn(),
  toastSuccess: vi.fn(),
  usePlatforms: vi.fn(),
  useSearchParams: vi.fn(),
  useSelectionTask: vi.fn(),
  useSelectionTaskProducts: vi.fn(),
  useShopAccounts: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useSearchParams: () => mocks.useSearchParams(),
}));

vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: { href: string; children: ReactNode }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

vi.mock("@/hooks/use-platforms", () => ({
  usePlatforms: (verify?: boolean, codes?: string[]) => mocks.usePlatforms(verify, codes),
}));

vi.mock("@/hooks/use-selection-tasks", () => ({
  useSelectionTask: (id: number | null) => mocks.useSelectionTask(id),
  useSelectionTaskProducts: (taskId: number | null, enabledWhenReady?: boolean) =>
    mocks.useSelectionTaskProducts(taskId, enabledWhenReady),
}));

vi.mock("@/hooks/use-shop-accounts", () => ({
  useShopAccounts: (platformCode?: string) => mocks.useShopAccounts(platformCode),
}));

vi.mock("@/lib/api/products", () => ({
  batchDeleteProducts: (ids: number[]) => mocks.batchDeleteProducts(ids),
  getProductImageBlob: (id: number) => mocks.getProductImageBlob(id),
}));

vi.mock("@/lib/api/tasks", () => ({
  createUploadTask: (body: unknown) => mocks.createUploadTask(body),
}));

vi.mock("sonner", () => ({
  toast: {
    error: (message: string) => mocks.toastError(message),
    success: (message: string) => mocks.toastSuccess(message),
  },
}));

const selectionTask: SelectionTask = {
  id: 42,
  user_id: 1,
  status: "done",
  error_msg: "",
  progress_pct: 100,
  result_json: JSON.stringify({ total: 1 }),
  started_at: "2026-06-05T10:00:00",
  finished_at: "2026-06-05T10:10:00",
  created_at: "2026-06-05T09:59:00",
};

const localImageProduct: Product = {
  id: 101,
  title: "Test Dress",
  price: "19.90",
  sale_price: "29.90",
  sale_title: "Summer Set",
  url: "https://example.test/product/101",
  style: "",
  color: "",
  season: "",
  material: "",
  fabric: "",
  safety_level: "",
  height: "",
  gender: "",
  main_images: "C:/data/images/101.jpg",
  sku_images: "",
  oss_image_urls: "",
  bg_image_url: "",
  source: "3e3e",
  status: "new",
  crawled_at: "2026-06-05T10:11:00",
  created_at: "2026-06-05T10:11:00",
};

const doudianPlatform: Platform = {
  id: 1,
  code: "doudian",
  name: "Doudian",
  login_active: true,
  login_verified: true,
  last_login: "2026-06-05T09:00:00",
};

const xhsPlatform: Platform = {
  id: 2,
  code: "xhs",
  name: "XHS",
  login_active: true,
  login_verified: true,
  last_login: "2026-06-05T09:00:00",
};

const shopAccount: ShopAccount = {
  id: 7,
  platform_code: "doudian",
  account_name: "Main Store",
  login_active: true,
  login_capabilities: { listing: true, after_sale: false },
  supported_capabilities: ["after_sale", "listing"],
  last_login: "2026-06-05T09:00:00",
  created_at: "2026-06-05T08:00:00",
};

const secondShopAccount: ShopAccount = {
  ...shopAccount,
  id: 8,
  account_name: "Second Store",
};

const xhsShopAccount: ShopAccount = {
  ...shopAccount,
  id: 9,
  platform_code: "xhs",
  account_name: "XHS Store",
  login_capabilities: { listing: true, content: false },
  supported_capabilities: ["listing", "content"],
};

beforeEach(() => {
  for (const mock of Object.values(mocks)) {
    mock.mockReset();
  }

  mocks.useSearchParams.mockReturnValue(new URLSearchParams({ taskId: "42" }));
  mocks.useSelectionTask.mockReturnValue({
    data: selectionTask,
    error: null,
    isError: false,
    isFetching: false,
    isLoading: false,
  });
  mocks.useSelectionTaskProducts.mockReturnValue({
    data: [localImageProduct],
    error: null,
    isError: false,
    isFetching: false,
    isLoading: false,
    refetch: vi.fn(),
  });
  mocks.usePlatforms.mockReturnValue({
    data: [doudianPlatform],
    error: null,
    isError: false,
    isFetching: false,
    isLoading: false,
  });
  mocks.useShopAccounts.mockReturnValue({
    data: [shopAccount],
    error: null,
    isError: false,
    isFetching: false,
    isLoading: false,
  });
  mocks.getProductImageBlob.mockResolvedValue(new Blob(["image"], { type: "image/jpeg" }));
  mocks.createUploadTask.mockResolvedValue({ id: 99 });

  Object.defineProperty(URL, "createObjectURL", {
    value: vi.fn(() => "blob:product-101"),
    configurable: true,
  });
  Object.defineProperty(URL, "revokeObjectURL", {
    value: vi.fn(),
    configurable: true,
  });
});

describe("SelectionTaskDetail", () => {
  it("renders a readable task error state", () => {
    mocks.useSelectionTask.mockReturnValue({
      data: null,
      error: new Error("任务不存在"),
      isError: true,
      isFetching: false,
      isLoading: false,
    });
    const { container } = render(<SelectionTaskDetail taskId="42" />);

    expect(screen.getByText("选品任务加载失败")).toBeInTheDocument();
    expect(screen.getByText("任务不存在")).toBeInTheDocument();
    expect(screen.getByText("返回选品列表")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/閫|杩|鍔犺浇/);
  });

  it("loads local product images through the authenticated blob API", async () => {
    const { container } = render(<SelectionTaskDetail taskId="42" />);

    await waitFor(() => {
      expect(mocks.getProductImageBlob).toHaveBeenCalledWith(101);
    });
    const image = await screen.findByAltText("Test Dress");

    expect(image).toHaveAttribute("src", "blob:product-101");
    expect(container.querySelector('img[src*="token="]')).toBeNull();
    expect(container.querySelector('img[src*="/products/images/101"]')).toBeNull();
  });

  it("opens the publish dialog and submits selected products to the selected doudian account", async () => {
    render(<SelectionTaskDetail taskId="42" />);

    fireEvent.click(screen.getByLabelText("select product 101"));
    fireEvent.click(screen.getByLabelText("open publish dialog"));
    const confirmButton = screen.getByLabelText("confirm publish");

    expect(confirmButton).toBeDisabled();

    fireEvent.click(screen.getByLabelText("select platform doudian"));

    expect(screen.getByText("Main Store")).toBeInTheDocument();
    expect(confirmButton).toBeDisabled();
    fireEvent.click(screen.getByLabelText("toggle shop account 7"));
    expect(confirmButton).toBeEnabled();

    fireEvent.click(confirmButton);

    await waitFor(() => {
      expect(mocks.createUploadTask).toHaveBeenCalledWith({
        product_ids: [101],
        platforms: ["doudian"],
        account_ids: { doudian: 7 },
        schedule_type: "immediate",
        browser_mode: "foreground",
        auto_pricing: false,
        auto_title: false,
      });
    });
  });

  it("creates non-doudian publish tasks once when doudian is split by multiple shops", async () => {
    mocks.usePlatforms.mockReturnValue({
      data: [doudianPlatform, xhsPlatform],
      error: null,
      isError: false,
      isFetching: false,
      isLoading: false,
    });
    mocks.useShopAccounts.mockReturnValue({
      data: [shopAccount, secondShopAccount, xhsShopAccount],
      error: null,
      isError: false,
      isFetching: false,
      isLoading: false,
    });
    render(<SelectionTaskDetail taskId="42" />);

    fireEvent.click(screen.getByLabelText("select product 101"));
    fireEvent.click(screen.getByLabelText("open publish dialog"));
    fireEvent.click(screen.getByLabelText("select platform doudian"));
    fireEvent.click(screen.getByLabelText("select platform xhs"));
    fireEvent.click(screen.getByLabelText("run upload in background"));
    expect(screen.getByLabelText("confirm publish")).toBeDisabled();
    fireEvent.click(screen.getByLabelText("toggle shop account 7"));
    fireEvent.click(screen.getByLabelText("toggle shop account 8"));
    fireEvent.change(screen.getByDisplayValue("请选择店铺"), { target: { value: "9" } });
    fireEvent.click(screen.getByLabelText("confirm publish"));

    await waitFor(() => {
      expect(mocks.createUploadTask).toHaveBeenCalledTimes(3);
    });
    expect(mocks.createUploadTask).toHaveBeenNthCalledWith(
      1,
      expect.objectContaining({
        product_ids: [101],
        platforms: ["xhs"],
        account_ids: { xhs: 9 },
        browser_mode: "hidden",
      }),
    );
    expect(mocks.createUploadTask).toHaveBeenNthCalledWith(
      2,
      expect.objectContaining({
        product_ids: [101],
        platforms: ["doudian"],
        account_ids: { doudian: 7 },
        browser_mode: "hidden",
      }),
    );
    expect(mocks.createUploadTask).toHaveBeenNthCalledWith(
      3,
      expect.objectContaining({
        product_ids: [101],
        platforms: ["doudian"],
        account_ids: { doudian: 8 },
        browser_mode: "hidden",
      }),
    );
  });

  it("resets local publish state when the task id changes", () => {
    const nextProduct = {
      ...localImageProduct,
      id: 202,
      title: "Next Dress",
      sale_title: "Next Set",
    };
    mocks.useSelectionTask.mockImplementation((id: number | null) => ({
      data: { ...selectionTask, id: id ?? 0 },
      error: null,
      isError: false,
      isFetching: false,
      isLoading: false,
    }));
    mocks.useSelectionTaskProducts.mockImplementation((taskId: number | null) => ({
      data: taskId === 88 ? [nextProduct] : [localImageProduct],
      error: null,
      isError: false,
      isFetching: false,
      isLoading: false,
      refetch: vi.fn(),
    }));
    const { rerender } = render(<SelectionTaskDetail taskId="42" />);

    fireEvent.click(screen.getByLabelText("select product 101"));
    fireEvent.click(screen.getByLabelText("open publish dialog"));
    expect(screen.getByLabelText("confirm publish")).toBeInTheDocument();

    rerender(<SelectionTaskDetail taskId="88" />);

    expect(screen.queryByLabelText("confirm publish")).not.toBeInTheDocument();
    expect(screen.getByLabelText("select product 202")).not.toBeChecked();
  });
});
