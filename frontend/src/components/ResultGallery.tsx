"use client";

import React, { useState, useRef, useCallback, useEffect } from "react";
import Image from "next/image";
import { useAppStore } from "@/lib/store";
import { toast } from "@/lib/toast";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogTitle,
} from "@/components/ui/dialog";
import { downloadZip, overlayText, regenerateHero, getFullUrl, applyTemplate, getApiBase } from "@/lib/api";
import {
  Download,
  PackageOpen,
  ChevronLeft,
  ChevronRight,
  X,
  ZoomIn,
  Type,
  Loader2,
  RefreshCw,
  Undo2,
} from "lucide-react";
import type { SkuCategory } from "@/types";

const categoryLabels: Record<SkuCategory, string> = {
  tops: "上装",
  bottoms: "下装",
  suits: "套装",
  homewear: "家居服",
  dresses: "裙子",
};

const suggestedTexts: Record<SkuCategory, string[]> = {
  tops: ["春季新款", "舒适透气", "百搭时尚", "亲肤柔软", "潮流童装"],
  bottoms: ["舒适百搭", "弹力面料", "时尚休闲", "春季新款", "亲肤柔软"],
  suits: ["套装上新", "时尚穿搭", "春季新款", "舒适百搭", "精致童装"],
  homewear: ["柔软亲肤", "舒适家居", "A类面料", "春季新款", "甜美可爱"],
  dresses: ["甜美公主", "春季新款", "仙女裙", "时尚百搭", "舒适透气"],
};

function downloadSingleImage(url: string, filename: string) {
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.target = "_blank";
  a.click();
}

interface ImageItem {
  url: string;
  label: string;
}

/* ──────────────── Draggable Text Preview ──────────────── */

/**
 * Compute the visible image rectangle inside an `object-contain` container.
 * Returns { x, y, w, h } in container-local pixel coords.
 */
