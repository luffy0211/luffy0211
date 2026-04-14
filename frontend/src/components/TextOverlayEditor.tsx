import React, { useState, useEffect } from 'react';
import { Loader2 } from 'lucide-react';
import { getApiBase, getFullUrl } from '@/lib/api';
import { toast } from '@/lib/toast';

interface TextTemplate {
  id: string;
  thumbnail_url: string;
}

interface TextOverlayEditorProps {
  mainImageUrl: string;
  onApply: (textImageUrl: string, position: { x: number; y: number }) => void;
}

export default function TextOverlayEditor({ mainImageUrl, onApply }: TextOverlayEditorProps) {
  const [templates, setTemplates] = useState<TextTemplate[]>([]);
  const [selectedTemplate, setSelectedTemplate] = useState<string | null>(null);
  const [userText, setUserText] = useState('');
  const [isGenerating, setIsGenerating] = useState(false);
  const [generatedImageUrl, setGeneratedImageUrl] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [position, setPosition] = useState({ x: 50, y: 50 });

  // 加载模板列表
  useEffect(() => {
    fetch(`${getApiBase()}/api/text-template/list`)
      .then(res => res.json())
      .then(data => setTemplates(data.templates || []))
      .catch(err => console.error('Failed to load templates:', err));
  }, []);

  // 生成文字图片
  const handleGenerate = async () => {
    if (!selectedTemplate || !userText.trim()) {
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
        setGeneratedImageUrl(getFullUrl(data.url));
      } else {
        toast.error(`生成失败: ${data.error || '未知错误'}`);
      }
    } catch (err) {
      toast.error(`生成失败: ${err}`);
    } finally {
      setIsGenerating(false);
    }
  };

  // 应用到主图
  const handleApplyToMain = () => {
    if (generatedImageUrl) {
      onApply(generatedImageUrl, position);
    }
  };

  // 拖拽处理
  const handleMouseDown = (e: React.MouseEvent) => {
    setIsDragging(true);
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    if (isDragging) {
      const rect = e.currentTarget.getBoundingClientRect();
      const x = ((e.clientX - rect.left) / rect.width) * 100;
      const y = ((e.clientY - rect.top) / rect.height) * 100;
      setPosition({ x: Math.max(0, Math.min(100, x)), y: Math.max(0, Math.min(100, y)) });
    }
  };

  const handleMouseUp = () => {
    setIsDragging(false);
  };

  return (
    <div className="space-y-4">
      <h3 className="text-lg font-semibold">文字模板编辑器</h3>

      {/* 模板选择 */}
      <div>
        <label className="block text-sm font-medium mb-2">选择模板</label>
        <div className="grid grid-cols-6 gap-2 max-h-64 overflow-y-auto border rounded p-2">
          {templates.map(template => (
            <div
              key={template.id}
              onClick={() => setSelectedTemplate(template.id)}
              className={`cursor-pointer border-2 rounded overflow-hidden ${
                selectedTemplate === template.id ? 'border-blue-500' : 'border-gray-200'
              }`}
            >
              <img
                src={getFullUrl(template.thumbnail_url)}
                alt={template.id}
                className="w-full h-20 object-cover"
              />
            </div>
          ))}
        </div>
      </div>

      {/* 文字输入 */}
      <div>
        <label className="block text-sm font-medium mb-2">输入文字</label>
        <textarea
          value={userText}
          onChange={e => setUserText(e.target.value)}
          placeholder="例如：上新！春夏家居服~&#10;舒适面料 A类品质"
          className="w-full border rounded p-2 h-24"
        />
      </div>

      {/* 生成按钮 */}
      <button
        onClick={handleGenerate}
        disabled={isGenerating || !selectedTemplate || !userText.trim()}
        className="w-full bg-blue-500 text-white py-2 rounded hover:bg-blue-600 disabled:bg-gray-300 flex items-center justify-center gap-2"
      >
        {isGenerating && <Loader2 className="w-4 h-4 animate-spin" />}
        {isGenerating ? '生成中...' : '生成文字图片'}
      </button>

      {/* 预览和拖拽定位 */}
      {generatedImageUrl && (
        <div className="space-y-2">
          <label className="block text-sm font-medium">拖动调整位置</label>
          <div
            className="relative border rounded overflow-hidden"
            style={{ height: '400px' }}
            onMouseMove={handleMouseMove}
            onMouseUp={handleMouseUp}
            onMouseLeave={handleMouseUp}
          >
            {/* 主图背景 */}
            <img
              src={mainImageUrl}
              alt="Main"
              className="absolute inset-0 w-full h-full object-contain"
            />

            {/* 文字图片 */}
            <img
              src={generatedImageUrl}
              alt="Text overlay"
              className="absolute cursor-move"
              style={{
                left: `${position.x}%`,
                top: `${position.y}%`,
                transform: 'translate(-50%, -50%)',
                maxWidth: '40%',
                maxHeight: '40%',
              }}
              onMouseDown={handleMouseDown}
              draggable={false}
            />
          </div>

          {/* 应用按钮 */}
          <button
            onClick={handleApplyToMain}
            className="w-full bg-green-500 text-white py-2 rounded hover:bg-green-600"
          >
            应用到主图
          </button>
        </div>
      )}
    </div>
  );
}
