"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import { Link2, CheckSquare, DollarSign, Send, Plus, Trash2, Loader2 } from "lucide-react";
import { StepIndicator, type StepDef } from "@/components/workflow/step-indicator";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { ProductImage } from "@/components/products/product-image";
import { createCrawlTask, getTask, createUploadTask } from "@/lib/api/tasks";
import { listProducts } from "@/lib/api/products";
import { useShopAccounts } from "@/hooks/use-shop-accounts";
import {
  activeAccountsForPlatform,
  collectLoginPlatformLabel,
  crawlCollectLoginPlatform,
} from "@/lib/platform-login";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";
import type { Product, ShopAccount, TaskItem } from "@/lib/types";

const STEPS: StepDef[] = [
  { label: "采集", sublabel: "输入商品URL", icon: Link2 },
  { label: "选品", sublabel: "勾选商品", icon: CheckSquare },
  { label: "定价", sublabel: "平台/尺码价格", icon: DollarSign },
  { label: "上架", sublabel: "确认分发", icon: Send },
];

const SIZES = ["80", "90", "100", "110", "120", "130", "140", "150"];

const PLATFORM_OPTIONS = [
  { code: "doudian", label: "抖店" },
  { code: "xhs", label: "小红书" },
  { code: "shipinhao", label: "视频号" },
  { code: "pinduoduo", label: "拼多多" },
  { code: "qianniu", label: "千牛" },
];

interface PricingRow {
  id: number;
  platform: string;
  accountId: string;
  prices: Record<string, string>; // size → price string
}

type ManualWorkflowProduct = Product & { size?: string };

let rowIdCounter = 0;

