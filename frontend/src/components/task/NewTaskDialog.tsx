"use client";

import { useRef, useState } from "react";
import * as api from "@/lib/api";
import type { TaskType } from "@/types";
import { Upload, X, Loader2, Image as ImageIcon } from "lucide-react";
import { toast } from "sonner";

interface Props {
  open: boolean;
  type: TaskType;
  onClose: () => void;
  onCreated: (taskId: number) => void;
}

export function NewTaskDialog({ open, type, onClose, onCreated }: Props) {
  const typeLabel = ({ hero: "主图", detail: "详情", replica: "复刻" } as any)[type];
  const [title, setTitle] = useState("");
  const [productInfo, setProductInfo] = useState("");
  const [platform, setPlatform] = useState("淘宝");
  const [floorsCount, setFloorsCount] = useState(type === "hero" ? 5 : 6);
  const [aspect, setAspect] = useState(type === "hero" ? "1:1" : "3:4");
  const [resolution, setResolution] = useState("2K");
  const [language, setLanguage] = useState("中文");
  const [extra, setExtra] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [refFiles, setRefFiles] = useState<File[]>([]);
  const [loading, setLoading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const refRef = useRef<HTMLInputElement>(null);

  if (!open) return null;

  function removeFile(i: number) {
    setFiles((prev) => prev.filter((_, idx) => idx !== i));
  }

  async function handleSubmit() {
    if (!title.trim()) {
      toast.warning("请填写商品名称");
      return;
    }
    if (files.length === 0) {
      toast.warning("至少上传 1 张商品图");
      return;
    }
    setLoading(true);
    try {
      const uploads: string[] = [];
      for (const f of files) {
        const r = await api.uploadImage(f, "skus");
        const rel = r.url.replace(/^\/?uploads\//, "");
        uploads.push(rel);
      }
      const task = await api.createTask({
        type,
        title,
        upload_ids: uploads,
        settings: {
          floors_count: floorsCount,
          aspect_ratio: aspect,
          resolution,
          language,
          platform,
          extra,
          product_info: productInfo,
        } as any,
      });
      onCreated(task.id);
      onClose();
    } catch (e: any) {
      toast.error("创建失败: " + (e instanceof api.ApiError ? e.friendly : e.message));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4 backdrop-blur-sm">
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-[560px] max-h-[92vh] flex flex-col border border-[rgba(199,210,254,0.6)]">
        <div className="flex items-center justify-between px-5 py-4 border-b border-[rgba(199,210,254,0.5)]">
          <div>
            <h3 className="font-bold text-base dd-gradient-text">新增{typeLabel}任务</h3>
            <div className="text-[11px] text-neutral-400 mt-0.5">请填写商品信息,提交后继续生成</div>
          </div>
          <button onClick={onClose} className="p-1 hover:bg-neutral-100 rounded-lg">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4">
          <Field label="商品名称" required>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="如:家居服"
              className="dd-input w-full"
            />
          </Field>

          <Field label="商品图(支持拖拽或点击上传)" required>
            <div
              onClick={() => fileRef.current?.click()}
              className="border-2 border-dashed border-[rgba(65,88,208,0.3)] rounded-xl p-6 text-center cursor-pointer hover:border-[#756aff] bg-[#f7f8ff] transition"
            >
              <Upload className="w-6 h-6 mx-auto text-[#756aff] mb-1.5" />
              <div className="text-xs text-neutral-500">拖拽文件或点击上传</div>
              <div className="text-[10px] text-neutral-400 mt-1">支持 JPG/JPEG/PNG,最多 10 张</div>
            </div>
            {files.length > 0 && (
              <div className="mt-2 flex items-center gap-2">
                <div className="text-[11px] text-neutral-500">已上传 {files.length} / 10 张</div>
                <div className="flex gap-1.5 flex-wrap flex-1">
                  {files.map((f, i) => (
                    <div key={i} className="relative w-12 h-12 rounded-md overflow-hidden border border-[rgba(65,88,208,0.2)]">
                      <img src={URL.createObjectURL(f)} className="w-full h-full object-cover" alt="" />
                      <button
                        onClick={(e) => { e.stopPropagation(); removeFile(i); }}
                        className="absolute top-0 right-0 w-4 h-4 bg-red-500 text-white rounded-bl text-[10px] flex items-center justify-center"
                      >×</button>
                    </div>
                  ))}
                </div>
              </div>
            )}
            <div className="text-[11px] text-neutral-400 mt-1">1-10 张,至少 1 张正面图,≤3MB,推荐 600×600 以上</div>
            <input ref={fileRef} type="file" multiple accept="image/*" className="hidden" onChange={(e) => setFiles((prev) => [...prev, ...Array.from(e.target.files || [])])} />
          </Field>

          <Field label="商品信息">
            <textarea
              value={productInfo}
              onChange={(e) => setProductInfo(e.target.value)}
              rows={2}
              placeholder="如:女童装家居服,纯棉,90-140 码"
              className="w-full rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] p-2.5 text-sm"
            />
          </Field>

          <Field label="设计要求">
            <textarea
              value={extra}
              onChange={(e) => setExtra(e.target.value)}
              rows={2}
              placeholder="如:使用原图模特,突出柔软质感,保留品牌 LOGO"
              className="w-full rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] p-2.5 text-sm"
            />
          </Field>

          <div className="grid grid-cols-2 gap-3">
            <Field label="楼层数量">
              <SelectRow value={String(floorsCount)} onChange={(v) => setFloorsCount(Number(v))} options={["3","4","5","6","7","8","10"]} />
            </Field>
            <Field label="楼层比例">
              <SelectRow value={aspect} onChange={setAspect} options={["1:1","3:4","4:3","9:16","16:9"]} />
            </Field>
            <Field label="图片分辨率">
              <SelectRow value={resolution} onChange={setResolution} options={["2K","4K"]} />
            </Field>
            <Field label="语言">
              <SelectRow value={language} onChange={setLanguage} options={["中文","英文"]} />
            </Field>
            <Field label="平台类型">
              <SelectRow value={platform} onChange={setPlatform} options={["淘宝","天猫","抖店","拼多多","京东","小红书","TikTok"]} />
            </Field>
          </div>

          {type === "replica" && (
            <Field label="参考图">
              <div
                onClick={() => refRef.current?.click()}
                className="border-2 border-dashed border-[rgba(65,88,208,0.3)] rounded-xl p-5 text-center cursor-pointer hover:border-[#756aff] bg-[#f7f8ff]"
              >
                <ImageIcon className="w-5 h-5 mx-auto text-[#756aff] mb-1" />
                <div className="text-xs text-neutral-500">拖拽文件或点击上传</div>
                <div className="text-[10px] text-neutral-400 mt-0.5">仅支持 1 张参考长图,≤20MB</div>
                {refFiles.length > 0 && <div className="text-[11px] text-[#756aff] mt-1">已上传:{refFiles[0].name}</div>}
              </div>
              <input ref={refRef} type="file" accept="image/*" className="hidden" onChange={(e) => setRefFiles(Array.from(e.target.files || []).slice(0, 1))} />
            </Field>
          )}
        </div>

        <div className="px-5 py-4 border-t border-[rgba(199,210,254,0.5)] flex justify-end gap-2">
          <button onClick={onClose} disabled={loading} className="h-10 px-5 rounded-lg border border-[rgba(199,210,254,0.6)] bg-white text-sm text-neutral-600 hover:bg-neutral-50">
            取消
          </button>
          <button onClick={handleSubmit} disabled={loading} className="dd-btn-primary h-10 px-6 rounded-lg text-sm font-semibold text-white flex items-center gap-1.5">
            {loading && <Loader2 className="w-4 h-4 animate-spin" />}
            提交并开始(AI 反推)
          </button>
        </div>
      </div>
    </div>
  );
}

function Field({ label, required, children }: { label: string; required?: boolean; children: React.ReactNode }) {
  return (
    <div>
      <div className="text-sm text-neutral-700 mb-1.5 font-medium">
        {label}
        {required && <span className="text-red-500 ml-0.5">*</span>}
      </div>
      {children}
    </div>
  );
}

function SelectRow({ value, onChange, options }: { value: string; onChange: (v: string) => void; options: string[] }) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="w-full h-10 rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] px-3 text-sm"
    >
      {options.map((o) => <option key={o}>{o}</option>)}
    </select>
  );
}
