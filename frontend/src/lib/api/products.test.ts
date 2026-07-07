import { beforeEach, describe, expect, it, vi } from "vitest";
import { TOKEN_KEY } from "@/lib/constants";
import { getProductImageBlob } from "./products";

describe("product image API", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    localStorage.clear();
    fetchMock.mockResolvedValue(
      new Response(new Blob(["image"], { type: "image/jpeg" }), {
        status: 200,
        headers: { "Content-Type": "image/jpeg" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
  });

  it("fetches product images with the bearer token header instead of a query token", async () => {
    localStorage.setItem(TOKEN_KEY, "access-token");

    const blob = await getProductImageBlob(101);

    expect(blob.type).toBe("image/jpeg");
    expect(fetchMock).toHaveBeenCalledTimes(1);

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain("/api/jvlang/products/images/101");
    expect(url).not.toContain("token=");
    expect(init.headers).toMatchObject({
      Authorization: "Bearer access-token",
    });
  });
});
