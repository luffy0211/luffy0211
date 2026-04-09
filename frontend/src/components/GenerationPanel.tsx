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
  ImageIcon,
  Square,
  LayoutGrid,
  Loader2,
  Tag,
  User,
} from "lucide-react";
import {
  uploadFile,
  removeBg,
  tryOn,
  jimengCompose,
  composeWhiteBg,
  composeMainLayout,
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
  const selectedBgId = useAppStore((s) => s.selectedBgId);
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
  const selectedBg = backgrounds.find((b) => b.id === selectedBgId);

  const canGenerate = pendingSkus.length > 0 && selectedBg;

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

      // Step 2: Background pool (子场景轮换)
      setGlobalStatus("准备背景图...");
      let bgPool: string[];
      if (selectedBg!.sceneGroupId && !selectedBg!.isCrop) {
        // 选中原图 → 轮换该组所有子场景
        bgPool = backgrounds
          .filter((b) => b.sceneGroupId === selectedBg!.sceneGroupId)
          .map((b) => b.url);
      } else {
        bgPool = [selectedBg!.url];
      }
      setGlobalProgress(15);

      // Step 3: For each SKU: remove bg → try-on (using gender-matched model)
      const totalSkus = pendingSkus.length;
      const tryOnUrls: string[] = [];
      const transparentUrls: string[] = [];

      for (let i = 0; i < totalSkus; i++) {
        const sku = pendingSkus[i];
        const model = getModelForGender(sku.gender);
        const modelServerUrl = uploadedModelUrlsRef.current[model.id];
        updateSku(sku.id, { status: "processing", progress: 0 });

        setGlobalStatus(`去背景: ${sku.file.name} (${i + 1}/${totalSkus})`);
        const bgResult = await removeBg(sku.file);
        const transparentPath = bgResult.url;
        transparentUrls.push(transparentPath);
        updateSku(sku.id, { transparentUrl: transparentPath, progress: 20 });

        setGlobalStatus(
          `试穿生成: ${sku.file.name} (${i + 1}/${totalSkus}) — 等待 Kling API...`
        );
        const tryOnResult = await tryOn(
          modelServerUrl,
          transparentPath,
          selectedCategory
        );
        tryOnUrls.push(tryOnResult.url);
        updateSku(sku.id, { tryOnUrl: tryOnResult.url, progress: 50 });

        setGlobalProgress(Math.round(15 + 35 * ((i + 1) / totalSkus)));
      }

      // Step 4: 即梦场景合成 — 每个 SKU 用不同子场景背景
      const skuSceneUrls: string[] = [];
      for (let i = 0; i < totalSkus; i++) {
        const bgUrl = bgPool[i % bgPool.length];
        setGlobalStatus(
          `SKU 场景图: ${i + 1}/${totalSkus} — 等待即梦 AI...`
        );
        const jimengResult = await jimengCompose({
          tryon_image_url: tryOnUrls[i],
          ref_image_url: bgUrl,
          clothing_desc: categoryLabels[selectedCategory],
        });
        skuSceneUrls.push(jimengResult.url);
        updateSku(pendingSkus[i].id, { progress: 70 });
        setGlobalProgress(Math.round(50 + 25 * ((i + 1) / totalSkus)));
      }

      // Step 5: 4 张主图 — 本地排版（左大右二小 + 浅米色底）
      setGlobalStatus("排版主图（抠图 + 布局合成）...");
      const mainResult = await composeMainLayout({
        scene_image_urls: skuSceneUrls,
        count: 4,
      });
      setGlobalProgress(85);

      // Step 6: 1 张白底图
      setGlobalStatus("生成白底图...");
      const randomTransparent =
        transparentUrls[Math.floor(Math.random() * transparentUrls.length)];
      const whiteBgResult = await composeWhiteBg(randomTransparent);
      setGlobalProgress(95);

      // 最终结果: 4 主图 + 1 白底 + N SKU 场景图
      setBatchResult({
        batchId: mainResult.batch_id,
        mainImages: mainResult.main_images.map(getFullUrl),
        whiteBg: whiteBgResult.url ? getFullUrl(whiteBgResult.url) : null,
        skuImages: skuSceneUrls.map(getFullUrl),
      });

      pendingSkus.forEach((sku) => {
        updateSku(sku.id, { status: "done", progress: 100 });
      });

      setGlobalProgress(100);
      setGlobalStatus("生成完成!");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "生成失败";
      setGlobalStatus(`错误: ${msg}`);
      pendingSkus.forEach((sku) => {
        if (sku.status !== "done") {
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
        <p>背景: {selectedBg ? selectedBg.label : "—"}</p>
        {doneCount > 0 && (
          <p className="text-emerald-600 font-medium">已完成: {doneCount}</p>
        )}
        {errorCount > 0 && (
          <p className="text-red-500 font-medium">失败: {errorCount}</p>
        )}
      </div>

      {!selectedBg && skus.length > 0 && (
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
            <span>4 张主图（左大右小排版）</span>
          </div>
          <div className="flex items-center gap-2">
            <Square className="w-3.5 h-3.5" />
            <span>1 张白底图</span>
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
