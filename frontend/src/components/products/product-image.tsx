"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import { Image as ImageIcon } from "lucide-react";
import type { Product } from "@/lib/types";
import { getProductImageBlob } from "@/lib/api/products";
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
  const productId = product.id;
  const ossUrl = (product.oss_image_urls || "").split(";").find((url) => url.trim())?.trim() || "";
  const imageKey = `${productId}:${product.main_images || ""}:${ossUrl}`;
  const [blobState, setBlobState] = useState<{
    key: string;
    src: string;
    failed: boolean;
  }>({ key: "", src: "", failed: false });

  useEffect(() => {
    if (ossUrl || !product.main_images) {
      return;
    }

    let cancelled = false;
    let objectUrl = "";

    getProductImageBlob(productId)
      .then((blob) => {
        objectUrl = URL.createObjectURL(blob);
        if (cancelled) {
          URL.revokeObjectURL(objectUrl);
          return;
        }
        setBlobState({ key: imageKey, src: objectUrl, failed: false });
      })
      .catch(() => {
        if (!cancelled) {
          setBlobState({ key: imageKey, src: "", failed: true });
        }
      });

    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [imageKey, ossUrl, product.main_images, productId]);

  const localSrc = blobState.key === imageKey ? blobState.src : "";
  const url = ossUrl || localSrc;
  const failed = blobState.key === imageKey && blobState.failed;

  const fixedStyle = size != null ? { width: size, height: size } : undefined;

  if (failed || !url) {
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
      className={cn(
        "relative overflow-hidden rounded-md border border-border bg-secondary",
        !size ? "aspect-square w-full" : "",
        className,
      )}
      style={fixedStyle}
    >
      {ossUrl ? (
        <Image
          src={url}
          alt={product.title || ""}
          fill={size == null}
          width={size != null ? size : undefined}
          height={size != null ? size : undefined}
          className="h-full w-full object-cover"
          onError={() => setBlobState({ key: imageKey, src: "", failed: true })}
          unoptimized
        />
      ) : (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={url}
          alt={product.title || ""}
          className="h-full w-full object-cover"
          onError={() => setBlobState({ key: imageKey, src: "", failed: true })}
        />
      )}
    </div>
  );
}
