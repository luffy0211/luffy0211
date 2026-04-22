"use client";

import React, { useState, useEffect, useRef } from "react";
import { toast } from "@/lib/toast";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogTitle,
} from "@/components/ui/dialog";
import { applyTemplate, getFullUrl, getApiBase } from "@/lib/api";
import { X, Type, Loader2 } from "lucide-react";
import type { SkuCategory } from "@/types";

interface TextTemplate {
  id: string;
  url: string;
  preview: string;
}

export function TextEditorDialog({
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
  const [position, setPosition] = useState({ x: 0.5, y: 0.15 });
  const [scale, setScale] = useState(0.4);
  const [isDragging, setIsDragging] = useState(false);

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
      console.log('Generate response:', data);

      if (data.id) {
        const fullUrl = `${getApiBase()}${data.url}?t=${Date.now()}`;
        console.log('Generated template URL:', fullUrl);
        setGeneratedTemplateUrl(fullUrl);
      } else {
        toast.error(`生成失败: ${data.error || '未知错误'}`);
      }
    } catch (err) {
      console.error('Generate error:', err);
      toast.error(`生成失败: ${err}`);
    } finally {
      setIsGenerating(false);
    }
  };

  const handleApplyTemplate = async () => {
    if (isApplying) return;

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
                {previewContainerRef.current && previewImageSize.w > 0 && (
                  (() => {
                    const containerW = previewContainerRef.current.clientWidth;
                    const containerH = previewContainerRef.current.clientHeight;
                    const imageAspect = previewImageSize.w / previewImageSize.h;
                    const containerAspect = containerW / containerH;

                    let displayedImageW: number;
                    let displayedImageH: number;
                    let offsetX: number;
                    let offsetY: number;

                    if (imageAspect > containerAspect) {
                      displayedImageW = containerW;
                      displayedImageH = containerW / imageAspect;
                      offsetX = 0;
                      offsetY = (containerH - displayedImageH) / 2;
                    } else {
                      displayedImageH = containerH;
                      displayedImageW = containerH * imageAspect;
                      offsetX = (containerW - displayedImageW) / 2;
                      offsetY = 0;
                    }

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
