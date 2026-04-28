"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import * as api from "@/lib/api";
import type { FlatlayTemplate, ModelProfile, TaskType } from "@/types";
import { Upload, Loader2, Image as ImageIcon, Bot } from "lucide-react";

import { toast } from "sonner";

interface Props {
  defaultType?: TaskType;
  onCreated: (taskId: number) => void;
}

/** 中间栏默认展示的商品信息表单(没有当前任务时) */
export function TaskForm({ defaultType = "detail", onCreated }: Props) {
  const type = defaultType;
  const typeLabel = ({ hero: "主图", detail: "详情", replica: "复刻" } as any)[type];

  const [productName, setProductName] = useState("");
  const [productInfo, setProductInfo] = useState("");
  const [designReq, setDesignReq] = useState("");
  const [floorsCount, setFloorsCount] = useState(type === "hero" ? 5 : 6);
  const [aspect, setAspect] = useState(type === "hero" ? "1:1" : "智能规划");
  const [resolution, setResolution] = useState("标准");
  const [platform, setPlatform] = useState("淘宝");
  const [heroSellingPoints, setHeroSellingPoints] = useState("");
  const [heroFirstImageStyle, setHeroFirstImageStyle] = useState("白底商品图");
  const [heroModelRequirement, setHeroModelRequirement] = useState("自动");
  const [heroTextLevel, setHeroTextLevel] = useState("少量短句");
  const [heroVisualTaboo, setHeroVisualTaboo] = useState("");
  const [heroFlatlayMode, setHeroFlatlayMode] = useState<"none" | "flatlay" | "hanger">("none");
  const [files, setFiles] = useState<File[]>([]);
  const [refFiles, setRefFiles] = useState<File[]>([]);
  const [modelProfiles, setModelProfiles] = useState<ModelProfile[]>([]);
  const [modelMode, setModelMode] = useState("auto");
  const [flatlayTemplates, setFlatlayTemplates] = useState<FlatlayTemplate[]>([]);
  const [flatlayTemplateMode, setFlatlayTemplateMode] = useState("auto"); // "auto" | "none" | String(id)
  const selectedModel = modelProfiles.find((profile) => String(profile.id) === modelMode);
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

  useEffect(() => {
    api.listModelProfiles()
      .then((r) => setModelProfiles(r.profiles))
      .catch((e) => console.error(e));
    api.listFlatlayTemplates()
      .then((r) => setFlatlayTemplates(r.templates))
      .catch((e) => console.error(e));
  }, []);

  // 上传图数量或拍摄方式变化时，如果已选模板与新分类不匹配则重置为 auto
  useEffect(() => {
    if (flatlayTemplateMode === "auto" || flatlayTemplateMode === "none") return;
    const tmpl = flatlayTemplates.find((t) => String(t.id) === flatlayTemplateMode);
    if (!tmpl) { setFlatlayTemplateMode("auto"); return; }
    const detectedSkuType = files.length >= 2 ? "multi" : "single";
    if (tmpl.shoot_type !== heroFlatlayMode || tmpl.sku_type !== detectedSkuType) {
      setFlatlayTemplateMode("auto");
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [files.length, heroFlatlayMode]);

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
    if (type === "hero" && heroFlatlayMode === "none" && refFiles.length === 0) return toast.warning("主图任务请上传 1 张参考模板图");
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
      const selectedModelId: number | null | undefined = modelMode === "none" ? null : modelMode === "auto" ? undefined : Number(modelMode);
      const selectedFlatlayTemplateId: number | null | undefined =
        flatlayTemplateMode === "none" ? null :
        flatlayTemplateMode === "auto" ? undefined :
        Number(flatlayTemplateMode);
      const heroSettings = type === "hero" ? {
        hero_mode: "template_reference",
        ...(heroFlatlayMode !== "none" ? {
          hero_flatlay_mode: "only",
          hero_flatlay_plan: heroFlatlayMode === "hanger" ? "B" : "A",
        } : {}),
      } : {};
      const task = await api.createTask({
        type,
        title: productName,
        upload_ids: uploads,
        model_profile_id: selectedModelId,
        model_mode: selectedModelId === null ? "none" : "auto",
        flatlay_template_id: selectedFlatlayTemplateId,
        flatlay_mode: selectedFlatlayTemplateId === null ? "none" : "auto",
        settings: {
          floors_count: floorsCount,
          aspect_ratio: aspect === "智能规划" ? "" : aspect,
          resolution,
          language: "中文",
          platform,
          extra: designReq,
          product_info: productInfo,
          reference_ids: refUploads,
          ...heroSettings,
        },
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
          新建
          <span className="mx-1 px-2 py-0.5 rounded-md text-xs font-semibold bg-gradient-to-br from-[#4158d0] to-[#c850c0] text-white">
            {typeLabel}
          </span>
          任务，填写商品信息后 AI 开始生成方案
        </div>
      </div>

      {/* 表单滚动区 */}
      <div className="flex-1 overflow-y-auto px-4 py-4">
        <div className="dd-card p-4 space-y-4">
          <Field label="模特 / 图片风格">
            <div className="space-y-3 rounded-xl border border-[rgba(65,88,208,0.22)] bg-[#f7f8ff] p-3">
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => { setModelMode("auto"); setHeroFlatlayMode("none"); }}
                  className={`rounded-xl border p-3 text-left transition ${modelMode === "auto" && heroFlatlayMode === "none" ? "border-[#756aff] bg-white shadow-sm" : "border-[rgba(65,88,208,0.14)] bg-white/60 hover:bg-white"}`}
                >
                  <div className="text-sm font-semibold text-neutral-800">自动默认模特</div>
                  <div className="mt-1 text-[11px] text-neutral-500">使用模特库里标记为默认的模特</div>
                </button>
                <button
                  type="button"
                  onClick={() => { setModelMode("none"); setHeroFlatlayMode("none"); }}
                  className={`rounded-xl border p-3 text-left transition ${modelMode === "none" && heroFlatlayMode === "none" ? "border-[#756aff] bg-white shadow-sm" : "border-[rgba(65,88,208,0.14)] bg-white/60 hover:bg-white"}`}
                >
                  <div className="text-sm font-semibold text-neutral-800">不使用固定模特</div>
                  <div className="mt-1 text-[11px] text-neutral-500">保留原图人物或由 AI 自然生成</div>
                </button>
                {type === "hero" && (
                  <>
                    <button
                      type="button"
                      onClick={() => { setHeroFlatlayMode("flatlay"); setModelMode("none"); }}
                      className={`rounded-xl border p-3 text-left transition ${heroFlatlayMode === "flatlay" ? "border-[#756aff] bg-white shadow-sm" : "border-[rgba(65,88,208,0.14)] bg-white/60 hover:bg-white"}`}
                    >
                      <div className="text-sm font-semibold text-neutral-800">平铺图</div>
                      <div className="mt-1 text-[11px] text-neutral-500">正上方俯拍平铺，全部无人物</div>
                    </button>
                    <button
                      type="button"
                      onClick={() => { setHeroFlatlayMode("hanger"); setModelMode("none"); }}
                      className={`rounded-xl border p-3 text-left transition ${heroFlatlayMode === "hanger" ? "border-[#756aff] bg-white shadow-sm" : "border-[rgba(65,88,208,0.14)] bg-white/60 hover:bg-white"}`}
                    >
                      <div className="text-sm font-semibold text-neutral-800">挂拍图</div>
                      <div className="mt-1 text-[11px] text-neutral-500">自然垂挂展示，全部无人物</div>
                    </button>
                  </>
                )}
              </div>

              {heroFlatlayMode !== "none" && (
                <div className="space-y-2 pt-1">
                  <div className="text-[11px] font-semibold text-neutral-600">风格模板</div>
                  {files.length === 0 ? (
                    <div className="rounded-lg bg-white/70 px-3 py-2 text-xs text-neutral-500">
                      请先上传商品图，系统会自动匹配{heroFlatlayMode === "hanger" ? "挂拍" : "平铺"}模板
                    </div>
                  ) : (() => {
                    const detectedSkuType = files.length >= 2 ? "multi" : "single";
                    const shootMatched = flatlayTemplates.filter((t) => t.shoot_type === heroFlatlayMode);
                    const primaryTemplates = shootMatched.filter((t) => t.sku_type === detectedSkuType);
                    const secondaryTemplates = shootMatched.filter((t) => t.sku_type !== detectedSkuType);
                    const skuLabel = detectedSkuType === "multi" ? "多SKU" : "单SKU";
                    const otherLabel = detectedSkuType === "multi" ? "单SKU" : "多SKU";

                    function TemplateCard({ tmpl }: { tmpl: (typeof flatlayTemplates)[0] }) {
                      const active = flatlayTemplateMode === String(tmpl.id);
                      return (
                        <button
                          type="button"
                          onClick={() => setFlatlayTemplateMode(String(tmpl.id))}
                          className={`flex items-center gap-2 rounded-xl border p-2 text-left transition ${active ? "border-[#756aff] bg-white shadow-sm" : "border-[rgba(65,88,208,0.14)] bg-white/60 hover:bg-white"}`}
                        >
                          <div className="flex -space-x-2">
                            {tmpl.reference_image_ids.slice(0, 2).map((id) => (
                              <img key={id} src={api.apiUrl(`/uploads/${id}`)} className="h-10 w-10 rounded-lg border border-white object-cover" alt={tmpl.name} />
                            ))}
                          </div>
                          <div className="min-w-0 flex-1">
                            <div className="truncate text-xs font-semibold text-neutral-800">{tmpl.name}</div>
                            <div className="mt-0.5 text-[10px] text-neutral-500">{tmpl.is_default ? "默认" : `${tmpl.reference_image_ids.length} 张参考图`}</div>
                          </div>
                        </button>
                      );
                    }

                    return (
                      <>
                        {shootMatched.length === 0 ? (
                          <div className="rounded-lg bg-white/70 px-3 py-2 text-xs text-neutral-500">
                            还没有{heroFlatlayMode === "hanger" ? "挂拍" : "平铺"}模板。请先到顶部「平铺模板库」上传风格参考图。
                          </div>
                        ) : (
                          <>
                            {primaryTemplates.length > 0 && (
                              <div>
                                <div className="text-[10px] text-neutral-400 mb-1.5">
                                  检测到 {files.length} 张图 · {skuLabel}模板（推荐）
                                </div>
                                <div className="grid grid-cols-2 gap-2">
                                  {primaryTemplates.map((tmpl) => <TemplateCard key={tmpl.id} tmpl={tmpl} />)}
                                </div>
                              </div>
                            )}
                            {secondaryTemplates.length > 0 && (
                              <details className="mt-0.5">
                                <summary className="text-[10px] text-neutral-400 cursor-pointer select-none">
                                  {otherLabel}模板（{secondaryTemplates.length}）
                                </summary>
                                <div className="grid grid-cols-2 gap-2 mt-1.5">
                                  {secondaryTemplates.map((tmpl) => <TemplateCard key={tmpl.id} tmpl={tmpl} />)}
                                </div>
                              </details>
                            )}
                          </>
                        )}
                        <div className="text-[11px] text-neutral-500">
                          {flatlayTemplateMode === "auto"
                            ? "自动使用对应分类默认模板"
                            : flatlayTemplateMode === "none"
                            ? "不使用模板"
                            : `已选：${flatlayTemplates.find((t) => String(t.id) === flatlayTemplateMode)?.name || "指定模板"}`}
                        </div>
                      </>
                    );
                  })()}
                </div>
              )}

              {heroFlatlayMode === "none" && (
                <>
                  {modelProfiles.length > 0 ? (
                    <div className="grid grid-cols-2 gap-2">
                      {modelProfiles.map((profile) => {
                        const active = modelMode === String(profile.id);
                        return (
                          <button
                            key={profile.id}
                            type="button"
                            onClick={() => { setModelMode(String(profile.id)); setHeroFlatlayMode("none"); }}
                            className={`flex items-center gap-2 rounded-xl border p-2 text-left transition ${active ? "border-[#756aff] bg-white shadow-sm" : "border-[rgba(65,88,208,0.14)] bg-white/60 hover:bg-white"}`}
                          >
                            <div className="flex -space-x-2">
                              {profile.reference_image_ids.slice(0, 2).map((id) => (
                                <img key={id} src={api.apiUrl(`/uploads/${id}`)} className="h-10 w-10 rounded-lg border border-white object-cover" alt={profile.name} />
                              ))}
                            </div>
                            <div className="min-w-0 flex-1">
                              <div className="truncate text-xs font-semibold text-neutral-800">{profile.name}</div>
                              <div className="mt-0.5 text-[10px] text-neutral-500">{profile.is_default ? "默认模特" : `${profile.reference_image_ids.length} 张参考图`}</div>
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="rounded-lg bg-white/70 px-3 py-2 text-xs text-neutral-500">
                      还没有模特。请先到顶部「我的模特库」上传固定模特，或暂时选择不使用固定模特。
                    </div>
                  )}
                  <div className="text-[11px] text-neutral-500">
                    当前选择：{modelMode === "auto" ? "自动默认模特" : modelMode === "none" ? "不使用固定模特" : selectedModel?.name || "指定模特"}
                  </div>
                </>
              )}
            </div>
          </Field>

          <Field label="商品名称" required>
            <input
              value={productName}
              onChange={(e) => setProductName(e.target.value)}
              placeholder="请输入商品名称"
              className="dd-input w-full"
            />
          </Field>

          <Field label="商品图(支持拖拽或点击上传)" required>
            {heroFlatlayMode !== "none" && (
              <div className="mb-2 rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-[11px] text-amber-700 leading-relaxed">
                <span className="font-medium">拍摄建议：</span>将衣服平铺在白色或浅灰色背景上（白纸/白板均可），从正上方或斜45°拍摄，确保印花和正面设计细节清晰可见。背景越干净，换图效果越好。
              </div>
            )}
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

          {type !== "hero" && (
            <Field label="商品信息">
              <textarea
                value={productInfo}
                onChange={(e) => setProductInfo(e.target.value)}
                rows={2}
                placeholder="如:女童装家居服,纯棉,90-140 码"
                className="w-full rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] p-2.5 text-sm focus:outline-none focus:border-[#756aff] focus:bg-white"
              />
            </Field>
          )}

          <Field label={type === "hero" ? "补充要求(选填)" : "设计要求"}>
            <textarea
              value={designReq}
              onChange={(e) => setDesignReq(e.target.value)}
              rows={2}
              placeholder={type === "hero" ? "可不填,AI 会根据参考图模板和商品图先推断" : "如:使用原图模特,突出柔软质感"}
              className="w-full rounded-lg border border-[rgba(65,88,208,0.3)] bg-[#f0f2ff] p-2.5 text-sm focus:outline-none focus:border-[#756aff] focus:bg-white"
            />
          </Field>

          {type === "hero" && heroFlatlayMode === "none" && (
            <div className="rounded-xl border border-[rgba(65,88,208,0.22)] bg-[#f7f8ff] p-3 space-y-3">
              <div>
                <div className="text-sm font-semibold text-neutral-800">主图专属策略</div>
                <div className="text-[11px] text-neutral-500 mt-0.5">这些选项会直接进入主图方案和生成 prompt</div>
              </div>
              <Field label="主图强卖点">
                <input
                  value={heroSellingPoints}
                  onChange={(e) => setHeroSellingPoints(e.target.value)}
                  placeholder="如:A 类安全、不起球"
                  className="dd-input w-full"
                />
              </Field>
              <div className="grid grid-cols-2 gap-3">
                <Field label="首图策略">
                  <Select value={heroFirstImageStyle} onChange={setHeroFirstImageStyle} options={["白底商品图","轻场景商品图","强卖点海报"]} />
                </Field>
                <Field label="模特策略">
                  <Select value={heroModelRequirement} onChange={setHeroModelRequirement} options={["自动","必须有模特","不要真人脸","不要模特"]} />
                </Field>
                <Field label="文字强度">
                  <Select value={heroTextLevel} onChange={setHeroTextLevel} options={["无文字","少量短句","强卖点文字"]} />
                </Field>
              </div>
              <Field label="视觉禁区">
                <input
                  value={heroVisualTaboo}
                  onChange={(e) => setHeroVisualTaboo(e.target.value)}
                  placeholder="如:不要贴纸、不要竞品色、不要真人脸"
                  className="dd-input w-full"
                />
              </Field>
            </div>
          )}

          <div className="grid grid-cols-2 gap-3">
            <Field label={type === "hero" ? "主图数量" : type === "replica" ? "复刻数量" : "楼层数量"}>
              <Select value={String(floorsCount)} onChange={(v) => setFloorsCount(Number(v))} options={["3","4","5","6","7","8","10"]} />
            </Field>
            <Field label="图片比例">
              <Select value={aspect} onChange={setAspect} options={type === "hero" ? ["1:1","3:4","4:3","9:16","16:9","智能规划"] : ["智能规划","9:16","3:4","1:1","4:3","16:9"]} />
            </Field>
            <Field label="图片分辨率">
              <Select value={resolution} onChange={setResolution} options={["标准","高清"]} suffix={resolution==="高清"?"更清晰":"更快"} />
            </Field>
            <Field label="平台类型">
              <Select value={platform} onChange={setPlatform} options={["淘宝","天猫","抖店","拼多多","京东","小红书","TikTok"]} />
            </Field>
          </div>

          <Field label={type === "replica" ? "参考图(复刻必填)" : type === "hero" ? (heroFlatlayMode !== "none" ? "参考模板图(选填)" : "参考模板图(主图必填)") : "参考图(选填)"}>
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
              <div className="text-[10px] text-neutral-400">{type === "hero" ? (heroFlatlayMode !== "none" ? "可选，不上传则纯 AI 构图" : "上传想参考的爆款主图,AI 会先拆模板") : "≤20MB,建议上传历史转化效果好的详情页"}</div>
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
          {type !== "hero" ? "提交后 AI 会反推商品信息,并引导你完善 → 输出 3 套方案供选择" : heroFlatlayMode === "flatlay" ? "提交后 AI 直接生成平铺商品图，无需参考模板" : heroFlatlayMode === "hanger" ? "提交后 AI 直接生成挂拍商品图，无需参考模板" : "提交后 AI 会按参考图布局生成,只引导你确认图上文字和文字样式"}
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