export default function ManualWorkflowPage() {
  const [currentStep, setCurrentStep] = useState(1);
  const [completedSteps, setCompletedSteps] = useState<Set<number>>(new Set());

  // Step 1 state
  const [urls, setUrls] = useState("");
  const [source, setSource] = useState("auto");
  const [crawling, setCrawling] = useState(false);
  const [crawlTaskId, setCrawlTaskId] = useState<number | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Step 2 state
  const [products, setProducts] = useState<ManualWorkflowProduct[]>([]);
  const [productIds, setProductIds] = useState<number[]>([]);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [loadingProducts, setLoadingProducts] = useState(false);

  // Step 3 state
  const [pricingRows, setPricingRows] = useState<PricingRow[]>([]);

  // Step 4 state
  const [uploading, setUploading] = useState(false);
  const [runInBackground, setRunInBackground] = useState(false);
  const { data: shopAccounts } = useShopAccounts();
  const crawlUrlList = urls.split(/\s+/).map((s) => s.trim()).filter(Boolean);
  const collectLoginPlatform = crawlCollectLoginPlatform(source, crawlUrlList);
  const hasCollectLogin =
    !collectLoginPlatform ||
    activeAccountsForPlatform(shopAccounts, collectLoginPlatform, "collect").length > 0;
  const missingCollectLoginLabel = collectLoginPlatform
    ? collectLoginPlatformLabel(collectLoginPlatform)
    : "";
  const configuredPricingRows = pricingRows.filter((r) => r.platform && r.accountId);
  const rowHasActiveListingAccount = useCallback(
    (row: PricingRow) =>
      Boolean(
          row.platform &&
          row.accountId &&
          activeAccountsForPlatform(shopAccounts, row.platform, "listing").some(
            (account) => account.id === Number(row.accountId),
          ),
      ),
    [shopAccounts],
  );
  const hasInvalidPricingAccount = configuredPricingRows.some((row) => !rowHasActiveListingAccount(row));
  const canUpload = configuredPricingRows.length > 0 && !hasInvalidPricingAccount;

  // Restore from sessionStorage
  useEffect(() => {
    const step = sessionStorage.getItem("mw_step");
    const taskId = sessionStorage.getItem("mw_task_id");
    const prodIds = sessionStorage.getItem("mw_product_ids");
    const selIds = sessionStorage.getItem("mw_selected_ids");
    const rows = sessionStorage.getItem("mw_pricing_rows");
    if (step) setCurrentStep(Number(step));
    if (taskId) setCrawlTaskId(Number(taskId));
    if (prodIds) setProductIds(JSON.parse(prodIds));
    if (selIds) setSelectedIds(new Set(JSON.parse(selIds)));
    if (rows) setPricingRows(JSON.parse(rows));
  }, []);

  // Persist
  useEffect(() => { sessionStorage.setItem("mw_step", String(currentStep)); }, [currentStep]);
  useEffect(() => {
    if (crawlTaskId) sessionStorage.setItem("mw_task_id", String(crawlTaskId));
  }, [crawlTaskId]);
  useEffect(() => {
    sessionStorage.setItem("mw_product_ids", JSON.stringify(productIds));
  }, [productIds]);
  useEffect(() => {
    sessionStorage.setItem("mw_selected_ids", JSON.stringify([...selectedIds]));
  }, [selectedIds]);
  useEffect(() => {
    sessionStorage.setItem("mw_pricing_rows", JSON.stringify(pricingRows));
  }, [pricingRows]);

  const markComplete = useCallback(
    (step: number) => setCompletedSteps((p) => new Set([...p, step])),
    [],
  );

  // Cleanup poll on unmount
  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  // Step 1: create crawl task
  async function handleStartCrawl() {
    if (crawlUrlList.length === 0) return toast.error("请输入至少一个商品 URL");
    if (!hasCollectLogin) {
      return toast.error(`请先在账号管理登录 ${missingCollectLoginLabel} 采集账号`);
    }
    setCrawling(true);
    try {
      const task = await createCrawlTask({
        urls: crawlUrlList,
        source: source === "auto" ? undefined : source,
        browser_mode: runInBackground ? "hidden" : "foreground",
      });
      setCrawlTaskId(task.id);
      toast.success("采集任务已创建，等待完成…");

      // Poll until done
      pollRef.current = setInterval(async () => {
        try {
          const t = await getTask(task.id);
          if (t.status === "done") {
            clearInterval(pollRef.current!);
            const ids = (t.items ?? []).map((it: TaskItem) => it.product_id).filter(Boolean) as number[];
            setProductIds(ids);
            setCrawling(false);
            toast.success(`采集完成，共 ${ids.length} 个商品`);
            markComplete(1);
            setCurrentStep(2);
          } else if (t.status === "failed" || t.status === "cancelled") {
            clearInterval(pollRef.current!);
            setCrawling(false);
            toast.error(`采集${t.status === "failed" ? "失败" : "已取消"}`);
          }
        } catch {
          // keep polling
        }
      }, 2000);
    } catch (err) {
      setCrawling(false);
      toast.error(err instanceof Error ? err.message : "创建失败");
    }
  }

  // Step 2: load products when entering
  const loadedRef = useRef(false);
  useEffect(() => {
    if (currentStep !== 2 || productIds.length === 0 || loadedRef.current) return;
    loadedRef.current = true;
    setLoadingProducts(true);
    listProducts({ page: 1, page_size: 100 })
      .then((res) => {
        const matched = res.items.filter((p) => productIds.includes(p.id));
        if (matched.length === 0) {
          toast.error(`未找到商品（采集到 ${productIds.length} 个 ID，但列表查询未匹配），请刷新重试`);
        }
        setProducts(matched);
      })
      .catch((err) => {
        const msg = err instanceof Error ? err.message : String(err);
        toast.error(`加载商品失败: ${msg}`);
      })
      .finally(() => setLoadingProducts(false));
  }, [currentStep, productIds]);

  function retryLoadProducts() {
    loadedRef.current = false;
    setProducts([]);
    setLoadingProducts(true);
    listProducts({ page: 1, page_size: 100 })
      .then((res) => {
        setProducts(res.items.filter((p) => productIds.includes(p.id)));
      })
      .catch((err) => {
        toast.error(`加载商品失败: ${err instanceof Error ? err.message : String(err)}`);
      })
      .finally(() => setLoadingProducts(false));
  }

  function toggleProduct(id: number) {
    setSelectedIds((p) => {
      const n = new Set(p);
      if (n.has(id)) n.delete(id); else n.add(id);
      return n;
    });
  }

  function handleGoToPricing() {
    if (selectedIds.size === 0) return toast.error("请至少选择一个商品");
    markComplete(2);
    setCurrentStep(3);
  }

  // Step 3: pricing
  function addPricingRow() {
    setPricingRows((prev) => [
      ...prev,
      {
        id: ++rowIdCounter,
        platform: "",
        accountId: "",
        prices: Object.fromEntries(SIZES.map((s) => [s, ""])),
      },
    ]);
  }

  function removePricingRow(id: number) {
    setPricingRows((prev) => prev.filter((r) => r.id !== id));
  }

  function updatePricingRow(id: number, patch: Partial<PricingRow>) {
    setPricingRows((prev) =>
      prev.map((r) => (r.id === id ? { ...r, ...patch } : r)),
    );
  }

  function handleGoToConfirm() {
    const valid = pricingRows.filter((r) => r.platform && r.accountId);
    if (valid.length === 0) return toast.error("请至少添加一个平台/店铺定价");
    if (valid.some((row) => !rowHasActiveListingAccount(row))) {
      return toast.error("所选店铺登录态已失效，请重新选择已登录店铺");
    }
    for (const r of valid) {
      const hasPrice = Object.values(r.prices).some((v) => v);
      if (!hasPrice) return toast.error(`请为 ${r.platform} 填写至少一个尺码价格`);
    }
    markComplete(3);
    setCurrentStep(4);
  }

  // Step 4: upload
  async function handleUpload() {
    const valid = pricingRows.filter((r) => r.platform && r.accountId);
    if (valid.length === 0) return;
    if (valid.some((row) => !rowHasActiveListingAccount(row))) {
      return toast.error("所选店铺登录态已失效，请重新选择已登录店铺");
    }
    setUploading(true);

    // Build manual_prices map: platform_code → { account_id_str: { size: price } }
    const manualPrices: Record<string, Record<string, Record<string, number>>> = {};
    const allPlatforms: string[] = [];
    const accountIds: Record<string, number> = {};

    for (const r of valid) {
      if (!allPlatforms.includes(r.platform)) allPlatforms.push(r.platform);
      accountIds[r.platform] = Number(r.accountId);

      const sized: Record<string, number> = {};
      for (const [size, val] of Object.entries(r.prices)) {
        const n = Number(val);
        if (!isNaN(n) && n > 0) sized[size] = n;
      }
      if (!manualPrices[r.platform]) manualPrices[r.platform] = {};
      manualPrices[r.platform][r.accountId] = sized;
    }

    try {
      await createUploadTask({
        product_ids: [...selectedIds],
        platforms: allPlatforms,
        account_ids: accountIds,
        manual_prices: manualPrices,
        browser_mode: runInBackground ? "hidden" : "foreground",
      });
      toast.success(`已创建上架任务 (${selectedIds.size} 个商品 × ${allPlatforms.length} 个平台)`);
      markComplete(4);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "创建失败");
    } finally {
      setUploading(false);
    }
  }

  function handleStepClick(step: number) {
    setCurrentStep(step);
  }

  return (
    <div className="space-y-5">
      <StepIndicator
        steps={STEPS}
        currentStep={currentStep}
        completedSteps={completedSteps}
        onStepClick={handleStepClick}
      />

      {/* Step 1: Crawl */}
      {currentStep === 1 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">输入商品 URL 开始采集</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div>
              <Label>商品 URL（每行一个）</Label>
              <Textarea
                className="mt-1.5 min-h-[120px] font-mono text-xs"
                value={urls}
                onChange={(e) => setUrls(e.target.value)}
                placeholder="https://detail.tmall.com/item.htm?id=..."
                disabled={crawling}
              />
            </div>
            <div className="flex items-center gap-3">
              <div className="w-40">
                <Label>来源平台</Label>
                <Select value={source} onValueChange={setSource} disabled={crawling}>
                  <SelectTrigger className="mt-1.5">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="auto">自动识别</SelectItem>
                    <SelectItem value="tmall">天猫</SelectItem>
                    <SelectItem value="taobao">淘宝</SelectItem>
                    <SelectItem value="3e3e">3e3e</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <label className="flex items-center gap-2 self-end pb-2 text-xs text-slate-600">
                <Checkbox checked={runInBackground} onCheckedChange={(c) => setRunInBackground(!!c)} />
                后台执行
              </label>
              <div className="self-end">
                <Button
                  onClick={handleStartCrawl}
                  disabled={
                    crawling ||
                    !hasCollectLogin
                  }
                  size="sm"
                >
                  {crawling ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin mr-1" />
                      采集中…
                    </>
                  ) : (
                    "开始采集"
                  )}
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Step 2: Select Products */}
      {currentStep === 2 && (
        <>
          <Alert tone="info">
            <AlertDescription>
              采集到 {productIds.length} 个商品，勾选需要上架的
            </AlertDescription>
          </Alert>
          {loadingProducts ? (
            <div className="flex items-center justify-center py-12">
              <Loader2 className="h-6 w-6 animate-spin text-slate-400" />
            </div>
          ) : products.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-12 gap-2">
              <span className="text-sm text-slate-400">暂无商品数据</span>
              <Button variant="outline" size="sm" onClick={retryLoadProducts}>
                重新加载
              </Button>
            </div>
          ) : (
            <div className="space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                {products.map((p) => (
                  <label
                    key={p.id}
                    className={cn(
                      "flex items-center gap-3 p-3 rounded-lg border cursor-pointer transition-colors",
                      selectedIds.has(p.id)
                        ? "border-brand-300 bg-brand-50"
                        : "border-border hover:bg-slate-50",
                    )}
                  >
                    <Checkbox
                      checked={selectedIds.has(p.id)}
                      onCheckedChange={() => toggleProduct(p.id)}
                    />
                    <ProductImage
                      product={p}
                      size={56}
                      className="rounded-md shrink-0"
                    />
                    <div className="min-w-0 flex-1">
                      <p className="text-sm text-slate-700 truncate">{p.title || p.sale_title}</p>
                      <div className="flex items-center gap-2 mt-0.5">
                        <Badge tone="muted" className="text-[10px]">{p.source}</Badge>
                        {p.color && <span className="text-[11px] text-slate-400">{p.color}</span>}
                        {p.size && <span className="text-[11px] text-slate-400">{p.size}</span>}
                      </div>
                    </div>
                  </label>
                ))}
              </div>
              <div className="flex items-center justify-between pt-2">
                <span className="text-xs text-slate-500">
                  已选 {selectedIds.size} / {products.length}
                </span>
                <Button onClick={handleGoToPricing} size="sm">
                  下一步 · 设置价格
                </Button>
              </div>
            </div>
          )}
        </>
      )}

      {/* Step 3: Pricing */}
      {currentStep === 3 && (
        <div className="space-y-3">
          <Alert tone="info">
            <AlertDescription>
              已选 {selectedIds.size} 个商品。为每个平台/店铺设置尺码价格（单位：元）
            </AlertDescription>
          </Alert>

          {pricingRows.map((row) => (
            <PricingRowCard
              key={row.id}
              row={row}
              shopAccounts={shopAccounts}
              onChange={(patch) => updatePricingRow(row.id, patch)}
              onRemove={() => removePricingRow(row.id)}
            />
          ))}

          <Button onClick={addPricingRow} variant="outline" size="sm">
            <Plus className="h-3.5 w-3.5 mr-1" />
            添加平台/店铺
          </Button>

          {pricingRows.length > 0 && (
            <div className="pt-2">
              <Button onClick={handleGoToConfirm} size="sm">
                下一步 · 确认上架
              </Button>
            </div>
          )}
        </div>
      )}

      {/* Step 4: Confirm */}
      {currentStep === 4 && (
        <div className="space-y-3">
          <Card>
            <CardHeader>
              <CardTitle className="text-sm">上架确认</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="text-sm text-slate-600">
                <span className="font-medium">{selectedIds.size}</span> 个商品 ×{" "}
                <span className="font-medium">
                  {pricingRows.filter((r) => r.platform && r.accountId).length}
                </span>{" "}
                个平台/店铺
              </div>

              {pricingRows
                .filter((r) => r.platform && r.accountId)
                .map((row) => {
                  const sizesWithPrice = Object.entries(row.prices)
                    .filter(([, v]) => v)
                    .map(([s, v]) => `${s}cm ¥${v}`)
                    .join(" · ");
                  return (
                    <div
                      key={row.id}
                      className="flex items-start gap-2 p-2 rounded bg-slate-50 text-xs"
                    >
                      <Badge tone="info">{PLATFORM_OPTIONS.find((po) => po.code === row.platform)?.label || row.platform}</Badge>
                      <span className="text-slate-500">{sizesWithPrice || "未设置价格"}</span>
                    </div>
                  );
                })}

              <label className="flex items-center gap-2 text-xs text-slate-600">
                <Checkbox checked={runInBackground} onCheckedChange={(c) => setRunInBackground(!!c)} />
                后台执行
                <span className="text-slate-400">{runInBackground ? "浏览器将在屏幕外运行" : "默认前台全屏运行"}</span>
              </label>

              <Button onClick={handleUpload} disabled={uploading || !canUpload} size="sm">
                {uploading ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin mr-1" />
                    提交中…
                  </>
                ) : (
                  <>
                    <Send className="h-3.5 w-3.5 mr-1" />
                    开始上架
                  </>
                )}
              </Button>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}

