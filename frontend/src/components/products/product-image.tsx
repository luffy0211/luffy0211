"use client";

import { useState } from "react";
import Image from "next/image";
import { Image as ImageIcon } from "lucide-react";
import type { Product } from "@/lib/types";
import { productImageUrl } from "@/lib/api/images";
import { cn } from "@/lib/utils";

export function ProductImage({
  product,
  size,
  className,
}: {
  product: Product;
  size?: number;
  className?: string;
}) {
  const [errored, setErrored] = useState(false);
  const canUseLocalProxy =
    typeof window !== "undefined" &&
    (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1");
  const ossUrl = (product.oss_image_urls || "").split(";").find((url) => url.trim())?.trim() || "";
  const url = ossUrl || (canUseLocalProxy ? productImageUrl(product.id) : "");

  const fixedStyle = size != null ? { width: size, height: size } : undefined;

  if (errored || !url) {
    return (
      <div
        className={cn(
          "flex items-center justify-center rounded-md bg-secondary text-slate-400 border border-border",
          !size ? "aspect-square w-full" : "",
          className,
        )}
        style={fixedStyle}
      >
        <ImageIcon className="h-3.5 w-3.5" />
      </div>
    );
  }

  return (
    <div
      className={cn("relative overflow-hidden rounded-md border border-border bg-secondary", className)}
      style={fixedStyle}
    >
      <Image
        src={url}
        alt={product.title || ""}
        fill={size == null}
        width={size != null ? size : undefined}
        height={size != null ? size : undefined}
        className="h-full w-full object-cover"
        onError={() => setErrored(true)}
        unoptimized
      />
    </div>
  );
}
