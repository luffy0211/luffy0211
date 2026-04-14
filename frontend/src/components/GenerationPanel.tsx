"use client";

import { useRef } from "react";
import { useAppStore } from "@/lib/store";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Zap,
  Square,
  LayoutGrid,
  Loader2,
  Tag,
  User,
} from "lucide-react";
import {
  uploadFile,
  tryOn,
  jimengCompose,
  jimengSkuWhite,
  composeHeroMain,
  getFullUrl,
} from "@/lib/api";
import type { SkuCategory } from "@/types";

const categoryLabels: Record<SkuCategory, string> = {
  tops: "上装",
  bottoms: "下装",
  suits: "套装",
  homewear: "家居服",
  dresses: "裙子",
};

export function GenerationPanel() {
  const skus = useAppStore((s) => s.skus);
  const models = useAppStore((s) => s.models);
  const selectedCategory = useAppStore((s) => s.selectedCategory);
  const setCategory = useAppStore((s) => s.setCategory);
  const backgrounds = useAppStore((s) => s.backgrounds);
  const selectedBgIds = useAppStore((s) => s.selectedBgIds);
  const isGenerating = useAppStore((s) => s.isGenerating);
  const setGenerating = useAppStore((s) => s.setGenerating);
  const globalProgress = useAppStore((s) => s.globalProgress);
  const setGlobalProgress = useAppStore((s) => s.setGlobalProgress);
  const globalStatus = useAppStore((s) => s.globalStatus);
  const setGlobalStatus = useAppStore((s) => s.setGlobalStatus);
  const updateSku = useAppStore((s) => s.updateSku);
  const setBatchResult = useAppStore((s) => s.setBatchResult);

  // Cache uploaded model URLs by model id
  const uploadedModelUrlsRef = useRef<Record<string, string>>({});

  const pendingSkus = skus.filter((s) => s.status === "pending");
  const selectedBgs = backgrounds.filter((b) => selectedBgIds.includes(b.id));

  const canGenerate = pendingSkus.length > 0 && selectedBgs.length > 0;

  const getModelForGender = (gender: "male" | "female") => {
    return models.find((m) => m.gender === gender)!;
  };

  const ensureModelUploaded = async (model: { id: string; url: string }) => {
    if (uploadedModelUrlsRef.current[model.id]) {
      return uploadedModelUrlsRef.current[model.id];
    }
    const resp = await fetch(model.url);
    const blob = await resp.blob();
    const ext = model.url.split(".").pop() || "jpg";
    const file = new File([blob], `${model.id}.${ext}`, { type: blob.type });
    const uploaded = await uploadFile(file, "models");
    uploadedModelUrlsRef.current[model.id] = uploaded.url;
    return uploaded.url;
  };

  const handleGenerate = async () => {
    if (!canGenerate || isGenerating) return;
    setGenerating(true);
    setGlobalProgress(0);
    setBatchResult(null);

    try {
      // Step 1: Upload needed model photos
      setGlobalStatus("上传模特照片...");
      const neededGenders = new Set(pendingSkus.map((s) => s.gender));
      for (const gender of neededGenders) {
        const model = getModelForGender(gender);
        await ensureModelUploaded(model);
      }
      setGlobalProgress(10);

      // Step 2: Background pool (多选背景 → 合并所有子场景)
      setGlobalStatus("准备背景图...");
      const bgPool: string[] = [];
      for (const bg of selectedBgs) {
        if (bg.sceneGroupId && !bg.isCrop) {
          const group = backgrounds
            .filter((b) => b.sceneGroupId === bg.sceneGroupId)
            .map((b) => b.url);
          bgPool.push(...group);
        } else {
          bgPool.push(bg.url);
        }
      }
      setGlobalProgress(15);

      // Step 3: Per-SKU pipeline (upload → try-on → scene)
      // Each SKU is isolated: one failure won't kill the batch.
      // White-bg pre-processing skipped for speed — use original image directly.
      const totalSkus = pendingSkus.length;
      const isSingleSkuMode = totalSkus === 1;

      type SkuPipelineResult = {
        skuId: string;
        uploadedUrl: string;
        tryOnUrl: string;
        sceneUrl: string;
      };

      const skuResults: (SkuPipelineResult | null)[] = [];

      if (isSingleSkuMode) {
        // ── 单 SKU 模式：1 次试穿 → 3 次场景合成（不同动作）──
        const sku = pendingSkus[0];
        const model = getModelForGender(sku.gender);
        const modelServerUrl = uploadedModelUrlsRef.current[model.id];
        const bgUrl = bgPool[0];
        const SCENE_COUNT = 3;

        try {
          updateSku(sku.id, { status: "processing", progress: 0, currentStep: "开始处理" });

          // 3a: Upload
          updateSku(sku.id, { currentStep: "上传图片", progress: 5 });
          setGlobalStatus(`${sku.file.name} - 上传图片`);
          const uploadResult = await uploadFile(sku.file, "skus");
          updateSku(sku.id, { progress: 10 });

          // 3b: Try-on (only once)
          updateSku(sku.id, { currentStep: "AI 试穿生成 (30-60s)", progress: 15 });
          setGlobalStatus(`${sku.file.name} - AI 试穿生成...`);
          const tryOnResult = await tryOn(modelServerUrl, uploadResult.url, selectedCategory);
          updateSku(sku.id, { tryOnUrl: tryOnResult.url, progress: 30 });

          // 3c: Scene composition x3 (different poses)
          for (let s = 0; s < SCENE_COUNT; s++) {
            updateSku(sku.id, {
              currentStep: `场景合成 ${s + 1}/${SCENE_COUNT} (30-60s)`,
              progress: 30 + Math.round((s / SCENE_COUNT) * 50),
            });
            setGlobalStatus(`${sku.file.name} - 场景合成 ${s + 1}/${SCENE_COUNT}...`);
            const sceneResult = await jimengCompose({
              tryon_image_url: tryOnResult.url,
              ref_image_url: bgPool[s % bgPool.length] || bgUrl,
              model_image_url: modelServerUrl,
              clothing_desc: categoryLabels[selectedCategory],
              category: selectedCategory,
            });
            skuResults.push({
              skuId: sku.id,
              uploadedUrl: uploadResult.url,
              tryOnUrl: tryOnResult.url,
              sceneUrl: sceneResult.url,
            });
            setGlobalProgress(Math.round(15 + 60 * ((s + 1) / SCENE_COUNT)));
          }

          updateSku(sku.id, { progress: 90, currentStep: "完成" });
        } catch (err) {
          const msg = err instanceof Error ? err.message : "生成失败";
          updateSku(sku.id, { status: "error", error: msg, progress: 0, currentStep: "失败" });
        }
      } else {
        // ── 多 SKU 模式（原有逻辑）──
      const processOneSku = async (
        i: number
      ): Promise<SkuPipelineResult | null> => {
        const sku = pendingSkus[i];
        const model = getModelForGender(sku.gender);
        const modelServerUrl = uploadedModelUrlsRef.current[model.id];
        const bgUrl = bgPool[i % bgPool.length];

        const MAX_RETRIES = 2;
        let lastError: Error | null = null;

        for (let attempt = 0; attempt <= MAX_RETRIES; attempt++) {
          try {
            updateSku(sku.id, { 
              status: "processing", 
              progress: 0,
              currentStep: attempt > 0 ? `重试 ${attempt}/${MAX_RETRIES}` : "开始处理",
              retryCount: attempt
            });

            // 3a: Upload original SKU image
            updateSku(sku.id, { currentStep: "上传图片", progress: 5 });
            setGlobalStatus(
              `[${i + 1}/${totalSkus}] ${sku.file.name} - 上传图片${attempt > 0 ? ` (重试 ${attempt})` : ""}`
            );
            const uploadResult = await uploadFile(sku.file, "skus");
            updateSku(sku.id, { progress: 15 });

            // 3b: AI try-on (use original image directly, skip white-bg preprocessing)
            updateSku(sku.id, { currentStep: "AI 试穿生成 (30-60s)", progress: 20 });
            setGlobalStatus(
              `[${i + 1}/${totalSkus}] ${sku.file.name} - AI 试穿生成...`
            );
            const tryOnResult = await tryOn(
              modelServerUrl,
              uploadResult.url,
              selectedCategory
            );
            updateSku(sku.id, { tryOnUrl: tryOnResult.url, progress: 55 });

            // 3c: AI scene composition — pass model photo as face anchor
            updateSku(sku.id, { currentStep: "场景合成 (30-60s)", progress: 60 });
            setGlobalStatus(
              `[${i + 1}/${totalSkus}] ${sku.file.name} - 场景合成...`
            );
            const jimengResult = await jimengCompose({
              tryon_image_url: tryOnResult.url,
              ref_image_url: bgUrl,
              model_image_url: modelServerUrl,
              clothing_desc: categoryLabels[selectedCategory],
              category: selectedCategory,
            });
            updateSku(sku.id, { progress: 90, currentStep: "完成" });

            setGlobalProgress(
              Math.round(15 + 60 * ((i + 1) / totalSkus))
            );

            return {
              skuId: sku.id,
              uploadedUrl: uploadResult.url,
              tryOnUrl: tryOnResult.url,
              sceneUrl: jimengResult.url,
            };
          } catch (err) {
            lastError = err instanceof Error ? err : new Error("生成失败");
            console.error(`SKU ${sku.file.name} attempt ${attempt + 1} failed:`, err);
            
            if (attempt < MAX_RETRIES) {
              updateSku(sku.id, { 
                currentStep: `失败，准备重试 ${attempt + 1}/${MAX_RETRIES}`,
                progress: 0 
              });
              await new Promise(resolve => setTimeout(resolve, 2000 * (attempt + 1)));
            } else {
              const msg = lastError.message;
              updateSku(sku.id, { 
                status: "error", 
                error: `失败 (已重试 ${MAX_RETRIES} 次): ${msg}`, 
                progress: 0,
                currentStep: "失败"
              });
              return null;
            }
          }
        }
        
        return null;
      };

      // Run SKU pipelines with concurrency=3 for speed
      const CONCURRENCY = 3;
      for (let start = 0; start < totalSkus; start += CONCURRENCY) {
        const batch = Array.from(
          { length: Math.min(CONCURRENCY, totalSkus - start) },
          (_, j) => processOneSku(start + j)
        );
        const batchResults = await Promise.allSettled(batch);
        for (const r of batchResults) {
          skuResults.push(r.status === "fulfilled" ? r.value : null);
        }
      }
      } // end multi-SKU mode

      // Filter out failed SKUs
      const successResults = skuResults.filter(
        (r): r is SkuPipelineResult => r !== null
      );

      if (successResults.length === 0) {
        setGlobalStatus("所有 SKU 均失败，请检查后重试");
        return;
      }

      setGlobalProgress(75);

      // Get model photo URL for face anchoring in hero generation
      const heroModelUrl =
        uploadedModelUrlsRef.current[
          getModelForGender(pendingSkus[0].gender).id
        ];

      // Step 5+6: AI hero main + white-bg image — run in PARALLEL
      // Hero main uses AI generation with face anchoring for consistency
      setGlobalStatus("生成主图 + 白底图...");
      const skuSceneUrls = successResults.map((r) => r.sceneUrl);
      const skuUploadedUrls = successResults.map((r) => r.uploadedUrl);
      const skuForWhite =
        skuUploadedUrls[
          Math.floor(Math.random() * skuUploadedUrls.length)
        ] ?? skuUploadedUrls[0];

      const [heroMainResult, whiteBgResult] = await Promise.all([
        composeHeroMain({
          scene_image_urls: skuSceneUrls,
          model_image_url: heroModelUrl,
          clothing_desc: categoryLabels[selectedCategory],
          category: selectedCategory,
          count: 4,
        }),
        jimengSkuWhite(skuForWhite),
      ]);
      setGlobalProgress(95);

      // Final result: 4 hero + 1 white-bg + N scene images
      setBatchResult({
        batchId: `batch-${Date.now()}`,
        mainImages: heroMainResult.main_images.map(getFullUrl),
        whiteBg: whiteBgResult.url ? getFullUrl(whiteBgResult.url) : null,
        skuImages: skuSceneUrls.map(getFullUrl),
        heroContext: {
          sceneImageUrls: skuSceneUrls,
          modelImageUrl: heroModelUrl,
          clothingDesc: categoryLabels[selectedCategory],
        },
      });

      // Mark successful SKUs as done
      const doneSkuIds = new Set(successResults.map((r) => r.skuId));
      pendingSkus.forEach((sku) => {
        if (doneSkuIds.has(sku.id)) {
          updateSku(sku.id, { status: "done", progress: 100 });
        }
      });

      const failedCount = totalSkus - successResults.length;
      setGlobalProgress(100);
      setGlobalStatus(
        failedCount > 0
          ? `生成完成! (${successResults.length} 成功, ${failedCount} 失败)`
          : "生成完成!"
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : "生成失败";
      setGlobalStatus(`错误: ${msg}`);
      pendingSkus.forEach((sku) => {
        if (sku.status !== "done" && sku.status !== "error") {
          updateSku(sku.id, { status: "error", error: msg });
        }
      });
    } finally {
      setGenerating(false);
    }
  };

  const doneCount = skus.filter((s) => s.status === "done").length;
  const errorCount = skus.filter((s) => s.status === "error").length;

  const handleRetryErrors = () => {
    skus.forEach((sku) => {
      if (sku.status === "error") {
        updateSku(sku.id, {
          status: "pending",
          error: undefined,
          progress: 0,
          transparentUrl: undefined,
          tryOnUrl: undefined,
        });
      }
    });
    setBatchResult(null);
    setGlobalProgress(0);
    setGlobalStatus("");
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <Zap className="w-4 h-4 text-indigo-500" />
        <h3 className="text-sm font-semibold text-slate-700">生成控制</h3>
      </div>

      {/* Global category selector */}
      <div className="space-y-1.5">
        <div className="flex items-center gap-1.5 text-xs text-slate-500">
          <Tag className="w-3.5 h-3.5" />
          <span>商品类目</span>
        </div>
        <Select
          value={selectedCategory}
          onValueChange={(v) => setCategory(v as SkuCategory)}
        >
          <SelectTrigger className="h-8 text-xs">
            <SelectValue>
              {(value) => categoryLabels[value as SkuCategory] ?? value}
            </SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="tops">上装</SelectItem>
            <SelectItem value="bottoms">下装</SelectItem>
            <SelectItem value="suits">套装</SelectItem>
            <SelectItem value="homewear">家居服</SelectItem>
            <SelectItem value="dresses">裙子</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <div className="space-y-1.5 text-xs text-slate-500">
        <p>SKU 待处理: {pendingSkus.length} / {skus.length}</p>
        <p>背景: {selectedBgs.length > 0 ? `已选 ${selectedBgs.length} 个` : "—"}</p>
        {doneCount > 0 && (
          <p className="text-emerald-600 font-medium">已完成: {doneCount}</p>
        )}
        {errorCount > 0 && (
          <p className="text-red-500 font-medium">失败: {errorCount}</p>
        )}
      </div>

      {selectedBgs.length === 0 && skus.length > 0 && (
        <p className="text-xs text-amber-600">请上传并选择一个背景</p>
      )}

      {isGenerating && (
        <div className="space-y-2">
          {/* Global progress */}
          <div className="flex items-center justify-between text-xs text-slate-600">
            <span>{globalStatus || "等待开始..."}</span>
            <span>{globalProgress}%</span>
          </div>
          <Progress value={globalProgress} className="h-2" />

          {/* Per-SKU progress details */}
          {pendingSkus.length > 0 && (
            <div className="mt-3 space-y-2 max-h-48 overflow-y-auto">
              {pendingSkus.map((sku) => (
                <div key={sku.id} className="text-xs bg-slate-50 rounded p-2">
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-medium truncate flex-1" title={sku.file.name}>
                      {sku.file.name}
                    </span>
                    <span className={`ml-2 ${
                      sku.status === "done" ? "text-green-600" :
                      sku.status === "error" ? "text-red-600" :
                      sku.status === "processing" ? "text-blue-600" :
                      "text-slate-400"
                    }`}>
                      {sku.status === "done" ? "✓ 完成" :
                       sku.status === "error" ? "✗ 失败" :
                       sku.status === "processing" ? "⟳ 处理中" :
                       "等待"}
                    </span>
                  </div>
                  {sku.status === "processing" && (
                    <>
                      <div className="flex items-center justify-between text-[10px] text-slate-500 mb-1">
                        <span>{sku.currentStep || "处理中..."}</span>
                        <span>{sku.progress}%</span>
                      </div>
                      <Progress value={sku.progress} className="h-1" />
                    </>
                  )}
                  {sku.status === "error" && sku.error && (
                    <div className="text-[10px] text-red-600 mt-1">
                      {sku.error}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          <div className="flex items-center gap-1.5">
            <Loader2 className="w-3 h-3 text-indigo-500 animate-spin" />
            <p className="text-xs text-indigo-600">处理中...</p>
          </div>
        </div>
      )}

      <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 space-y-2">
        <p className="text-xs font-medium text-slate-600">将生成：</p>
        <div className="space-y-1 text-xs text-slate-500">
          <div className="flex items-center gap-2">
            <LayoutGrid className="w-3.5 h-3.5" />
            <span>4 张主图（AI 场景合成）</span>
          </div>
          <div className="flex items-center gap-2">
            <Square className="w-3.5 h-3.5" />
            <span>1 张 AI 白底图</span>
          </div>
          <div className="flex items-center gap-2">
            <User className="w-3.5 h-3.5" />
            <span>{pendingSkus.length} 张 SKU 模特上身图</span>
          </div>
        </div>
      </div>

      <Button
        className="w-full bg-gradient-to-r from-indigo-500 to-purple-500 hover:from-indigo-600 hover:to-purple-600 text-white shadow-md transition-all duration-200"
        onClick={handleGenerate}
        disabled={!canGenerate || isGenerating}
      >
        {isGenerating ? (
          <span className="flex items-center gap-2">
            <Loader2 className="w-4 h-4 animate-spin" />
            生成中...
          </span>
        ) : (
          `开始生成 (${pendingSkus.length} 个 SKU)`
        )}
      </Button>

      {errorCount > 0 && !isGenerating && (
        <Button className="w-full" variant="outline" onClick={handleRetryErrors}>
          重试失败项 ({errorCount})
        </Button>
      )}
    </div>
  );
}