function getContainedImageRect(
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
    // image is wider → full width, letterbox top/bottom
    drawW = containerW;
    drawH = containerW / imageAR;
  } else {
    // image is taller → full height, pillarbox left/right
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

function DraggableTextPreview({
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

      // Text position in container pixels (relative to visible image area)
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

      // Convert to image-local ratio (0~1 within the actual image)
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

  // ── Match backend font size proportionally ──
  // Backend: font_size = max(36, imageWidth * 0.06), rendered on the actual image.
  // Backend: stroke_width = max(2, int(font_size * 0.08))
  // Backend: shadow_offset = max(2, font_size // 20)
  // Backend: line_height = int(font_size * 1.5)
  // Preview: scale all of these proportionally to the visible image area.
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

  // Compute the visual position of the text block within the container
  const imgRect = containerRef.current
    ? getContainedImageRect(
        containerRef.current.clientWidth,
        containerRef.current.clientHeight,
        naturalSize.w,
        naturalSize.h
      )
    : null;

  // Text position in % relative to the CONTAINER (not the image)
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
      {/* Hidden img element to read natural dimensions */}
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

      {/* Draggable text block — positioned relative to visible image area */}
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

/* ──────────────── Single Image Text Editor Dialog ──────────────── */

interface TextTemplate {
  id: string;
  url: string;
  preview: string;
}

function TextEditorDialog({
  open,
  onOpenChange,
  imageUrl,
  imageIndex,
  category,
  onApply,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  imageUrl: string;
  imageIndex: number;
  category: SkuCategory;
  onApply: (index: number, newUrl: string) => void;
}) {
  const [templates, setTemplates] = useState<TextTemplate[]>([]);
  const [selectedTemplate, setSelectedTemplate] = useState<string | null>(null);
  const [isApplying, setIsApplying] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [userText, setUserText] = useState('');
  const [generatedTemplateUrl, setGeneratedTemplateUrl] = useState<string | null>(null);
  const [position, setPosition] = useState({ x: 0.5, y: 0.15 }); // center x, near top y
  const [scale, setScale] = useState(0.4);
  const [isDragging, setIsDragging] = useState(false);

  // Load templates when dialog opens
  useEffect(() => {
    if (open && templates.length === 0) {
      fetch(`${getApiBase()}/api/text-template/list`)
        .then(res => res.json())
        .then(data => setTemplates(data.templates || []))
        .catch(err => console.error('Failed to load templates:', err));
    }
  }, [open, templates.length]);

  const handleGenerateText = async () => {
    if (!selectedTemplate || !userText.trim() || isGenerating) {
      toast.error('请选择模板并输入文字');
      return;
    }

    setIsGenerating(true);
    try {
      const res = await fetch(`${getApiBase()}/api/text-template/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          template_id: selectedTemplate,
          text_lines: userText.split('\n').filter(line => line.trim()),
        }),
      });

      const data = await res.json();
      console.log('Generate response:', data); // 调试信息

      if (data.id) {
        // 添加时间戳防止缓存
        const fullUrl = `${getApiBase()}${data.url}?t=${Date.now()}`;
        console.log('Generated template URL:', fullUrl); // 调试信息
        setGeneratedTemplateUrl(fullUrl);
      } else {
        toast.error(`生成失败: ${data.error || '未知错误'}`);
      }
    } catch (err) {
      console.error('Generate error:', err); // 调试信息
      toast.error(`生成失败: ${err}`);
    } finally {
      setIsGenerating(false);
    }
  };

  const handleApplyTemplate = async () => {
    if (isApplying) return;

    // Use generated template if available, otherwise use selected template
    const templateUrl = generatedTemplateUrl ||
      (selectedTemplate ? `${getApiBase()}${templates.find(t => t.id === selectedTemplate)?.url}` : null);

    if (!templateUrl) {
      toast.error('请先选择模板或生成文字');
      return;
    }

    setIsApplying(true);
    try {
      const mainImageUrl = imageUrl.startsWith('http') ? imageUrl : `${getApiBase()}${imageUrl}`;

      const result = await applyTemplate({
        main_image_url: mainImageUrl,
        template_url: templateUrl,
        position_x: position.x,
        position_y: position.y,
        scale: scale,
      });

      if (result.success && result.url) {
        const fullUrl = getFullUrl(result.url);
        onApply(imageIndex, fullUrl);
        onOpenChange(false);
      } else {
        toast.error(`应用失败: ${result.error || '未知错误'}`);
      }
    } catch (err) {
      console.error("Template apply failed:", err);
      toast.error(`应用失败: ${err}`);
    } finally {
      setIsApplying(false);
    }
  };

  const handlePreviewMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    if (e.target === e.currentTarget || (e.target as HTMLElement).tagName === 'IMG') {
      const rect = e.currentTarget.getBoundingClientRect();
      const x = (e.clientX - rect.left) / rect.width;
      const y = (e.clientY - rect.top) / rect.height;
      setPosition({ x: Math.max(0, Math.min(1, x)), y: Math.max(0, Math.min(1, y)) });
      setIsDragging(true);
    }
  };

  const handlePreviewMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (isDragging) {
      const rect = e.currentTarget.getBoundingClientRect();
      const x = (e.clientX - rect.left) / rect.width;
      const y = (e.clientY - rect.top) / rect.height;
      setPosition({ x: Math.max(0, Math.min(1, x)), y: Math.max(0, Math.min(1, y)) });
    }
  };

  const handlePreviewMouseUp = () => {
    setIsDragging(false);
  };

  // Calculate template display size to match backend logic
  // Backend: template_w = main_w * scale
  // Preview: we need to calculate the actual pixel size
  const previewContainerRef = useRef<HTMLDivElement>(null);
  const [previewImageSize, setPreviewImageSize] = useState({ w: 1, h: 1 });

  useEffect(() => {
    if (!imageUrl) return;
    const img = document.createElement('img');
    img.onload = () => {
      setPreviewImageSize({ w: img.naturalWidth, h: img.naturalHeight });
    };
    img.src = imageUrl;
  }, [imageUrl]);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl p-4 max-h-[90vh] overflow-y-auto" showCloseButton={false}>
        <DialogTitle className="text-sm font-semibold text-slate-700 mb-2">
          主图 {imageIndex + 1} - 选择文字模板
        </DialogTitle>

        {/* Close */}
        <button
          onClick={() => onOpenChange(false)}
          className="absolute top-3 right-3 text-slate-400 hover:text-slate-600"
        >
          <X className="w-5 h-5" />
        </button>

        <div className="space-y-3">
          {/* Template selection */}
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-2">
              1. 选择模板 ({templates.length} 个可用)
            </label>
            <div className="grid grid-cols-5 gap-3 max-h-96 overflow-y-auto border rounded p-3 bg-slate-50">
              {templates.map(template => (
                <div
                  key={template.id}
                  onClick={() => setSelectedTemplate(template.id)}
                  className={`cursor-pointer border-2 rounded overflow-hidden transition-all ${
                    selectedTemplate === template.id
                      ? 'border-indigo-500 ring-2 ring-indigo-200 shadow-lg'
                      : 'border-slate-200 hover:border-slate-400 hover:shadow'
                  }`}
                >
                  <img
                    src={`${getApiBase()}${template.preview}`}
                    alt={template.id}
                    className="w-full h-24 object-cover bg-white"
                  />
                </div>
              ))}
            </div>
          </div>

          {/* Text input and generate */}
          {selectedTemplate && (
            <div className="space-y-2">
              <label className="block text-xs font-medium text-slate-600">
                2. 输入文字内容（可选，留空则使用原模板）
              </label>
              <textarea
                value={userText}
                onChange={(e) => setUserText(e.target.value)}
                placeholder="输入文字内容，每行一段文字&#10;例如：&#10;新品上市&#10;限时优惠"
                className="w-full h-20 px-3 py-2 text-sm border rounded resize-none focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
              <button
                onClick={handleGenerateText}
                disabled={isGenerating || !userText.trim()}
                className="w-full flex items-center justify-center gap-2 py-2 rounded-md text-sm font-medium text-white bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                {isGenerating ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    生成中（约15-20秒）...
                  </>
                ) : (
                  <>
                    <Type className="w-4 h-4" />
                    生成文字图片
                  </>
                )}
              </button>
              {generatedTemplateUrl && (
                <div className="text-xs text-green-600 bg-green-50 px-3 py-2 rounded border border-green-200">
                  ✓ 文字图片已生成，可以预览和应用
                </div>
              )}
            </div>
          )}

          {/* Preview */}
          {selectedTemplate && (
            <div className="space-y-2">
              <label className="block text-xs font-medium text-slate-600">
                3. 预览效果（点击或拖动调整位置）
              </label>
              <div
                ref={previewContainerRef}
                className="relative border rounded overflow-hidden bg-slate-100 cursor-crosshair"
                style={{ height: '400px' }}
                onMouseDown={handlePreviewMouseDown}
                onMouseMove={handlePreviewMouseMove}
                onMouseUp={handlePreviewMouseUp}
                onMouseLeave={handlePreviewMouseUp}
              >
                <img
                  src={imageUrl}
                  alt="Main"
                  className="absolute inset-0 w-full h-full object-contain pointer-events-none"
                  onLoad={(e) => {
                    const img = e.currentTarget;
                    setPreviewImageSize({ w: img.naturalWidth, h: img.naturalHeight });
                  }}
                />
                {/* Template overlay - positioned to match backend logic exactly */}
                {previewContainerRef.current && previewImageSize.w > 0 && (
                  (() => {
                    // Calculate the actual displayed size of the main image (object-contain)
                    const containerW = previewContainerRef.current.clientWidth;
                    const containerH = previewContainerRef.current.clientHeight;
                    const imageAspect = previewImageSize.w / previewImageSize.h;
                    const containerAspect = containerW / containerH;
                    
                    let displayedImageW: number;
                    let displayedImageH: number;
                    let offsetX: number;
                    let offsetY: number;
                    
                    if (imageAspect > containerAspect) {
                      // Image is wider - fits to width
                      displayedImageW = containerW;
                      displayedImageH = containerW / imageAspect;
                      offsetX = 0;
                      offsetY = (containerH - displayedImageH) / 2;
                    } else {
                      // Image is taller - fits to height
                      displayedImageH = containerH;
                      displayedImageW = containerH * imageAspect;
                      offsetX = (containerW - displayedImageW) / 2;
                      offsetY = 0;
                    }
                    
                    // Backend logic: template_w = main_image_w * scale
                    const templateDisplayW = displayedImageW * scale;
                    
                    return (
                      <div
                        className="absolute pointer-events-none"
                        style={{
                          left: `${offsetX + position.x * displayedImageW}px`,
                          top: `${offsetY + position.y * displayedImageH}px`,
                          transform: 'translate(-50%, -50%)',
                          width: `${templateDisplayW}px`,
                        }}
                      >
                        <img
                          src={generatedTemplateUrl || `${getApiBase()}${templates.find(t => t.id === selectedTemplate)?.url}`}
                          alt="Template overlay"
                          style={{
                            width: '100%',
                            height: 'auto',
                            display: 'block',
                          }}
                          onError={(e) => {
                            console.error('Template image failed to load:', e.currentTarget.src);
                            e.currentTarget.style.border = '2px solid red';
                          }}
                        />
                      </div>
                    );
                  })()
                )}
              </div>

              {/* Scale control */}
              <div className="flex items-center gap-2">
                <label className="text-xs font-medium text-slate-600 whitespace-nowrap">大小:</label>
                <input
                  type="range"
                  min="0.2"
                  max="0.8"
                  step="0.05"
                  value={scale}
                  onChange={(e) => setScale(parseFloat(e.target.value))}
                  className="flex-1"
                />
                <span className="text-xs text-slate-500 w-12">{Math.round(scale * 100)}%</span>
              </div>
            </div>
          )}

          {/* Apply button */}
          <Button
            size="sm"
            onClick={handleApplyTemplate}
            disabled={!selectedTemplate || isApplying}
            className="w-full gap-1.5 bg-gradient-to-r from-indigo-500 to-purple-500 hover:from-indigo-600 hover:to-purple-600 text-white"
          >
            {isApplying ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                应用中...
              </>
            ) : (
              <>
                <Type className="w-3.5 h-3.5" />
                应用到主图
              </>
            )}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/* ──────────────── Main Component ──────────────── */

export function ResultGallery() {
  const batchResult = useAppStore((s) => s.batchResult);
  const setBatchResult = useAppStore((s) => s.setBatchResult);
  const selectedCategory = useAppStore((s) => s.selectedCategory);

  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewIndex, setPreviewIndex] = useState(0);

  // Per-image text editor
  const [textEditorOpen, setTextEditorOpen] = useState(false);
  const [textEditorIndex, setTextEditorIndex] = useState(0);

  // Per-image regeneration
  const [regeneratingIndex, setRegeneratingIndex] = useState<number | null>(null);

  if (!batchResult) return null;

  // Build flat list for navigation
  const allItems: ImageItem[] = [
    ...batchResult.mainImages.map((url, i) => ({
      url,
      label: `主图 ${i + 1}`,
    })),
    ...(batchResult.whiteBg
      ? [{ url: batchResult.whiteBg, label: "白底图" }]
      : []),
    ...batchResult.skuImages.map((url, i) => ({
      url,
      label: `SKU ${i + 1}`,
    })),
  ];

  const allUrls = allItems.map((item) => item.url);
  const allLabels = allItems.map((item) => item.label);

  const handleDownloadAll = async () => {
    if (allUrls.length === 0) return;
    try {
      const blob = await downloadZip(allUrls, allLabels);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `sku-images-${batchResult.batchId}.zip`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error("Download failed:", err);
    }
  };

  const openPreview = (flatIndex: number) => {
    setPreviewIndex(flatIndex);
    setPreviewOpen(true);
  };

  const prevImage = () => {
    setPreviewIndex((i) => (i > 0 ? i - 1 : allItems.length - 1));
  };
  const nextImage = () => {
    setPreviewIndex((i) => (i < allItems.length - 1 ? i + 1 : 0));
  };

  const mainOffset = 0;
  const whiteOffset = batchResult.mainImages.length;
  const skuOffset = whiteOffset + (batchResult.whiteBg ? 1 : 0);

  const openTextEditor = (mainIndex: number) => {
    setTextEditorIndex(mainIndex);
    setTextEditorOpen(true);
  };

  const handleTextApply = (index: number, newUrl: string) => {
    // Save original image before first text overlay (for undo)
    const originals = batchResult.originalMainImages
      ? [...batchResult.originalMainImages]
      : [...batchResult.mainImages];
    const newMainImages = [...batchResult.mainImages];
    newMainImages[index] = newUrl;
    setBatchResult({
      ...batchResult,
      mainImages: newMainImages,
      originalMainImages: originals,
    });
  };

  const handleUndoText = (index: number) => {
    if (!batchResult.originalMainImages) return;
    const original = batchResult.originalMainImages[index];
    if (!original || original === batchResult.mainImages[index]) return;
    const newMainImages = [...batchResult.mainImages];
    newMainImages[index] = original;
    setBatchResult({
      ...batchResult,
      mainImages: newMainImages,
    });
  };

  /** Check if a main image at this index has been text-overlaid */
  const hasTextOverlay = (index: number): boolean => {
    if (!batchResult.originalMainImages) return false;
    return batchResult.originalMainImages[index] !== batchResult.mainImages[index];
  };

  const handleRegenerate = async (index: number) => {
    if (!batchResult.heroContext || regeneratingIndex !== null) return;
    setRegeneratingIndex(index);
    try {
      const result = await regenerateHero({
        scene_image_urls: batchResult.heroContext.sceneImageUrls,
        model_image_url: batchResult.heroContext.modelImageUrl,
        clothing_desc: batchResult.heroContext.clothingDesc,
        index,
      });
      const newUrl = getFullUrl(result.url);
      const newMainImages = [...batchResult.mainImages];
      newMainImages[index] = newUrl;
      // Also update original so the undo target is the new regenerated image
      const originals = batchResult.originalMainImages
        ? [...batchResult.originalMainImages]
        : [...batchResult.mainImages];
      originals[index] = newUrl;
      setBatchResult({
        ...batchResult,
        mainImages: newMainImages,
        originalMainImages: originals,
      });
    } catch (err) {
      console.error("Regenerate failed:", err);
    } finally {
      setRegeneratingIndex(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-slate-700">
          生成结果 ({allItems.length} 张)
        </h3>
        <Button
          size="sm"
          variant="outline"
          onClick={handleDownloadAll}
          className="gap-1.5"
        >
          <PackageOpen className="w-4 h-4" />
          打包下载 ZIP
        </Button>
      </div>

      {/* Main images */}
      {batchResult.mainImages.length > 0 && (
        <Card className="shadow-sm">
          <CardContent className="p-4">
            <p className="text-sm font-medium text-slate-700 mb-3">
              主图 ({batchResult.mainImages.length} 张)
            </p>
            <div className="grid grid-cols-2 gap-4">
              {batchResult.mainImages.map((url, i) => (
                <div key={`main-${i}`} className="space-y-1.5">
                  <ImageCard
                    url={url}
                    label={`主图 ${i + 1}`}
                    onPreview={() => openPreview(mainOffset + i)}
                    onDownload={() =>
                      downloadSingleImage(url, `main_${i + 1}.jpg`)
                    }
                    isLoading={regeneratingIndex === i}
                  />
                  <div className="flex gap-1">
                    <button
                      onClick={() => openTextEditor(i)}
                      disabled={regeneratingIndex !== null}
                      className="flex-1 flex items-center justify-center gap-1 py-1 rounded-md text-[11px] text-indigo-600 bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 transition-colors disabled:opacity-50"
                    >
                      <Type className="w-3 h-3" />
                      添加文案
                    </button>
                    {hasTextOverlay(i) && (
                      <button
                        onClick={() => handleUndoText(i)}
                        disabled={regeneratingIndex !== null}
                        className="flex items-center justify-center gap-1 px-2 py-1 rounded-md text-[11px] text-rose-600 bg-rose-50 hover:bg-rose-100 border border-rose-200 transition-colors disabled:opacity-50"
                      >
                        <Undo2 className="w-3 h-3" />
                        撤销文案
                      </button>
                    )}
                    {batchResult.heroContext && (
                      <button
                        onClick={() => handleRegenerate(i)}
                        disabled={regeneratingIndex !== null}
                        className="flex items-center justify-center gap-1 px-2 py-1 rounded-md text-[11px] text-amber-600 bg-amber-50 hover:bg-amber-100 border border-amber-200 transition-colors disabled:opacity-50"
                      >
                        {regeneratingIndex === i ? (
                          <Loader2 className="w-3 h-3 animate-spin" />
                        ) : (
                          <RefreshCw className="w-3 h-3" />
                        )}
                        {regeneratingIndex === i ? "重生中" : "重新生成"}
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* White background */}
      {batchResult.whiteBg && (
        <Card className="shadow-sm">
          <CardContent className="p-4">
            <p className="text-sm font-medium text-slate-700 mb-3">白底图</p>
            <div className="max-w-[200px]">
              <ImageCard
                url={batchResult.whiteBg}
                label="白底图"
                onPreview={() => openPreview(whiteOffset)}
                onDownload={() =>
                  downloadSingleImage(batchResult.whiteBg!, "white_bg.jpg")
                }
              />
            </div>
          </CardContent>
        </Card>
      )}

      {/* SKU images */}
      {batchResult.skuImages.length > 0 && (
        <Card className="shadow-sm">
          <CardContent className="p-4">
            <p className="text-sm font-medium text-slate-700 mb-3">
              SKU 展示图 ({batchResult.skuImages.length} 张)
            </p>
            <div className="grid grid-cols-3 sm:grid-cols-5 gap-3">
              {batchResult.skuImages.map((url, i) => (
                <ImageCard
                  key={`sku-${i}`}
                  url={url}
                  label={`SKU ${i + 1}`}
                  onPreview={() => openPreview(skuOffset + i)}
                  onDownload={() =>
                    downloadSingleImage(url, `sku_${i + 1}.jpg`)
                  }
                />
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Preview Dialog */}
      <Dialog open={previewOpen} onOpenChange={setPreviewOpen}>
        <DialogContent
          className="sm:max-w-3xl p-0 overflow-hidden bg-black/95"
          showCloseButton={false}
        >
          <DialogTitle className="sr-only">
            {allItems[previewIndex]?.label ?? "图片预览"}
          </DialogTitle>
          <button
            onClick={() => setPreviewOpen(false)}
            className="absolute top-3 right-3 z-10 text-white/70 hover:text-white transition-colors"
          >
            <X className="w-6 h-6" />
          </button>

          <div className="relative aspect-square">
            {allItems[previewIndex] && (
              <Image
                src={allItems[previewIndex].url}
                alt={allItems[previewIndex].label}
                fill
                className="object-contain"
                unoptimized
              />
            )}
          </div>

          <div className="absolute inset-y-0 left-0 flex items-center">
            <button
              onClick={prevImage}
              className="ml-2 p-2 rounded-full bg-black/50 text-white/80 hover:text-white hover:bg-black/70 transition-colors"
            >
              <ChevronLeft className="w-5 h-5" />
            </button>
          </div>
          <div className="absolute inset-y-0 right-0 flex items-center">
            <button
              onClick={nextImage}
              className="mr-2 p-2 rounded-full bg-black/50 text-white/80 hover:text-white hover:bg-black/70 transition-colors"
            >
              <ChevronRight className="w-5 h-5" />
            </button>
          </div>

          <div className="absolute bottom-3 inset-x-0 text-center">
            <span className="text-sm text-white/80 bg-black/50 px-3 py-1 rounded-full">
              {allItems[previewIndex]?.label} ({previewIndex + 1}/
              {allItems.length})
            </span>
          </div>
        </DialogContent>
      </Dialog>

      {/* Per-image text editor dialog — key forces remount to reset state */}
      {batchResult.mainImages[textEditorIndex] && (
        <TextEditorDialog
          key={`text-editor-${textEditorIndex}-${textEditorOpen}`}
          open={textEditorOpen}
          onOpenChange={setTextEditorOpen}
          imageUrl={batchResult.mainImages[textEditorIndex]}
          imageIndex={textEditorIndex}
          category={selectedCategory}
          onApply={handleTextApply}
        />
      )}
    </div>
  );
}

function ImageCard({
  url,
  label,
  onPreview,
  onDownload,
  isLoading,
}: {
  url: string;
  label: string;
  onPreview: () => void;
  onDownload: () => void;
  isLoading?: boolean;
}) {
  return (
    <div className="group space-y-1.5">
      <div className="aspect-square relative rounded-lg overflow-hidden bg-slate-100 border border-slate-200 shadow-sm">
        <Image
          src={url}
          alt={label}
          fill
          className={`object-contain transition-opacity ${isLoading ? "opacity-30" : ""}`}
          unoptimized
        />
        {isLoading && (
          <div className="absolute inset-0 flex items-center justify-center">
            <Loader2 className="w-8 h-8 text-amber-500 animate-spin" />
          </div>
        )}
        {!isLoading && (
          <div className="absolute inset-0 bg-black/0 group-hover:bg-black/30 transition-colors flex items-center justify-center gap-2 opacity-0 group-hover:opacity-100">
            <button
              onClick={onPreview}
              className="p-2 rounded-full bg-white/90 text-slate-700 hover:bg-white transition-colors shadow"
            >
              <ZoomIn className="w-4 h-4" />
            </button>
            <button
              onClick={onDownload}
              className="p-2 rounded-full bg-white/90 text-slate-700 hover:bg-white transition-colors shadow"
            >
              <Download className="w-4 h-4" />
            </button>
          </div>
        )}
      </div>
      <p className="text-xs text-slate-500 text-center">{label}</p>
    </div>
  );
}
