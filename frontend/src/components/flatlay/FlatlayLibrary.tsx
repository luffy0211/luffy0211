"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Image as ImageIcon, Loader2, Star, Trash2, Upload } from "lucide-react";
import { toast } from "sonner";

import * as api from "@/lib/api";
import type { FlatlayTemplate } from "@/types";

interface Props {
  onBack: () => void;
}

const CATEGORIES: { shoot_type: "flatlay" | "hanger"; sku_type: "single" | "multi"; label: string }[] = [
  { shoot_type: "flatlay", sku_type: "single", label: "平铺 · 单SKU" },
  { shoot_type: "flatlay", sku_type: "multi",  label: "平铺 · 多SKU" },
  { shoot_type: "hanger",  sku_type: "single", label: "挂拍 · 单SKU" },
  { shoot_type: "hanger",  sku_type: "multi",  label: "挂拍 · 多SKU" },
];

export function FlatlayLibrary({ onBack }: Props) {
  const [templates, setTemplates] = useState<FlatlayTemplate[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [shootType, setShootType] = useState<"flatlay" | "hanger">("flatlay");
  const [skuType, setSkuType] = useState<"single" | "multi">("single");
  const [isDefault, setIsDefault] = useState(true);
  const [files, setFiles] = useState<File[]>([]);
  const [loading, setLoading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const previewUrls = useMemo(() => {
    const m = new Map<File, string>();
    for (const f of files) m.set(f, URL.createObjectURL(f));
    return m;
  }, [files]);

  useEffect(() => {
    return () => previewUrls.forEach((u) => { try { URL.revokeObjectURL(u); } catch {} });
  }, [previewUrls]);

  async function refresh() {
    const r = await api.listFlatlayTemplates();
    setTemplates(r.templates);
  }

  useEffect(() => { refresh().catch((e) => console.error(e)); }, []);

  function appendFiles(incoming: File[]) {
    setFiles((prev) => [...prev, ...incoming.filter((f) => f.type.startsWith("image/"))].slice(0, 3));
  }

  async function createTemplate() {
    if (loading) return;
    if (!name.trim()) return toast.warning("请填写模板名称");
    if (files.length === 0) return toast.warning("请至少上传 1 张风格参考图");
    setLoading(true);
    try {
      const ids: string[] = [];
      for (const f of files) {
        const r = await api.uploadImage(f, "flatlays");
        ids.push(r.url.replace(/^\/?uploads\//, ""));
      }
      const catTemplates = templates.filter((t) => t.shoot_type === shootType && t.sku_type === skuType);
      await api.createFlatlayTemplate({
        name: name.trim(),
        reference_image_ids: ids,
        description: description.trim() || undefined,
        shoot_type: shootType,
        sku_type: skuType,
        is_default: isDefault || catTemplates.length === 0,
      });
      setName("");
      setDescription("");
      setFiles([]);
      setIsDefault(false);
      await refresh();
      toast.success("模板已加入平铺模板库");
    } catch (e: any) {
      toast.error("创建失败: " + (e instanceof api.ApiError ? e.friendly : e.message));
    } finally {
      setLoading(false);
    }
  }

  async function setDefault(tmpl: FlatlayTemplate) {
    try {
      await api.updateFlatlayTemplate(tmpl.id, { is_default: true });
      await refresh();
      toast.success("默认模板已更新");
    } catch (e: any) {
      toast.error("设置失败: " + (e instanceof api.ApiError ? e.friendly : e.message));
    }
  }

  async function remove(tmpl: FlatlayTemplate) {
    if (!window.confirm(`删除模板「${tmpl.name}」？`)) return;
    try {
      await api.deleteFlatlayTemplate(tmpl.id);
      await refresh();
      toast.success("已删除模板");
    } catch (e: any) {
      toast.error("删除失败: " + (e instanceof api.ApiError ? e.friendly : e.message));
    }
  }

  return (
    <div className="flex-1 overflow-y-auto p-6">
      <div className="max-w-5xl mx-auto space-y-5">
        <div className="flex items-center justify-between">
          <div>
            <div className="text-xl font-bold dd-gradient-text">平铺模板库</div>
            <div className="text-xs text-neutral-500 mt-1">每个账号独立管理平铺风格参考图，创建任务时自动按分类匹配。</div>
          </div>
          <button onClick={onBack} className="h-9 px-4 rounded-lg bg-white border border-[rgba(65,88,208,0.25)] text-sm text-neutral-600 hover:bg-[#f7f8ff]">
            返回任务
          </button>
        </div>

        <div className="grid grid-cols-[360px_1fr] gap-5">
          {/* 新增表单 */}
          <div className="dd-card p-4 space-y-3 bg-white/75">
            <div className="font-semibold text-sm text-neutral-700">新增模板</div>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="dd-input w-full"
              placeholder="模板名称，如 深色木桌生活风"
            />
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={2}
              className="w-full rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] p-2.5 text-sm focus:outline-none focus:border-[#756aff] focus:bg-white"
              placeholder="风格说明（选填）：如 深色亚光木桌+斜俯拍+书+陶瓷杯"
            />

            {/* 拍摄方式 */}
            <div>
              <div className="text-xs text-neutral-600 mb-1.5 font-medium">拍摄方式</div>
              <div className="grid grid-cols-2 gap-2">
                {(["flatlay", "hanger"] as const).map((st) => (
                  <button
                    key={st}
                    type="button"
                    onClick={() => setShootType(st)}
                    className={`rounded-lg border py-2 text-xs font-medium transition ${shootType === st ? "border-[#756aff] bg-[#f0f2ff] text-[#756aff]" : "border-[rgba(65,88,208,0.18)] bg-white text-neutral-600 hover:bg-[#f7f8ff]"}`}
                  >
                    {st === "flatlay" ? "平铺" : "挂拍"}
                  </button>
                ))}
              </div>
            </div>

            {/* SKU 数量 */}
            <div>
              <div className="text-xs text-neutral-600 mb-1.5 font-medium">SKU 数量</div>
              <div className="grid grid-cols-2 gap-2">
                {(["single", "multi"] as const).map((st) => (
                  <button
                    key={st}
                    type="button"
                    onClick={() => setSkuType(st)}
                    className={`rounded-lg border py-2 text-xs font-medium transition ${skuType === st ? "border-[#756aff] bg-[#f0f2ff] text-[#756aff]" : "border-[rgba(65,88,208,0.18)] bg-white text-neutral-600 hover:bg-[#f7f8ff]"}`}
                  >
                    {st === "single" ? "单SKU" : "多SKU"}
                  </button>
                ))}
              </div>
            </div>

            <div
              onClick={() => fileRef.current?.click()}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                appendFiles(Array.from(e.dataTransfer.files));
              }}
              className="border-2 border-dashed border-[rgba(65,88,208,0.3)] rounded-xl p-5 text-center cursor-pointer hover:border-[#756aff] bg-[#f7f8ff] transition"
            >
              <Upload className="w-6 h-6 mx-auto text-[#756aff] mb-1.5" />
              <div className="text-xs text-neutral-500">上传 1-3 张目标风格参考图</div>
              <div className="text-[10px] text-neutral-400 mt-1">平铺摄影风格图，传多张更稳定</div>
            </div>
            <input
              ref={fileRef}
              type="file"
              multiple
              accept="image/*"
              className="hidden"
              onChange={(e) => appendFiles(Array.from(e.target.files || []))}
            />
            {files.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {files.map((f, i) => (
                  <div key={i} className="relative group">
                    <img
                      src={previewUrls.get(f) || ""}
                      className="w-20 h-20 object-cover rounded-lg border border-[rgba(65,88,208,0.2)]"
                      alt={`ref ${i + 1}`}
                    />
                    <button
                      onClick={() => setFiles((prev) => prev.filter((_, idx) => idx !== i))}
                      className="absolute -top-1 -right-1 w-5 h-5 bg-red-500 text-white rounded-full text-xs opacity-0 group-hover:opacity-100"
                    >
                      ×
                    </button>
                  </div>
                ))}
              </div>
            )}
            <label className="flex items-center gap-2 text-xs text-neutral-600">
              <input type="checkbox" checked={isDefault} onChange={(e) => setIsDefault(e.target.checked)} />
              设为该分类默认模板
            </label>
            <button
              onClick={createTemplate}
              disabled={loading}
              className="dd-btn-primary w-full h-10 rounded-xl text-sm font-bold text-white flex items-center justify-center gap-2"
            >
              {loading && <Loader2 className="w-4 h-4 animate-spin" />}
              添加到模板库
            </button>
          </div>

          {/* 分类列表 */}
          <div className="space-y-5">
            {CATEGORIES.map((cat) => {
              const catTemplates = templates.filter((t) => t.shoot_type === cat.shoot_type && t.sku_type === cat.sku_type);
              return (
                <div key={cat.label}>
                  <div className="text-xs font-semibold text-neutral-500 mb-2 flex items-center gap-2">
                    <span>{cat.label}</span>
                    <span className="text-[10px] font-normal text-neutral-400">{catTemplates.length} 个模板</span>
                  </div>
                  {catTemplates.length === 0 ? (
                    <div className="dd-card p-4 text-center text-neutral-400 bg-white/60 text-xs">
                      暂无，点左侧新增
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {catTemplates.map((tmpl) => (
                        <div key={tmpl.id} className="dd-card p-4 bg-white/75 flex gap-4">
                          <div className="flex gap-2">
                            {tmpl.reference_image_ids.slice(0, 3).map((id) => (
                              <img
                                key={id}
                                src={api.apiUrl(`/uploads/${id}`)}
                                className="w-20 h-20 object-cover rounded-xl border border-[rgba(65,88,208,0.18)]"
                                alt={tmpl.name}
                              />
                            ))}
                          </div>
                          <div className="flex-1 min-w-0">
                            <div className="flex items-center gap-2">
                              <div className="font-semibold text-neutral-800 truncate">{tmpl.name}</div>
                              {tmpl.is_default && (
                                <span className="text-[10px] px-2 py-0.5 rounded-full bg-[#f0f2ff] text-[#756aff]">默认</span>
                              )}
                            </div>
                            <div className="text-xs text-neutral-500 mt-1">参考图 {tmpl.reference_image_ids.length} 张</div>
                            {tmpl.description && (
                              <div className="text-xs text-neutral-600 mt-2 line-clamp-2">{tmpl.description}</div>
                            )}
                          </div>
                          <div className="flex flex-col gap-2">
                            {!tmpl.is_default && (
                              <button
                                onClick={() => setDefault(tmpl)}
                                className="h-8 px-3 rounded-lg bg-[#f0f2ff] text-xs text-[#756aff] flex items-center gap-1"
                              >
                                <Star className="w-3.5 h-3.5" />
                                设默认
                              </button>
                            )}
                            <button
                              onClick={() => remove(tmpl)}
                              className="h-8 px-3 rounded-lg bg-red-50 text-xs text-red-500 flex items-center gap-1"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                              删除
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
