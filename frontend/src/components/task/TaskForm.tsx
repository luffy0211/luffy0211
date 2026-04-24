"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import * as api from "@/lib/api";
import type { TaskType } from "@/types";
import { Upload, X, Loader2, Image as ImageIcon, Bot } from "lucide-react";
import { toast } from "sonner";

interface Props {
  defaultType?: TaskType;
  onCreated: (taskId: number) => void;
}

/** 中间栏默认展示的商品信息表单(没有当前任务时) */
export function TaskForm({ defaultType = "detail", onCreated }: Props) {
  const [type, setType] = useState<TaskType>(defaultType);
  const typeLabel = ({ hero: "主图", detail: "详情", replica: "复刻" } as any)[type];

  const [productName, setProductName] = useState("");
  const [productInfo, setProductInfo] = useState("");
  const [designReq, setDesignReq] = useState("");
  const [floorsCount, setFloorsCount] = useState(type === "hero" ? 5 : 6);
  const [aspect, setAspect] = useState("智能规划");
  const [resolution, setResolution] = useState("2K");
  const [language, setLanguage] = useState("中文");
  const [platform, setPlatform] = useState("淘宝");
  const [files, setFiles] = useState<File[]>([]);
  const [refFiles, setRefFiles] = useState<File[]>([]);
  const [loading, setLoading] = useState(false);
  const submittingRef = useRef(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const refRef = useRef<HTMLInputElement>(null);

  // blob URL 缓存,按 File 引用 memoize,组件卸载时 revoke 所有 URL 避免内存泄露
  const previewUrls = useMemo(() => {
    const m = new Map<File, string>();
    for (const f of [...files, ...refFiles]) {
      if (!m.has(f)) m.set(f, URL.createObjectURL(f));
    }
    return m;
  }, [files, refFiles]);
  useEffect(() => {
    return () => {
      previewUrls.forEach((u) => { try { URL.revokeObjectURL(u); } catch {} });
    };
  }, [previewUrls]);

  // 带去重 + 上限 10 张的 setFiles
  function appendFiles(incoming: File[]) {
    setFiles((prev) => {
      const all = [...prev, ...incoming.filter((f) => f.type.startsWith("image/"))];
      return all.slice(0, 10);
    });
  }

  function removeFile(i: number) {
    setFiles((prev) => prev.filter((_, idx) => idx !== i));
  }

  async function submit() {
    // 双重防重:ref 同步锁(事件级)+ state loading(UI)
    if (submittingRef.current || loading) return;
    if (!productName.trim()) return toast.warning("请填写商品名称");
    if (files.length === 0) return toast.warning("至少上传 1 张商品图");
    if (type === "replica" && refFiles.length === 0) return toast.warning("复刻任务必须上传至少 1 张参考图");
    submittingRef.current = true;
    setLoading(true);
    try {
      const uploads: string[] = [];
      for (const f of files) {
        const r = await api.uploadImage(f, "skus");
        uploads.push(r.url.replace(/^\/?uploads\//, ""));
      }
      const refUploads: string[] = [];
      for (const f of refFiles) {
        const r = await api.uploadImage(f, "backgrounds");
        refUploads.push(r.url.replace(/^\/?uploads\//, ""));
      }
      const task = await api.createTask({
        type,
        title: productName,
        upload_ids: uploads,
        settings: {
          floors_count: floorsCount,
          aspect_ratio: aspect === "智能规划" ? "" : aspect,
          resolution,
          language,
          platform,
          extra: designReq,
          product_info: productInfo,
          reference_ids: refUploads,
        } as any,
      });
      onCreated(task.id);
    } catch (e: any) {
      toast.error("提交失败: " + (e instanceof api.ApiError ? e.friendly : e.message));
    } finally {
      submittingRef.current = false;
      setLoading(false);
    }
  }

  return (
    <div className="flex flex-col h-full">
      {/* 顶部 AI 迎接 */}
      <div className="px-4 py-3 border-b border-[rgba(199,210,254,0.5)] bg-white/60 flex items-center gap-2">
        <div className="w-7 h-7 rounded-full bg-gradient-to-br from-[#4158d0] to-[#c850c0] flex items-center justify-center text-white">
          <Bot className="w-4 h-4" />
        </div>
        <div className="text-sm text-neutral-700">
          请先填写下面的<b className="dd-gradient-text">商品信息表单</b>,提交后再继续生成
        </div>
      </div>

      {/* 表单滚动区 */}
      <div className="flex-1 overflow-y-auto px-4 py-4">
        <div className="dd-card p-4 space-y-4">
          {/* 任务类型切换 */}
          <div className="flex items-center gap-2">
            {([
              { t: "detail", label: "详情页" },
              { t: "hero", label: "主图" },
              { t: "replica", label: "复刻" },
            ] as { t: TaskType; label: string }[]).map((x) => (
              <button
                key={x.t}
                onClick={() => setType(x.t)}
                className={`h-8 px-4 rounded-lg text-xs font-semibold ${
                  type === x.t
                    ? "bg-gradient-to-br from-[#4158d0] to-[#c850c0] text-white"
                    : "bg-[#f0f2ff] text-neutral-600 hover:bg-[#e4e7ff]"
                }`}
              >
                {x.label}
              </button>
            ))}
          </div>

          <Field label="商品名称" required>
            <input
              value={productName}
              onChange={(e) => setProductName(e.target.value)}
              placeholder="请输入商品名称"
              className="dd-input w-full"
            />
          </Field>

          <Field label="商品图(支持拖拽或点击上传)" required>
            <div
              onClick={() => fileRef.current?.click()}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                appendFiles(Array.from(e.dataTransfer.files));
              }}
              className="border-2 border-dashed border-[rgba(65,88,208,0.3)] rounded-xl p-6 text-center cursor-pointer hover:border-[#756aff] bg-[#f7f8ff] transition"
            >
              <Upload className="w-6 h-6 mx-auto text-[#756aff] mb-1.5" />
              <div className="text-xs text-neutral-500">拖拽文件或点击上传</div>
              <div className="text-[10px] text-neutral-400 mt-1">支持 JPG/JPEG/PNG,最多 10 张</div>
            </div>
            <div className="flex items-center justify-between mt-2">
              <div className="text-[11px] text-neutral-500">已上传 {files.length} / 10 张</div>
              <div className="text-[10px] text-neutral-400">1-10 张,至少 1 张正面图,≤3MB,推荐 600×600 以上</div>
            </div>
            {files.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-2">
                {files.map((f, i) => (
                  <div key={i} className="relative group">
                    <img src={previewUrls.get(f) || ""} className="w-16 h-16 object-cover rounded-lg border border-[rgba(65,88,208,0.2)]" alt={`preview ${i + 1}`} />
                    <button
                      onClick={(e) => { e.stopPropagation(); removeFile(i); }}
                      className="absolute -top-1 -right-1 w-4 h-4 bg-red-500 text-white rounded-full text-[10px] leading-none opacity-0 group-hover:opacity-100"
                    >×</button>
                    <div className="absolute bottom-0 left-0 right-0 text-[9px] text-white bg-black/50 px-1 truncate">{f.name}</div>
                  </div>
                ))}
              </div>
            )}
            <input ref={fileRef} type="file" multiple accept="image/*" className="hidden"
                   onChange={(e) => appendFiles(Array.from(e.target.files || []))} />
          </Field>

          <Field label="商品信息">
            <textarea
              value={productInfo}
              onChange={(e) => setProductInfo(e.target.value)}
              rows={2}
              placeholder="如:女童装家居服,纯棉,90-140 码"
              className="w-full rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] p-2.5 text-sm focus:outline-none focus:border-[#756aff] focus:bg-white"
            />
          </Field>

          <Field label="设计要求">
            <textarea
              value={designReq}
              onChange={(e) => setDesignReq(e.target.value)}
              rows={2}
              placeholder="如:使用原图模特,突出柔软质感"
              className="w-full rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] p-2.5 text-sm focus:outline-none focus:border-[#756aff] focus:bg-white"
            />
          </Field>

          <div className="grid grid-cols-2 gap-3">
            <Field label={type === "hero" ? "主图数量" : type === "replica" ? "复刻数量" : "楼层数量"}>
              <Select value={String(floorsCount)} onChange={(v) => setFloorsCount(Number(v))} options={["3","4","5","6","7","8","10"]} />
            </Field>
            <Field label="图片比例">
              <Select value={aspect} onChange={setAspect} options={["智能规划","9:16","3:4","1:1","4:3","16:9"]} />
            </Field>
            <Field label="图片分辨率">
              <Select value={resolution} onChange={setResolution} options={["2K","4K"]} suffix={resolution==="4K"?"(2 个额度)":"(1 个额度)"} />
            </Field>
            <Field label="语言">
              <Select value={language} onChange={setLanguage} options={["中文","英文"]} />
            </Field>
            <Field label="平台类型">
              <Select value={platform} onChange={setPlatform} options={["淘宝","天猫","抖店","拼多多","京东","小红书","TikTok"]} />
            </Field>
          </div>

          <Field label={type === "replica" ? "参考图(复刻必填)" : "参考图(选填)"}>
            <div
              onClick={() => refRef.current?.click()}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                const imgs = Array.from(e.dataTransfer.files).filter((f) => f.type.startsWith("image/"));
                setRefFiles((prev) => [...prev, ...imgs].slice(0, 5));
              }}
              className="border-2 border-dashed border-[rgba(65,88,208,0.3)] rounded-xl p-4 text-center cursor-pointer hover:border-[#756aff] bg-[#f7f8ff]"
            >
              <ImageIcon className="w-5 h-5 mx-auto text-[#756aff] mb-1" />
              <div className="text-xs text-neutral-500">拖拽文件或点击上传</div>
              <div className="text-[10px] text-neutral-400 mt-0.5">最多支持 5 张参考长图</div>
            </div>
            <div className="flex items-center justify-between mt-2">
              <div className="text-[11px] text-neutral-500">已上传 {refFiles.length} / 5 张</div>
              <div className="text-[10px] text-neutral-400">≤20MB,建议上传历史转化效果好的详情页</div>
            </div>
            {refFiles.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-2">
                {refFiles.map((f, i) => (
                  <div key={i} className="relative group">
                    <img src={previewUrls.get(f) || ""} className="w-16 h-16 object-cover rounded-lg border border-[rgba(65,88,208,0.2)]" alt={`preview ${i + 1}`} />
                    <button
                      onClick={(e) => { e.stopPropagation(); setRefFiles((prev) => prev.filter((_, idx) => idx !== i)); }}
                      className="absolute -top-1 -right-1 w-4 h-4 bg-red-500 text-white rounded-full text-[10px] leading-none opacity-0 group-hover:opacity-100"
                    >×</button>
                    <div className="absolute bottom-0 left-0 right-0 text-[9px] text-white bg-black/50 px-1 truncate">{f.name}</div>
                  </div>
                ))}
              </div>
            )}
            <input ref={refRef} type="file" multiple accept="image/*" className="hidden"
                   onChange={(e) => setRefFiles((prev) => [...prev, ...Array.from(e.target.files || [])].slice(0, 5))} />
          </Field>
        </div>
      </div>

      {/* 底部提交 */}
      <div className="p-3 border-t border-[rgba(199,210,254,0.5)] bg-white/60">
        <button
          onClick={submit}
          disabled={loading}
          className="dd-btn-primary w-full h-11 rounded-xl text-sm font-bold text-white flex items-center justify-center gap-2"
        >
          {loading && <Loader2 className="w-4 h-4 animate-spin" />}
          制作{typeLabel}方案
        </button>
        <div className="text-center text-[11px] text-neutral-400 mt-1.5">
          提交后 AI 会反推商品信息,并引导你完善 → 输出 3 套方案供选择
        </div>
      </div>
    </div>
  );
}

function Field({ label, required, children }: { label: string; required?: boolean; children: React.ReactNode }) {
  return (
    <div>
      <div className="text-[13px] text-neutral-700 mb-1.5 font-medium">
        {label}
        {required && <span className="text-red-500 ml-0.5">*</span>}
      </div>
      {children}
    </div>
  );
}

function Select({ value, onChange, options, suffix }: { value: string; onChange: (v: string) => void; options: string[]; suffix?: string }) {
  return (
    <div className="relative">
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full h-10 rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] pl-3 pr-8 text-sm focus:outline-none focus:border-[#756aff] appearance-none"
      >
        {options.map((o) => <option key={o}>{o}</option>)}
      </select>
      <div className="absolute right-3 top-1/2 -translate-y-1/2 text-[11px] text-neutral-400 pointer-events-none">
        {suffix}
      </div>
    </div>
  );
}
