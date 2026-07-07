import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ProductImage } from "./product-image";
import type { Product } from "@/lib/types";

const mocks = vi.hoisted(() => ({
  getProductImageBlob: vi.fn(),
}));

vi.mock("@/lib/api/products", () => ({
  getProductImageBlob: (id: number) => mocks.getProductImageBlob(id),
}));

vi.mock("next/image", () => ({
  default: ({ src, alt }: { src: string; alt: string }) => (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={src} alt={alt} />
  ),
}));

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

beforeEach(() => {
  mocks.getProductImageBlob.mockReset();
  mocks.getProductImageBlob.mockResolvedValue(new Blob(["image"], { type: "image/jpeg" }));

  Object.defineProperty(URL, "createObjectURL", {
    value: vi.fn(() => "blob:shared-product-101"),
    configurable: true,
  });
  Object.defineProperty(URL, "revokeObjectURL", {
    value: vi.fn(),
    configurable: true,
  });
});

describe("ProductImage", () => {
  it("loads local product images through the blob API without exposing token query strings", async () => {
    const { container, unmount } = render(<ProductImage product={localImageProduct} size={80} />);

    await waitFor(() => {
      expect(mocks.getProductImageBlob).toHaveBeenCalledWith(101);
    });
    const image = await screen.findByAltText("Test Dress");

    expect(image).toHaveAttribute("src", "blob:shared-product-101");
    expect(container.querySelector('img[src*="token="]')).toBeNull();
    expect(container.querySelector('img[src*="/products/images/101"]')).toBeNull();

    unmount();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:shared-product-101");
  });

  it("uses OSS image URLs directly", () => {
    render(
      <ProductImage
        product={{
          ...localImageProduct,
          oss_image_urls: "https://cdn.example.test/product-101.jpg",
        }}
        size={80}
      />,
    );

    expect(mocks.getProductImageBlob).not.toHaveBeenCalled();
    expect(screen.getByAltText("Test Dress")).toHaveAttribute(
      "src",
      "https://cdn.example.test/product-101.jpg",
    );
  });
});
