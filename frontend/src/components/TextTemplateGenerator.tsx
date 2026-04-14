"use client";

import React, { useState, useEffect, useRef } from 'react';
import { Loader2, Type, Trash2, Grid3x3, ImagePlus } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import {
  Dialog,
  DialogContent,
  DialogTitle,
} from '@/components/ui/dialog';
import { useAppStore } from '@/lib/store';
import { toast } from '@/lib/toast';
import { applyTemplate, getApiBase, getFullUrl } from '@/lib/api';

interface TextTemplate {
  id: string;
  url: string;
  preview: string;
}

interface GeneratedText {
  id: string;
  url: string;
  text: string;
  timestamp: number;
}

export function TextTemplateGenerator() {
  const [templates, setTemplates] = useState<TextTemplate[]>([]);
  const [selectedTemplate, setSelectedTemplate] = useState<string | null>(null);
  const [userText, setUserText] = useState('');
  const [isGenerating, setIsGenerating] = useState(false);
  const [generatedTexts, setGeneratedTexts] = useState<GeneratedText[]>([]);
  const [templateDialogOpen, setTemplateDialogOpen] = useState(false);
  const [applyDialogOpen, setApplyDialogOpen] = useState(false);
  const [selectedTextForApply, setSelectedTextForApply] = useState<GeneratedText | null>(null);
  const [selectedMainImageIndex, setSelectedMainImageIndex] = useState<number | null>(null);
  const [isApplying, setIsApplying] = useState(false);
  const [previewPosition, setPreviewPosition] = useState({ x: 0.5, y: 0.15 });
  const [previewScale, setPreviewScale] = useState(0.4);
  const [isDragging, setIsDragging] = useState(false);
  const [previewImageSize, setPreviewImageSize] = useState({ w: 1, h: 1 });
  const previewContainerRef = useRef<HTMLDivElement>(null);

  const batchResult = useAppStore((s) => s.batchResult);
  const setBatchResult = useAppStore((s) => s.setBatchResult);

  // 加载模板列表
  useEffect(() => {
    fetch(`${getApiBase()}/api/text-template/list`)
      .then(res => res.json())
      .then(data => setTemplates(data.templates || []))
      .catch(err => console.error('Failed to load templates:', err));
  }, []);

  // 生成文字图片
  const handleGenerate = async () => {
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
      if (data.id) {
        const fullUrl = `${getApiBase()}${data.url}?t=${Date.now()}`;
        const newText: GeneratedText = {
          id: data.id,
          url: fullUrl,
          text: userText,
          timestamp: Date.now(),
        };
        setGeneratedTexts(prev => [newText, ...prev]);
        setUserText(''); // 清空输入框
      } else {
        toast.error(`生成失败: ${data.error || '未知错误'}`);
      }
    } catch (err) {
      toast.error(`生成失败: ${err}`);
    } finally {
      setIsGenerating(false);
    }
  };

  // 删除已生成的文字
  const handleDelete = (id: string) => {
    setGeneratedTexts(prev => prev.filter(t => t.id !== id));
  };

  // 打开应用对话框
  const handleOpenApplyDialog = (text: GeneratedText) => {
    if (!batchResult || batchResult.mainImages.length === 0) {
      toast.error('请先生成主图');
      return;
    }
    setSelectedTextForApply(text);
    setSelectedMainImageIndex(null);
    setPreviewPosition({ x: 0.5, y: 0.15 });
    setPreviewScale(0.4);
    setApplyDialogOpen(true);
  };

  // 选择主图进入预览模式
  const handleSelectMainImage = (imageIndex: number) => {
    setSelectedMainImageIndex(imageIndex);
  };

  // 应用文案到指定主图
  const handleApplyToMainImage = async () => {
    if (!selectedTextForApply || !batchResult || selectedMainImageIndex === null) return;

    setIsApplying(true);
    try {
      const mainImageUrl = batchResult.mainImages[selectedMainImageIndex];
      const fullMainImageUrl = mainImageUrl.startsWith('http') 
        ? mainImageUrl 
        : getFullUrl(mainImageUrl);

      const result = await applyTemplate({
        main_image_url: fullMainImageUrl,
        template_url: selectedTextForApply.url,
        position_x: previewPosition.x,
        position_y: previewPosition.y,
        scale: previewScale,
      });

      if (result.success && result.url) {
        const fullUrl = result.url.startsWith('http') 
          ? result.url 
          : getFullUrl(result.url);
        
        const newMainImages = [...batchResult.mainImages];
        newMainImages[selectedMainImageIndex] = fullUrl;
        
        setBatchResult({
          ...batchResult,
          mainImages: newMainImages,
        });

        toast.success(`文案已应用到主图 ${selectedMainImageIndex + 1}`);
        setApplyDialogOpen(false);
        setSelectedMainImageIndex(null);
      } else {
        toast.error(`应用失败: ${result.error || '未知错误'}`);
      }
    } catch (err) {
      toast.error(`应用失败: ${err}`);
    } finally {
      setIsApplying(false);
    }
  };

  // 预览区域的鼠标事件
  const handlePreviewMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    if (e.target === e.currentTarget || (e.target as HTMLElement).tagName === 'IMG') {
      const rect = e.currentTarget.getBoundingClientRect();
      const x = (e.clientX - rect.left) / rect.width;
      const y = (e.clientY - rect.top) / rect.height;
      setPreviewPosition({ x: Math.max(0, Math.min(1, x)), y: Math.max(0, Math.min(1, y)) });
      setIsDragging(true);
    }
  };

  const handlePreviewMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (isDragging) {
      const rect = e.currentTarget.getBoundingClientRect();
      const x = (e.clientX - rect.left) / rect.width;
      const y = (e.clientY - rect.top) / rect.height;
      setPreviewPosition({ x: Math.max(0, Math.min(1, x)), y: Math.max(0, Math.min(1, y)) });
    }
  };

  const handlePreviewMouseUp = () => {
    setIsDragging(false);
  };

  // 选择模板并关闭对话框
  const handleSelectTemplate = (templateId: string) => {
    setSelectedTemplate(templateId);
    setTemplateDialogOpen(false);
  };

  // 获取选中模板的信息
  const selectedTemplateInfo = templates.find(t => t.id === selectedTemplate);

  return (
    <>
      <Card className="shadow-sm">
        <CardContent className="p-4">
          <div className="flex items-center gap-2 mb-3">
            <Type className="w-4 h-4 text-purple-500" />
            <h3 className="text-sm font-semibold text-slate-700">文案生成器</h3>
            <span className="text-xs text-slate-500">（提前准备文案图片）</span>
          </div>

          <div className="space-y-3">
            {/* 模板选择按钮 */}
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-2">
                1. 选择模板
              </label>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setTemplateDialogOpen(true)}
                className="w-full justify-start gap-2"
              >
                <Grid3x3 className="w-4 h-4" />
                {selectedTemplateInfo ? (
                  <div className="flex items-center gap-2 flex-1">
                    <img
                      src={getFullUrl(selectedTemplateInfo.preview)}
                      alt="Selected"
                      className="w-8 h-8 object-cover rounded border"
                    />
                    <span className="text-xs">已选择模板</span>
                  </div>
                ) : (
                  <span className="text-xs">点击选择模板 ({templates.length} 个可用)</span>
                )}
              </Button>
            </div>

            {/* 文字输入 */}
            {selectedTemplate && (
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-2">
                  2. 输入文字内容
                </label>
                <textarea
                  value={userText}
                  onChange={(e) => setUserText(e.target.value)}
                  placeholder="输入文字内容，每行一段文字&#10;例如：&#10;新品上市&#10;限时优惠"
                  className="w-full h-20 px-3 py-2 text-sm border rounded resize-none focus:outline-none focus:ring-2 focus:ring-purple-500"
                />
                <Button
                  size="sm"
                  onClick={handleGenerate}
                  disabled={isGenerating || !userText.trim()}
                  className="w-full mt-2 gap-1.5 bg-gradient-to-r from-purple-500 to-pink-500 hover:from-purple-600 hover:to-pink-600 text-white"
                >
                  {isGenerating ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      生成中（约15-20秒）...
                    </>
                  ) : (
                    <>
                      <Type className="w-3.5 h-3.5" />
                      生成文字图片
                    </>
                  )}
                </Button>
              </div>
            )}

            {/* 已生成的文字列表 */}
            {generatedTexts.length > 0 && (
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-2">
                  已生成的文案 ({generatedTexts.length} 个)
                </label>
                <div className="space-y-2 max-h-96 overflow-y-auto border rounded p-2 bg-slate-50">
                  {generatedTexts.map(text => (
                    <div
                      key={text.id}
                      className="flex items-center gap-2 p-2 bg-white rounded border border-slate-200 hover:border-purple-300 transition-colors"
                    >
                      {/* 缩略图 */}
                      <img
                        src={text.url}
                        alt="Generated text"
                        className="w-16 h-16 object-contain bg-slate-100 rounded border"
                      />
                      
                      {/* 文字内容 */}
                      <div className="flex-1 min-w-0">
                        <p className="text-xs text-slate-700 line-clamp-2 whitespace-pre-wrap">
                          {text.text}
                        </p>
                        <p className="text-[10px] text-slate-400 mt-1">
                          {new Date(text.timestamp).toLocaleTimeString()}
                        </p>
                      </div>

                      {/* 操作按钮 */}
                      <div className="flex flex-col gap-1">
                        <button
                          onClick={() => handleOpenApplyDialog(text)}
                          className="px-2 py-1 text-[10px] text-white bg-purple-600 hover:bg-purple-700 rounded transition-colors flex items-center justify-center gap-1"
                        >
                          <ImagePlus className="w-3 h-3" />
                          应用
                        </button>
                        <button
                          onClick={() => handleDelete(text.id)}
                          className="px-2 py-1 text-[10px] text-red-600 bg-red-50 hover:bg-red-100 rounded border border-red-200 transition-colors flex items-center justify-center gap-1"
                        >
                          <Trash2 className="w-3 h-3" />
                          删除
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
                <p className="text-xs text-slate-500 mt-2">
                  💡 提示：点击"应用"按钮，选择要添加文案的主图
                </p>
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      {/* 模板库对话框 */}
      <Dialog open={templateDialogOpen} onOpenChange={setTemplateDialogOpen}>
        <DialogContent className="sm:max-w-4xl p-4 max-h-[90vh] overflow-y-auto">
          <DialogTitle className="text-sm font-semibold text-slate-700 mb-3">
            选择文字模板 ({templates.length} 个可用)
          </DialogTitle>
          <div className="grid grid-cols-4 gap-4">
            {templates.map(template => (
              <div
                key={template.id}
                onClick={() => handleSelectTemplate(template.id)}
                className={`cursor-pointer border-2 rounded overflow-hidden transition-all hover:scale-105 ${
                  selectedTemplate === template.id
                    ? 'border-purple-500 ring-2 ring-purple-200 shadow-lg'
                    : 'border-slate-200 hover:border-purple-300 hover:shadow'
                }`}
              >
                <img
                  src={getFullUrl(template.preview)}
                  alt={template.id}
                  className="w-full h-32 object-cover bg-white"
                />
              </div>
            ))}
          </div>
        </DialogContent>
      </Dialog>

      {/* 应用到主图对话框 */}
      <Dialog open={applyDialogOpen} onOpenChange={setApplyDialogOpen}>
        <DialogContent className="sm:max-w-4xl p-4 max-h-[90vh] overflow-y-auto">
          <DialogTitle className="text-sm font-semibold text-slate-700 mb-3">
            {selectedMainImageIndex === null ? '选择要添加文案的主图' : '调整文案位置和大小'}
          </DialogTitle>
          
          {selectedMainImageIndex === null ? (
            // 步骤1：选择主图
            batchResult && batchResult.mainImages.length > 0 ? (
              <div className="grid grid-cols-2 gap-3">
                {batchResult.mainImages.map((url, index) => (
                  <div
                    key={index}
                    className="relative group cursor-pointer border-2 border-slate-200 rounded overflow-hidden hover:border-purple-500 transition-all"
                    onClick={() => handleSelectMainImage(index)}
                  >
                    <img
                      src={url}
                      alt={`主图 ${index + 1}`}
                      className="w-full h-48 object-cover"
                    />
                    <div className="absolute inset-0 bg-black/0 group-hover:bg-black/40 transition-all flex items-center justify-center">
                      <span className="text-white opacity-0 group-hover:opacity-100 text-sm font-medium">
                        选择主图 {index + 1}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-slate-500 text-center py-8">
                暂无主图，请先生成主图
              </p>
            )
          ) : (
            // 步骤2：预览和调整
            <div className="space-y-3">
              {/* 预览区域 */}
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
                  src={batchResult?.mainImages[selectedMainImageIndex]}
                  alt="Main"
                  className="absolute inset-0 w-full h-full object-contain pointer-events-none"
                  onLoad={(e) => {
                    const img = e.currentTarget;
                    setPreviewImageSize({ w: img.naturalWidth, h: img.naturalHeight });
                  }}
                />
                {/* 文案叠加层 - 精确匹配后端逻辑 */}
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
                    const templateDisplayW = displayedImageW * previewScale;
                    
                    return (
                      <div
                        className="absolute pointer-events-none"
                        style={{
                          left: `${offsetX + previewPosition.x * displayedImageW}px`,
                          top: `${offsetY + previewPosition.y * displayedImageH}px`,
                          transform: 'translate(-50%, -50%)',
                          width: `${templateDisplayW}px`,
                        }}
                      >
                        <img
                          src={selectedTextForApply?.url}
                          alt="Template overlay"
                          style={{
                            width: '100%',
                            height: 'auto',
                            display: 'block',
                          }}
                        />
                      </div>
                    );
                  })()
                )}
              </div>

              {/* 大小控制 */}
              <div className="flex items-center gap-2">
                <label className="text-xs font-medium text-slate-600 whitespace-nowrap">大小:</label>
                <input
                  type="range"
                  min="0.1"
                  max="0.8"
                  step="0.05"
                  value={previewScale}
                  onChange={(e) => setPreviewScale(parseFloat(e.target.value))}
                  className="flex-1"
                />
                <span className="text-xs text-slate-500 w-12">{Math.round(previewScale * 100)}%</span>
              </div>

              {/* 操作按钮 */}
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setSelectedMainImageIndex(null)}
                  className="flex-1"
                >
                  返回选择主图
                </Button>
                <Button
                  size="sm"
                  onClick={handleApplyToMainImage}
                  disabled={isApplying}
                  className="flex-1 bg-purple-600 hover:bg-purple-700 text-white"
                >
                  {isApplying ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin mr-2" />
                      应用中...
                    </>
                  ) : (
                    '应用到主图'
                  )}
                </Button>
              </div>

              <p className="text-xs text-slate-500 text-center">
                💡 点击或拖动预览区域调整文案位置，拖动滑块调整大小
              </p>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}