function PricingRowCard({
  row,
  shopAccounts,
  onChange,
  onRemove,
}: {
  row: PricingRow;
  shopAccounts: ShopAccount[] | undefined;
  onChange: (patch: Partial<PricingRow>) => void;
  onRemove: () => void;
}) {
  const activeAccounts = activeAccountsForPlatform(shopAccounts, row.platform, "listing");

  return (
    <Card>
      <CardContent className="pt-4 space-y-3">
        <div className="flex items-center gap-3">
          <div className="w-32">
            <Label>平台</Label>
            <Select
              value={row.platform}
              onValueChange={(v) => onChange({ platform: v, accountId: "" })}
            >
              <SelectTrigger className="mt-1.5">
                <SelectValue placeholder="选择平台" />
              </SelectTrigger>
              <SelectContent>
                {PLATFORM_OPTIONS.map((po) => (
                  <SelectItem key={po.code} value={po.code}>
                    {po.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="w-40">
            <Label>店铺</Label>
              <Select
                value={row.accountId}
                onValueChange={(v) => onChange({ accountId: v })}
                disabled={!row.platform || activeAccounts.length === 0}
              >
                <SelectTrigger className="mt-1.5">
                  <SelectValue
                    placeholder={row.platform ? "选择已登录店铺" : "先选平台"}
                  />
                </SelectTrigger>
                <SelectContent>
                  {activeAccounts.map((a) => (
                    <SelectItem key={a.id} value={String(a.id)}>
                      {a.account_name}
                    </SelectItem>
                  ))}
                </SelectContent>
            </Select>
          </div>
          <div className="self-end">
            <Button
              variant="ghost"
              size="sm"
              onClick={onRemove}
              className="text-slate-400 hover:text-danger"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>

        {row.platform && row.accountId && (
          <div>
            <Label className="mb-1.5 block">尺码价格（元）</Label>
            <div className="grid grid-cols-4 sm:grid-cols-8 gap-1.5">
              {SIZES.map((size) => (
                <div key={size} className="text-center">
                  <span className="text-[10px] text-slate-400">{size}cm</span>
                  <Input
                    className="mt-0.5 h-8 text-xs text-center"
                    placeholder="-"
                    value={row.prices[size] || ""}
                    onChange={(e) =>
                      onChange({
                        prices: { ...row.prices, [size]: e.target.value },
                      })
                    }
                  />
                </div>
              ))}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
