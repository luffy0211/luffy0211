"use client";

import React, { useState, useRef, useCallback } from "react";
import Image from "next/image";

/**
 * Compute the visible image rectangle inside an `object-contain` container.
 * Returns { x, y, w, h } in container-local pixel coords.
 */
export function getContainedImageRect(
  containerW: number,
  containerH: number,
  imgNaturalW: number,
  imgNaturalH: number
): { x: number; y: number; w: number; h: number } {
  if (imgNaturalW <= 0 || imgNaturalH <= 0) {
    return { x: 0, y: 0, w: containerW, h: containerH };
  }
  const containerAR = containerW / containerH;
  const imageAR = imgNaturalW / imgNaturalH;

  let drawW: number, drawH: number;
  if (imageAR > containerAR) {
    drawW = containerW;
    drawH = containerW / imageAR;
  } else {
    drawH = containerH;
    drawW = containerH * imageAR;
  }
  return {
    x: (containerW - drawW) / 2,
    y: (containerH - drawH) / 2,
    w: drawW,
    h: drawH,
  };
}

export function DraggableTextPreview({
  imageUrl,
  texts,
  fontSize,
  posX,
  posY,
  onPositionChange,
}: {
  imageUrl: string;
  texts: string[];
  fontSize: number;
  posX: number;
  posY: number;
  onPositionChange: (x: number, y: number) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const isDragging = useRef(false);
  const dragOffset = useRef({ x: 0, y: 0 });
  const [naturalSize, setNaturalSize] = useState({ w: 1, h: 1 });

  const getContainerRect = () => containerRef.current?.getBoundingClientRect();

  /** Get the visible image rect relative to the container */
  const getImgRect = useCallback(() => {
    const rect = getContainerRect();
    if (!rect) return null;
    return getContainedImageRect(rect.width, rect.height, naturalSize.w, naturalSize.h);
  }, [naturalSize]);

  const handlePointerDown = useCallback(
    (e: React.PointerEvent) => {
      e.preventDefault();
      e.stopPropagation();
      isDragging.current = true;

      const cRect = getContainerRect();
      const imgRect = getImgRect();
      if (!cRect || !imgRect) return;

      const textX = imgRect.x + posX * imgRect.w;
      const textY = imgRect.y + posY * imgRect.h;
      const cursorX = e.clientX - cRect.left;
      const cursorY = e.clientY - cRect.top;
      dragOffset.current = { x: cursorX - textX, y: cursorY - textY };

      (e.target as HTMLElement).setPointerCapture(e.pointerId);
    },
    [posX, posY, getImgRect]
  );

  const handlePointerMove = useCallback(
    (e: React.PointerEvent) => {
      if (!isDragging.current) return;
      e.preventDefault();

      const cRect = getContainerRect();
      const imgRect = getImgRect();
      if (!cRect || !imgRect) return;

      const cursorX = e.clientX - cRect.left;
      const cursorY = e.clientY - cRect.top;

      let newX = (cursorX - dragOffset.current.x - imgRect.x) / imgRect.w;
      let newY = (cursorY - dragOffset.current.y - imgRect.y) / imgRect.h;

      newX = Math.max(0, Math.min(0.95, newX));
      newY = Math.max(0, Math.min(0.95, newY));

      onPositionChange(newX, newY);
    },
    [onPositionChange, getImgRect]
  );

  const handlePointerUp = useCallback(() => {
    isDragging.current = false;
  }, []);

  const imgRect_render = containerRef.current
    ? getContainedImageRect(
        containerRef.current.clientWidth,
        containerRef.current.clientHeight,
        naturalSize.w,
        naturalSize.h
      )
    : null;
  const visibleImgW = imgRect_render?.w ?? 300;
  const scale = visibleImgW / Math.max(1, naturalSize.w);
  const backendFontSize = fontSize > 0 ? fontSize : Math.max(36, naturalSize.w * 0.06);
  const displayFontPx = Math.max(8, backendFontSize * scale);
  const displayStrokeW = Math.max(0.5, Math.max(2, backendFontSize * 0.08) * scale);
  const displayShadowOff = Math.max(0.5, Math.max(2, Math.floor(backendFontSize / 20)) * scale);
  const displayLineHeight = 1.5;

  if (texts.length === 0) return null;

  const imgRect = containerRef.current
    ? getContainedImageRect(
        containerRef.current.clientWidth,
        containerRef.current.clientHeight,
        naturalSize.w,
        naturalSize.h
      )
    : null;

  const visualLeft = imgRect
    ? ((imgRect.x + posX * imgRect.w) / containerRef.current!.clientWidth) * 100
    : posX * 100;
  const visualTop = imgRect
    ? ((imgRect.y + posY * imgRect.h) / containerRef.current!.clientHeight) * 100
    : posY * 100;

  return (
    <div
      ref={containerRef}
      className="relative aspect-square rounded-lg overflow-hidden bg-slate-100 border-2 border-indigo-300 select-none"
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={imageUrl}
        alt=""
        className="hidden"
        onLoad={(e) => {
          const el = e.currentTarget;
          setNaturalSize({ w: el.naturalWidth, h: el.naturalHeight });
        }}
      />
      <Image
        src={imageUrl}
        alt="preview"
        fill
        className="object-contain pointer-events-none"
        unoptimized
      />

      <div
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        style={{
          position: "absolute",
          left: `${visualLeft}%`,
          top: `${visualTop}%`,
          cursor: "move",
          touchAction: "none",
          userSelect: "none",
          zIndex: 10,
        }}
      >
        <div
          className="rounded border border-dashed border-white/50"
          style={{
            fontSize: `${displayFontPx}px`,
            lineHeight: displayLineHeight,
          }}
        >
          {texts.map((t, i) => (
            <div
              key={i}
              className="whitespace-nowrap"
              style={{
                fontFamily: "'ZCOOL KuaiLe', cursive",
                color: "white",
                textShadow: `${displayShadowOff}px ${displayShadowOff}px ${displayShadowOff * 1.5}px rgba(0,0,0,0.47)`,
                WebkitTextStroke: `${displayStrokeW}px rgba(0,0,0,0.8)`,
                paintOrder: "stroke fill",
              }}
            >
              {t}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
