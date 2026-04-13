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

      type SkuPipelineResult = {
        skuId: string;
        uploadedUrl: string;
        tryOnUrl: string;
        sceneUrl: string;
      };

      const skuResults: (SkuPipelineResult | null)[] = [];

      const processOneSku = async (
        i: number
      ): Promise<SkuPipelineResult | null> => {
        const sku = pendingSkus[i];
        const model = getModelForGender(sku.gender);
        const modelServerUrl = uploadedModelUrlsRef.current[model.id];
        const bgUrl = bgPool[i % bgPool.length];

        try {
          updateSku(sku.id, { status: "processing", progress: 0 });

          // 3a: Upload original SKU image
          setGlobalStatus(
            `上传 SKU 原图: ${sku.file.name} (${i + 1}/${totalSkus})`
          );
          const uploadResult = await uploadFile(sku.file, "skus");
          updateSku(sku.id, { progress: 10 });

          // 3b: AI try-on (use original image directly, skip white-bg preprocessing)
          setGlobalStatus(
            `试穿生成: ${sku.file.name} (${i + 1}/${totalSkus})`
          );
          const tryOnResult = await tryOn(
            modelServerUrl,
            uploadResult.url,
            selectedCategory
          );
          updateSku(sku.id, { tryOnUrl: tryOnResult.url, progress: 50 });

          // 3c: AI scene composition — pass model photo as face anchor
          setGlobalStatus(
            `SKU 场景图: ${sku.file.name} (${i + 1}/${totalSkus})`
          );
          const jimengResult = await jimengCompose({
            tryon_image_url: tryOnResult.url,
            ref_image_url: bgUrl,
            model_image_url: modelServerUrl,
            clothing_desc: categoryLabels[selectedCategory],
          });
          updateSku(sku.id, { progress: 70 });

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
          const msg = err instanceof Error ? err.message : "生成失败";
          console.error(`SKU ${sku.file.name} failed:`, err);
          updateSku(sku.id, { status: "error", error: msg, progress: 0 });
          return null;
        }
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
      successResults.forEach((r) => {
        updateSku(r.skuId, { status: "done", progress: 100 });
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
          <Progress value={globalProgress} className="h-2" />
          <div className="flex items-center gap-1.5">
            <Loader2 className="w-3 h-3 text-indigo-500 animate-spin" />
            <p className="text-xs text-indigo-600">{globalStatus}</p>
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
