"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  Eye,
  ImagePlus,
  Loader2,
  QrCode,
  RotateCcw,
  Send,
  Sparkles,
  StickyNote,
  Wifi,
  WifiOff,
  X as XIcon,
} from "lucide-react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useProducts } from "@/hooks/use-products";
import {
  useGenerateCopy,
  useGenerateImages,
  useNoteDraft,
  useNoteHistory,
  usePublishNote,
  useRepublishNote,
} from "@/hooks/use-notes";
import {
  useLoginShopAccount,
  useShopAccounts,
} from "@/hooks/use-shop-accounts";
import { useAgentStatus } from "@/hooks/use-devices";
import { ProductImage } from "@/components/products/product-image";
import { getProductTitle } from "@/components/products/product-utils";
import { EmptyState, ErrorState } from "@/components/jvlang/state-views";
import { getStatus as getNoteStatus } from "@/lib/api/notes";
import { formatDateTime } from "@/lib/format";
import { accountMatchesPlatform, activeAccountsForPlatform, type AccountCapability } from "@/lib/platform-login";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";
import type { NoteHistoryItem, Product } from "@/lib/types";

const NOTE_DRAFT_KEY = "jvlang:notes:draft:v1";
const NOTE_DRAFT_PREFIX = "jvlang:notes:draft:v2";

type NotePlatformCode = "xhs" | "doudian" | "qianniu";

const NOTE_PLATFORMS: { code: NotePlatformCode; label: string; description: string }[] = [
  { code: "xhs", label: "小红书", description: "创作者中心笔记" },
  { code: "doudian", label: "抖店", description: "图文运营" },
  { code: "qianniu", label: "千牛", description: "内容中心图文" },
];

type NoteDraft = {
  platform: NotePlatformCode;
  product: Product;
  generated: string[];
  refImagePreview: string;
  title: string;
  content: string;
  tagsInput: string;
  copyQuality: CopyQualityState | null;
  reviewMode: boolean;
  dryRun: boolean;
  updatedAt?: string;
};

function noteDraftIdentity(productId: number, platform: NotePlatformCode): string {
  return `${productId}:${platform}`;
}

function noteDraftStorageKey(productId: number, platform: NotePlatformCode): string {
  return `${NOTE_DRAFT_PREFIX}:${noteDraftIdentity(productId, platform)}`;
}

function parseNoteDraft(raw: string | null): Partial<NoteDraft> | null {
  if (!raw) return null;
  try {
    const draft = JSON.parse(raw) as Partial<NoteDraft>;
    return draft.product?.id ? draft : null;
  } catch {
    return null;
  }
}

function readLocalNoteDraft(productId: number, platform: NotePlatformCode): Partial<NoteDraft> | null {
  if (typeof window === "undefined") return null;
  return parseNoteDraft(localStorage.getItem(noteDraftStorageKey(productId, platform)));
}

function draftTime(value?: string): number {
  if (!value) return 0;
  const time = Date.parse(value);
  return Number.isFinite(time) ? time : 0;
}

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve((r.result as string).split(",")[1] || "");
    r.onerror = reject;
    r.readAsDataURL(file);
  });
}

function fileToDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result || ""));
    r.onerror = reject;
    r.readAsDataURL(file);
  });
}

function dataUrlToBase64(dataUrl: string): string {
  return dataUrl.startsWith("data:") ? dataUrl.split(",", 2)[1] || "" : "";
}

function platformLabel(code?: string): string {
  return NOTE_PLATFORMS.find((item) => item.code === code)?.label || code || "-";
}

function isNotePlatformCode(code?: string): code is NotePlatformCode {
  return NOTE_PLATFORMS.some((item) => item.code === code);
}

function availableNotePlatformsForProduct(product: Product | null): typeof NOTE_PLATFORMS {
  if (!product) return [];
  if (!Array.isArray(product.listed_note_platforms)) return NOTE_PLATFORMS;
  const listed = new Set(product.listed_note_platforms.filter(isNotePlatformCode));
  return NOTE_PLATFORMS.filter((item) => listed.has(item.code));
}

function publishStatusMeta(status?: string, success?: boolean): {
  label: string;
  tone: "success" | "danger" | "warning" | "info" | "muted";
} {
  const value = (status || "").toLowerCase();
  if (value === "published") return { label: "已发布", tone: "success" };
  if (value === "dry_run") return { label: "预览完成", tone: "info" };
  if (value === "pending") return { label: "待发布", tone: "warning" };
  if (value === "scheduled") return { label: "已排期", tone: "warning" };
  if (value === "failed") return { label: "失败", tone: "danger" };
  if (success) return { label: "已发布", tone: "success" };
  return { label: value || "未知", tone: "muted" };
}

function defaultNoteTags(p: Product, platform: NotePlatformCode = "xhs"): string {
  const platformTags =
    platform === "doudian"
      ? ["童装", "童装上新", "幼儿园穿搭"]
      : platform === "qianniu"
        ? ["淘宝童装", "童装上新", "幼儿园穿搭"]
        : ["童装", "上新"];
  return [p.style, p.season, p.material, ...platformTags]
    .filter(Boolean)
    .map((t) => `#${t}`)
    .join(" ");
}

const PREVIEWABLE_REF_IMAGE_TYPES = new Set([
  "image/jpeg",
  "image/png",
  "image/webp",
]);

const DEFAULT_COPY_QUALITY_MIN_SCORE = 85;

type CopyQualityState = {
  score: number;
  minScore: number;
  reasons: string[];
};

function copyQualityFromResult(result?: {
  quality_score?: number;
  min_quality_score?: number;
  quality_reasons?: string[];
} | null): CopyQualityState | null {
  if (!result) return null;
  const score = Number(result.quality_score ?? 0);
  const minScore = Number(result.min_quality_score ?? DEFAULT_COPY_QUALITY_MIN_SCORE);
  return {
    score,
    minScore,
    reasons: Array.isArray(result.quality_reasons) ? result.quality_reasons : [],
  };
}

function copyQualityPasses(quality: CopyQualityState | null): boolean {
  return Boolean(quality && quality.score >= quality.minScore);
}

function usesPlatformAutoCopy(platform: NotePlatformCode): boolean {
  return platform === "doudian";
}

function publishCapability(platform: NotePlatformCode | string = "xhs"): AccountCapability {
  return platform === "xhs" || platform === "xhs_note" || platform === "xiaohongshu"
    ? "content"
    : "listing";
}

function listedNoteShopAccountIds(product: Product | null, platform: NotePlatformCode | string): number[] {
  const key = platform === "xhs_note" || platform === "xiaohongshu" ? "xhs" : platform;
  const ids = product?.listed_note_shop_account_ids?.[key];
  return Array.isArray(ids) ? ids : [];
}

function activePublishAccountForProduct(
  accounts: Parameters<typeof activeAccountsForPlatform>[0],
  product: Product | null,
  platform: NotePlatformCode | string,
) {
  const listedIds = listedNoteShopAccountIds(product, platform);
  if (listedIds.length === 0) return undefined;
  return activeAccountsForPlatform(accounts, platform, publishCapability(platform)).find((account) =>
    listedIds.includes(account.id),
  );
}

function historyHasActiveAccount(
  accounts: Parameters<typeof activeAccountsForPlatform>[0],
  item: NoteHistoryItem,
): boolean {
  const platform = item.platform || "xhs";
  const shopAccountId = item.shop_account_id;
  if (!shopAccountId) return false;
  return activeAccountsForPlatform(accounts, platform, publishCapability(platform)).some(
    (account) => account.id === shopAccountId,
  );
}

export default function NotesPage() {
  const [platform, setPlatform] = useState<NotePlatformCode>("xhs");
  const [product, setProduct] = useState<Product | null>(null);
  const [generated, setGenerated] = useState<string[]>([]);
  const [refImageFile, setRefImageFile] = useState<File | null>(null);
  const [refImagePreview, setRefImagePreview] = useState<string>("");
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [tagsInput, setTagsInput] = useState("");
  const [copyQuality, setCopyQuality] = useState<CopyQualityState | null>(null);
  const [reviewMode, setReviewMode] = useState(false);
  const [dryRun, setDryRun] = useState(true);
  const [showQr, setShowQr] = useState(false);
  const [retryingContentId, setRetryingContentId] = useState<number | null>(null);
  const loadedDraftForRef = useRef<string | null>(null);
  const activeDraftKeyRef = useRef<string | null>(null);

  const { data: savedDraft } = useNoteDraft(product?.id ?? null, platform);
  const {
    data: history,
    isLoading: historyLoading,
    isError: historyError,
    error: historyErr,
    refetch: refetchHistory,
  } = useNoteHistory();
  const republish = useRepublishNote();
  const { data: noteAccounts, refetch: refetchNoteAccounts } = useShopAccounts();
  const { data: agentStatus } = useAgentStatus();
  const loginShopAccount = useLoginShopAccount();
  const agentOnline = agentStatus?.connected ?? false;
  const xhsAccounts = activeAccountsForPlatform(noteAccounts, "xhs", "content");
  const xhsLogin = xhsAccounts.length > 0;
  const autoCopyPlatform = usesPlatformAutoCopy(platform);
  const currentPublishAccount = activePublishAccountForProduct(noteAccounts, product, platform);
  const hasPublishLogin = Boolean(currentPublishAccount);
  const flowSubtitle = autoCopyPlatform
    ? "AI 生图 → 选商品 → 发布"
    : "AI 生图 → 视觉分析 → 文案 → 发布";
  const availableNotePlatforms = useMemo(
    () => availableNotePlatformsForProduct(product),
    [product],
  );

  useEffect(() => {
    try {
      const draft = parseNoteDraft(localStorage.getItem(NOTE_DRAFT_KEY));
      if (!draft?.product?.id) return;
      if (draft.platform && NOTE_PLATFORMS.some((p) => p.code === draft.platform)) {
        setPlatform(draft.platform);
      }
      const draftPlatform = (draft.platform || "xhs") as NotePlatformCode;
      activeDraftKeyRef.current = noteDraftIdentity(draft.product.id, draftPlatform);
      setProduct(draft.product);
      setGenerated(Array.isArray(draft.generated) ? draft.generated : []);
      setRefImageFile(null);
      setRefImagePreview(draft.refImagePreview || "");
      setTitle(draft.title || "");
      setContent(draft.content || "");
      setTagsInput(draft.tagsInput || "");
      setCopyQuality(draft.copyQuality || null);
      setReviewMode(Boolean(draft.reviewMode));
      setDryRun(draft.dryRun !== false);
      toast.info("已恢复上次笔记发布草稿");
    } catch {
      localStorage.removeItem(NOTE_DRAFT_KEY);
    }
  }, []);

  useEffect(() => {
    if (!product) return;
    if (
      availableNotePlatforms.length > 0
      && !availableNotePlatforms.some((item) => item.code === platform)
    ) {
      setPlatform(availableNotePlatforms[0].code);
      return;
    }
    const draftKey = noteDraftIdentity(product.id, platform);
    if (activeDraftKeyRef.current !== draftKey) return;
    const draft: NoteDraft = {
      platform,
      product,
      generated,
      refImagePreview,
      title,
      content,
      tagsInput,
      copyQuality,
      reviewMode,
      dryRun,
      updatedAt: new Date().toISOString(),
    };
    const serialized = JSON.stringify(draft);
    localStorage.setItem(NOTE_DRAFT_KEY, serialized);
    localStorage.setItem(noteDraftStorageKey(product.id, platform), serialized);
  }, [platform, product, availableNotePlatforms, generated, refImagePreview, title, content, tagsInput, copyQuality, reviewMode, dryRun]);

  useEffect(() => {
    if (!product || !savedDraft?.success) return;
    const draftKey = `${product.id}:${platform}`;
    if (loadedDraftForRef.current === draftKey) return;
    const localDraft = readLocalNoteDraft(product.id, platform);
    const localUpdatedAt = localDraft?.updatedAt || "";
    if (localDraft && draftTime(localUpdatedAt) >= draftTime(savedDraft.updated_at)) {
      loadedDraftForRef.current = draftKey;
      return;
    }

    const nextImages = Array.isArray(savedDraft.images) ? savedDraft.images : [];
    const nextTags = Array.isArray(savedDraft.tags) ? savedDraft.tags.join(" ") : "";
    let applied = false;

    loadedDraftForRef.current = draftKey;
    if (nextImages.length > 0) {
      setGenerated(nextImages);
      applied = true;
    }
    if (savedDraft.title) {
      setTitle(savedDraft.title);
      applied = true;
    }
    if (savedDraft.content) {
      setContent(savedDraft.content);
      applied = true;
    }
    if (nextTags) {
      setTagsInput(nextTags);
      applied = true;
    }
    setCopyQuality(copyQualityFromResult(savedDraft));
    if (applied) {
      toast.info("已加载该商品上次保存的图片和文案");
    }
  }, [platform, product, savedDraft, generated.length, title, content, tagsInput]);

  useEffect(() => {
    if (!product) return;
    const draftKey = noteDraftIdentity(product.id, platform);
    loadedDraftForRef.current = null;
    const localDraft = readLocalNoteDraft(product.id, platform);
    activeDraftKeyRef.current = draftKey;
    if (localDraft) {
      setGenerated(Array.isArray(localDraft.generated) ? localDraft.generated : []);
      setRefImageFile(null);
      setRefImagePreview(localDraft.refImagePreview || "");
      setTitle(localDraft.title || "");
      setTagsInput(localDraft.tagsInput || "");
      setContent(localDraft.content || "");
      setCopyQuality(localDraft.copyQuality || null);
      setReviewMode(Boolean(localDraft.reviewMode));
      setDryRun(localDraft.dryRun !== false);
      return;
    }
    setTitle(product.sale_title || product.title || "");
    setTagsInput(defaultNoteTags(product, platform));
    setContent("");
    setCopyQuality(null);
  }, [platform, product]);

  // Poll login state when QR is shown
  useEffect(() => {
    if (!showQr) return;
    let attempts = 0;
    const timer = setInterval(async () => {
      attempts++;
      const fresh = await refetchNoteAccounts();
      const loggedIn = activeAccountsForPlatform(fresh.data, "xhs", "content").length > 0;
      if (loggedIn) {
        clearInterval(timer);
        setShowQr(false);
        toast.success("创作者中心登录成功");
      } else if (attempts >= 60) {
        clearInterval(timer);
        setShowQr(false);
      }
    }, 4000);
    return () => clearInterval(timer);
  }, [showQr, refetchNoteAccounts]);

  function pickProduct(p: Product) {
    const productPlatforms = availableNotePlatformsForProduct(p);
    const nextPlatform = productPlatforms.some((item) => item.code === platform)
      ? platform
      : productPlatforms[0]?.code ?? platform;
    loadedDraftForRef.current = null;
    activeDraftKeyRef.current = noteDraftIdentity(p.id, nextPlatform);
    if (nextPlatform !== platform) {
      setPlatform(nextPlatform);
    }
    setProduct(p);
    // auto-fill title + tags
    setTitle(p.sale_title || p.title || "");
    setTagsInput(defaultNoteTags(p, nextPlatform));
    setContent("");
    setGenerated([]);
    setRefImageFile(null);
    setRefImagePreview("");
  }

  function reset() {
    localStorage.removeItem(NOTE_DRAFT_KEY);
    if (product) {
      localStorage.removeItem(noteDraftStorageKey(product.id, platform));
    }
    loadedDraftForRef.current = null;
    activeDraftKeyRef.current = null;
    setProduct(null);
    setGenerated([]);
    setRefImageFile(null);
    setRefImagePreview("");
    setTitle("");
    setContent("");
    setTagsInput("");
    setCopyQuality(null);
    setReviewMode(false);
    setDryRun(true);
  }

  async function handleLoginXhs() {
    if (!agentOnline) return toast.error("Agent 未连接");
    const account = (noteAccounts ?? []).find((item) => accountMatchesPlatform(item, "xhs"));
    if (!account) return toast.error("请先到账号管理添加小红书店铺账号");
    try {
      await loginShopAccount.mutateAsync({ id: account.id, capability: "content" });
      setShowQr(true);
      toast.info("已启动登录，请在 Agent 端浏览器中扫码");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "登录启动失败");
    }
  }

  async function handleRepublishHistory(item: NoteHistoryItem) {
    const contentId = item.content_id;
    if (!contentId) return toast.error("该历史记录不能重发");
    if (!agentOnline) return toast.error("Agent 未连接");
    if (!historyHasActiveAccount(noteAccounts, item)) {
      return toast.error("请先在账号管理登录该发布记录对应的店铺账号");
    }
    setRetryingContentId(contentId);
    try {
      const r = await republish.mutateAsync({
        contentId,
        dry_run: false,
        browser_mode: "foreground",
      });
      if (!r.success) {
        toast.error(r.message || "重发失败");
        setRetryingContentId(null);
        return;
      }
      toast.success(`重发任务已创建 (${r.task_id})`);

      let attempts = 0;
      const timer = setInterval(async () => {
        attempts++;
        try {
          const status = await getNoteStatus(r.task_id);
          if (status.status === "done" || status.status === "completed") {
            clearInterval(timer);
            setRetryingContentId(null);
            await refetchHistory();
            toast.success("重发成功");
          } else if (status.status === "failed") {
            clearInterval(timer);
            setRetryingContentId(null);
            await refetchHistory();
            toast.error(`重发失败：${status.message}`);
          } else if (attempts > 120) {
            clearInterval(timer);
            setRetryingContentId(null);
            await refetchHistory();
            toast.error("重发超时");
          }
        } catch {
          if (attempts > 120) {
            clearInterval(timer);
            setRetryingContentId(null);
            await refetchHistory();
          }
        }
      }, 3000);
    } catch (err) {
      setRetryingContentId(null);
      toast.error(err instanceof Error ? err.message : "重发失败");
    }
  }

  return (
    <div className="space-y-5">
      {/* Header — agent + login status */}
      <Card>
        <CardContent className="p-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <StickyNote className="h-4 w-4 text-brand-500" />
            <div>
              <div className="text-sm font-semibold text-slate-700">笔记发布</div>
              <div className="text-[11px] text-slate-400">
                {flowSubtitle}
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Badge tone={agentOnline ? "success" : "danger"}>
              {agentOnline ? (
                <>
                  <Wifi className="h-3 w-3" /> 代理在线
                </>
              ) : (
                <>
                  <WifiOff className="h-3 w-3" /> 代理离线
                </>
              )}
            </Badge>
            {xhsLogin ? (
              <Badge tone="success">小红书已登录</Badge>
            ) : (
              <Button
                size="sm"
                variant="outline"
                onClick={handleLoginXhs}
                disabled={!agentOnline || loginShopAccount.isPending}
              >
                <QrCode className="h-3 w-3" /> 登录小红书
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {product && availableNotePlatforms.length > 0 ? (
        <Card>
          <CardContent className="p-3">
            <div className="grid gap-2 sm:grid-cols-3">
              {availableNotePlatforms.map((item) => (
                <button
                  key={item.code}
                  type="button"
                  onClick={() => setPlatform(item.code)}
                  className={cn(
                    "rounded-md border px-3 py-2 text-left transition-colors",
                    platform === item.code
                      ? "border-brand-500 bg-brand-50 text-brand-700"
                      : "border-border bg-card text-slate-600 hover:border-slate-300"
                  )}
                >
                  <div className="text-sm font-semibold">{item.label}</div>
                  <div className="mt-0.5 text-[11px] text-slate-500">{item.description}</div>
                </button>
              ))}
            </div>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-[320px_minmax(0,1fr)]">
        <PickStep
          selectedProductId={product?.id ?? null}
          onPick={pickProduct}
        />

        <div className="min-w-0">
          {product ? (
            <div className="grid gap-4 2xl:grid-cols-[minmax(0,1fr)_380px]">
              <div className="min-w-0 space-y-4">
                <ImageStep
                  platform={platform}
                  product={product}
                  generated={generated}
                  setGenerated={setGenerated}
                  refImageFile={refImageFile}
                  setRefImageFile={setRefImageFile}
                  refImagePreview={refImagePreview}
                  setRefImagePreview={setRefImagePreview}
                  agentOnline={agentOnline}
                />
                {autoCopyPlatform ? null : (
                  <CopyStep
                    platform={platform}
                    product={product}
                    title={title}
                    content={content}
                    tagsInput={tagsInput}
                    quality={copyQuality}
                    hasAiImages={generated.length > 0}
                    onChange={(p) => {
                      if (p.title !== undefined) setTitle(p.title);
                      if (p.content !== undefined) setContent(p.content);
                      if (p.tags !== undefined) setTagsInput(p.tags);
                      if ("quality" in p) setCopyQuality(p.quality ?? null);
                    }}
                  />
                )}
              </div>
              <div className="min-w-0 2xl:sticky 2xl:top-20 2xl:self-start">
                <PublishStep
                  platform={platform}
                  product={product}
                  title={title}
                  content={content}
                  quality={copyQuality}
                  tags={tagsInput
                    .split(/[\s,]+/)
                    .map((t) => (t.startsWith("#") ? t.slice(1) : t))
                    .filter(Boolean)}
                  aiImages={generated}
                  refImageFile={refImageFile}
                  refImagePreview={refImagePreview}
                  dryRun={dryRun}
                  onDryRun={setDryRun}
                  reviewMode={reviewMode}
                  onReviewMode={setReviewMode}
                  onDone={reset}
                  hasPublishLogin={hasPublishLogin}
                  shopAccountId={currentPublishAccount?.id ?? null}
                />
              </div>
            </div>
          ) : (
            <Card>
              <CardContent className="min-h-64 p-6 flex items-center justify-center">
                <EmptyState title="先选择商品" description="选择左侧已上架商品后，生图、文案和发布设置会在这里集中编辑。" />
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm">发布历史</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-40">时间</TableHead>
                <TableHead className="w-24">平台</TableHead>
                <TableHead>内容</TableHead>
                <TableHead className="w-48">商品</TableHead>
                <TableHead className="w-40">状态</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {historyLoading ? (
                <TableRow>
                  <TableCell colSpan={5}>
                    <Skeleton className="h-9" />
                  </TableCell>
                </TableRow>
              ) : historyError ? (
                <TableRow>
                  <TableCell colSpan={5}>
                    <ErrorState title="发布历史加载失败" error={historyErr} className="min-h-20" />
                  </TableCell>
                </TableRow>
              ) : (
                (history?.items ?? []).map((h) => {
                  const status = publishStatusMeta(h.status, h.success);
                  const time = h.published_at || h.created_at || "";
                  const canRepublish = historyHasActiveAccount(noteAccounts, h);
                  return (
                    <TableRow key={h.content_id ?? h.task_id}>
                      <TableCell className="text-xs text-slate-500">
                        {formatDateTime(time)}
                      </TableCell>
                      <TableCell>
                        <Badge tone="muted">{platformLabel(h.platform)}</Badge>
                      </TableCell>
                      <TableCell className="min-w-0">
                        <div className="max-w-[520px] truncate text-xs font-medium text-slate-700">
                          {h.url ? (
                            <a
                              href={h.url}
                              target="_blank"
                              rel="noreferrer"
                              className="text-brand-500 hover:underline"
                            >
                              {h.title || "-"}
                            </a>
                          ) : (
                            h.title || "-"
                          )}
                        </div>
                        {h.error ? (
                          <div className="mt-1 max-w-[520px] truncate text-[11px] text-danger">
                            {h.error}
                          </div>
                        ) : h.platform_content_id ? (
                          <div className="mt-1 text-[11px] text-slate-400">
                            内容ID {h.platform_content_id}
                          </div>
                        ) : null}
                      </TableCell>
                      <TableCell className="max-w-48 truncate text-xs text-slate-500">
                        {h.product_title || (h.product_id ? `商品 ${h.product_id}` : "-")}
                      </TableCell>
                      <TableCell>
                        <div className="flex items-center gap-2">
                          <Badge tone={status.tone}>{status.label}</Badge>
                          {h.content_id && (h.status || "").toLowerCase() === "failed" ? (
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              className="h-7 px-2 text-[11px]"
                              disabled={retryingContentId === h.content_id || republish.isPending || !agentOnline || !canRepublish}
                              onClick={() => handleRepublishHistory(h)}
                            >
                              {retryingContentId === h.content_id ? (
                                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                              ) : (
                                <RotateCcw className="h-3.5 w-3.5" />
                              )}
                              重发
                            </Button>
                          ) : null}
                        </div>
                      </TableCell>
                    </TableRow>
                  );
                })
              )}
              {!historyLoading && !historyError && history && history.items.length === 0 && (
                <TableRow>
                  <TableCell
                    colSpan={5}
                    className="h-16 text-center text-xs text-muted-foreground"
                  >
                    暂无历史
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <Dialog open={showQr} onOpenChange={setShowQr}>
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <QrCode className="h-4 w-4 text-brand-500" /> 扫码登录小红书
            </DialogTitle>
            <DialogDescription>
              请在 Agent 端打开的浏览器中扫码完成登录
            </DialogDescription>
          </DialogHeader>
          <div className="py-8 flex flex-col items-center gap-3">
            <Loader2 className="h-8 w-8 animate-spin text-brand-500" />
            <div className="text-xs text-slate-400">等待扫码…</div>
          </div>
          <DialogFooter>
            <Button variant="outline" size="sm" onClick={() => setShowQr(false)}>
              关闭
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function PickStep({
  selectedProductId,
  onPick,
}: {
  selectedProductId: number | null;
  onPick: (p: Product) => void;
}) {
  const [search, setSearch] = useState("");
  const { data, isLoading, isError, error } = useProducts({
    page: 1,
    page_size: 12,
    search: search || undefined,
    note_listable_only: true,
  });
  const products = (data?.items ?? []).filter(
    (p) => !Array.isArray(p.listed_note_platforms)
      || p.listed_note_platforms.some(isNotePlatformCode),
  );
  return (
    <Card className="xl:sticky xl:top-20 xl:self-start">
      <CardHeader>
        <CardTitle className="flex flex-col gap-2 text-sm">
          <span>选择商品</span>
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="搜索…"
            className="w-full"
          />
        </CardTitle>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 8 }).map((_, i) => (
              <Skeleton key={i} className="h-20" />
            ))}
          </div>
        ) : isError ? (
          <ErrorState title="商品列表加载失败" error={error} />
        ) : products.length === 0 ? (
          <EmptyState title="暂无可发布商品" description="只有从系统上架成功的商品会出现在这里。" />
        ) : (
          <ul className="space-y-2">
            {products.map((p) => {
              const itemPlatforms = Array.isArray(p.listed_note_platforms)
                ? p.listed_note_platforms.filter(isNotePlatformCode)
                : [];
              return (
                <li
                  key={p.id}
                  onClick={() => onPick(p)}
                  className={cn(
                    "flex cursor-pointer items-center gap-3 rounded-md border border-border bg-card p-2.5 hover:border-brand-500 hover:bg-brand-50 transition-colors",
                    selectedProductId === p.id && "border-brand-500 bg-brand-50",
                  )}
                >
                  <ProductImage product={p} size={64} />
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-medium text-slate-700 line-clamp-2">
                      {getProductTitle(p)}
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-1 text-[11px] text-slate-400">
                      <span>ID {p.id}</span>
                      {itemPlatforms.map((code) => (
                        <Badge key={code} tone="muted">
                          {platformLabel(code)}
                        </Badge>
                      ))}
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function ImageStep({
  platform,
  product,
  generated,
  setGenerated,
  refImageFile,
  setRefImageFile,
  refImagePreview,
  setRefImagePreview,
  agentOnline,
}: {
  platform: NotePlatformCode;
  product: Product;
  generated: string[];
  setGenerated: (v: string[]) => void;
  refImageFile: File | null;
  setRefImageFile: (f: File | null) => void;
  refImagePreview: string;
  setRefImagePreview: (v: string) => void;
  agentOnline: boolean;
}) {
  const gen = useGenerateImages();
  const fileRef = useRef<HTMLInputElement>(null);
  const autoCopy = usesPlatformAutoCopy(platform);

  const productImages = (product.main_images || "")
    .split(";")
    .map((s) => s.trim())
    .filter(Boolean);

  async function onPickFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const input = e.currentTarget;
    if (file.type && !PREVIEWABLE_REF_IMAGE_TYPES.has(file.type)) {
      toast.error("参考图仅支持 JPG、PNG、WebP");
      input.value = "";
      return;
    }

    setRefImageFile(file);
    setRefImagePreview("");
    try {
      setRefImagePreview(await fileToDataUrl(file));
    } catch {
      setRefImageFile(null);
      if (fileRef.current) fileRef.current.value = "";
      toast.error("参考图读取失败，请重新选择");
    } finally {
      input.value = "";
    }
  }

  function clearRef() {
    setRefImageFile(null);
    setRefImagePreview("");
    if (fileRef.current) fileRef.current.value = "";
  }

  async function generate() {
    if (!agentOnline) return toast.error("Agent 未连接");
    try {
      const refBase64 = refImageFile ? await fileToBase64(refImageFile) : dataUrlToBase64(refImagePreview);
      const r = await gen.mutateAsync({
        productId: product.id,
        refImageBase64: refBase64 || undefined,
        force: generated.length > 0,
      });
      if (r.success) {
        setGenerated(r.generated);
        toast.success(
          r.cached
            ? `已加载历史生图 ${r.generated.length} 张`
            : `AI 生图完成 ${r.generated.length}/${r.total}`,
        );
      } else {
        toast.error(r.error || "生图失败");
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "生图失败");
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm">AI 生图</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex items-center gap-3">
          <ProductImage product={product} size={56} />
          <div className="text-sm font-medium text-slate-700">
            {getProductTitle(product)}
          </div>
        </div>

        <div>
          <Label>参考图（可选）</Label>
          <div className="mt-1.5 flex items-start gap-3">
            {refImagePreview ? (
              <div className="relative h-20 w-20">
                <label
                  htmlFor="xhs-note-ref-image-input"
                  className="group relative block h-20 w-20 cursor-pointer overflow-hidden rounded-md border border-border bg-secondary"
                  aria-label="更换参考图"
                >
                  <input
                    id="xhs-note-ref-image-input"
                    name="xhs_note_ref_image"
                    ref={fileRef}
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    className="absolute inset-0 z-10 h-full w-full cursor-pointer opacity-0"
                    onChange={onPickFile}
                  />
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={refImagePreview}
                    alt=""
                    className="h-full w-full object-cover"
                    onError={clearRef}
                  />
                  <span className="pointer-events-none absolute inset-x-0 bottom-0 bg-slate-950/70 py-0.5 text-center text-[10px] text-white opacity-0 transition-opacity group-hover:opacity-100">
                    更换
                  </span>
                </label>
                <button
                  type="button"
                  onClick={clearRef}
                  aria-label="移除参考图"
                  className="absolute -top-1.5 -right-1.5 z-20 h-4 w-4 rounded-full bg-slate-900 text-white flex items-center justify-center"
                >
                  <XIcon className="h-2.5 w-2.5" />
                </button>
              </div>
            ) : (
              <label
                htmlFor="xhs-note-ref-image-input"
                className="relative h-20 w-20 cursor-pointer rounded-md border border-dashed border-border bg-secondary/50 hover:bg-secondary flex flex-col items-center justify-center text-slate-400 transition-colors"
                aria-label="上传参考图"
              >
                <input
                  id="xhs-note-ref-image-input"
                  name="xhs_note_ref_image"
                  ref={fileRef}
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  className="absolute inset-0 z-10 h-full w-full cursor-pointer opacity-0"
                  onChange={onPickFile}
                />
                <ImagePlus className="pointer-events-none h-4 w-4" />
                <span className="pointer-events-none mt-0.5 text-[10px]">上传</span>
              </label>
            )}
            <p className="min-w-0 flex-1 text-[11px] text-slate-400 leading-relaxed">
              可上传场景/姿势参考图。AI 会保留商品衣服，让模特自然融入参考场景。
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" onClick={generate} disabled={gen.isPending || !agentOnline}>
            <Sparkles className="h-3.5 w-3.5" />
            {gen.isPending ? "生成中…" : generated.length > 0 ? "重新生成" : "开始生成"}
          </Button>
          {generated.length > 0 && (
            <span className="text-xs text-slate-500">已生成 {generated.length} 张</span>
          )}
          {generated.length === 0 && autoCopy ? (
            <span className="min-w-0 text-[11px] leading-relaxed text-amber-600">
              抖店图文需要先生成 AI 图片
            </span>
          ) : productImages.length > 0 && generated.length === 0 ? (
            <span className="min-w-0 text-[11px] leading-relaxed text-slate-400">
              不生图也可：将用 {productImages.length} 张商品主图发布
            </span>
          ) : null}
        </div>

        {generated.length > 0 && (
          <div className="grid max-w-3xl grid-cols-3 gap-2">
            {generated.map((src) => (
              <div
                key={src}
                className="aspect-square rounded-md overflow-hidden border border-border bg-secondary"
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={src} alt="" className="h-full w-full object-cover" />
              </div>
            ))}
          </div>
        )}

      </CardContent>
    </Card>
  );
}

function CopyStep({
  platform,
  product,
  title,
  content,
  tagsInput,
  quality,
  hasAiImages,
  onChange,
}: {
  platform: NotePlatformCode;
  product: Product;
  title: string;
  content: string;
  tagsInput: string;
  quality: CopyQualityState | null;
  hasAiImages: boolean;
  onChange: (p: {
    title?: string;
    content?: string;
    tags?: string;
    quality?: CopyQualityState | null;
  }) => void;
}) {
  const gen = useGenerateCopy();
  const platformMeta = NOTE_PLATFORMS.find((item) => item.code === platform) ?? NOTE_PLATFORMS[0];
  const qualityPasses = copyQualityPasses(quality);

  async function generate(force = false) {
    try {
      const r = await gen.mutateAsync({
        productId: product.id,
        platform,
        force,
      });
      if (r.success) {
        onChange({
          title: r.title,
          content: r.content,
          tags: (r.tags || []).join(" "),
          quality: copyQualityFromResult(r),
        });
        toast.success(
          r.cached
            ? `已加载${platformMeta.label}历史文案`
            : `${platformMeta.label}文案已生成${hasAiImages && platform === "xhs" ? " (DeepSeek-V4 + 视觉分析)" : ""}`,
        );
      } else {
        toast.error(r.error || "生成失败");
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "生成失败");
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center justify-between text-sm">
          <span>编辑文案 · {platformMeta.label}</span>
          <Button
            size="sm"
            variant="outline"
            onClick={() => generate(false)}
            disabled={gen.isPending}
          >
            <Sparkles className="h-3.5 w-3.5" />
            {gen.isPending ? "生成中…" : content.trim() ? "加载上次文案" : "AI 生成"}
          </Button>
          {content.trim() ? (
            <Button
              size="sm"
              variant="ghost"
              onClick={() => generate(true)}
              disabled={gen.isPending}
              title="重新生成"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </Button>
          ) : null}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <div>
          <Label>标题</Label>
          <Input
            className="mt-1.5"
            value={title}
            onChange={(e) => onChange({ title: e.target.value, quality: null })}
          />
        </div>
        <div>
          <Label>正文</Label>
          <Textarea
            className="mt-1.5 min-h-[160px]"
            value={content}
            onChange={(e) => onChange({ content: e.target.value, quality: null })}
          />
        </div>
        <div>
          <Label>标签（# 开头，空格分隔）</Label>
          <Input
            className="mt-1.5"
            value={tagsInput}
            onChange={(e) => onChange({ tags: e.target.value, quality: null })}
          />
        </div>
        <div
          className={cn(
            "rounded-md border p-3 text-xs",
            quality
              ? qualityPasses
                ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                : "border-amber-200 bg-amber-50 text-amber-700"
              : "border-border bg-secondary/40 text-slate-500",
          )}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="font-medium">文案评分</span>
            <Badge tone={qualityPasses ? "success" : quality ? "warning" : "muted"}>
              {quality ? `${quality.score}/${quality.minScore}` : `需生成/${DEFAULT_COPY_QUALITY_MIN_SCORE}`}
            </Badge>
          </div>
          <div className="mt-1 leading-relaxed">
            {quality
              ? qualityPasses
                ? "已达到发布门槛。"
                : "未达到发布门槛，请重新生成。"
              : "编辑文案后需要重新生成评分，达标后才能发布。"}
          </div>
          {quality?.reasons.length ? (
            <div className="mt-1 line-clamp-2 text-[11px] opacity-80">
              {quality.reasons.join("；")}
            </div>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}

function PublishStep({
  platform,
  product,
  title,
  content,
  quality,
  tags,
  aiImages,
  refImageFile,
  refImagePreview,
  dryRun,
  onDryRun,
  reviewMode,
  onReviewMode,
  onDone,
  hasPublishLogin,
  shopAccountId,
}: {
  platform: NotePlatformCode;
  product: Product;
  title: string;
  content: string;
  quality: CopyQualityState | null;
  tags: string[];
  aiImages: string[];
  refImageFile: File | null;
  refImagePreview: string;
  dryRun: boolean;
  onDryRun: (v: boolean) => void;
  reviewMode: boolean;
  onReviewMode: (v: boolean) => void;
  onDone: () => void;
  hasPublishLogin: boolean;
  shopAccountId: number | null;
}) {
  const publish = usePublishNote();
  const [polling, setPolling] = useState(false);
  const [runInBackground, setRunInBackground] = useState(false);
  const platformMeta = NOTE_PLATFORMS.find((item) => item.code === platform) ?? NOTE_PLATFORMS[0];
  const qualityPasses = copyQualityPasses(quality);
  const autoCopy = usesPlatformAutoCopy(platform);

  const productImages = (product.main_images || "")
    .split(";")
    .map((s) => s.trim())
    .filter(Boolean);
  const finalImages = autoCopy ? aiImages : aiImages.length > 0 ? aiImages : productImages;
  const canPublish = autoCopy ? aiImages.length > 0 : qualityPasses;

  async function submit() {
    if (!hasPublishLogin || !shopAccountId) {
      return toast.error("请先在账号管理登录对应平台账号");
    }
    if (autoCopy && aiImages.length === 0) {
      return toast.error("请先生成图片后再发布抖店图文");
    }
    if (!autoCopy && !title.trim()) return toast.error("请输入标题");
    if (!autoCopy && !qualityPasses) {
      return toast.error(`文案评分未达到 ${quality?.minScore ?? DEFAULT_COPY_QUALITY_MIN_SCORE}，请重新生成后再发布`);
    }
    try {
      const refBase64 = refImageFile ? await fileToBase64(refImageFile) : dataUrlToBase64(refImagePreview);
      const fallbackTitle = product.sale_title || product.title || getProductTitle(product);
      const r = await publish.mutateAsync({
        platform,
        product_id: product.id,
        shop_account_id: shopAccountId,
        title: autoCopy ? fallbackTitle : title.trim(),
        content: autoCopy ? "" : content.trim(),
        tags: autoCopy ? [] : tags,
        images: finalImages,
        product_name: fallbackTitle || title.trim(),
        dry_run: dryRun,
        review_seconds: reviewMode ? 300 : 0,
        ref_image_base64: refBase64,
        browser_mode: runInBackground ? "hidden" : "foreground",
        copy_quality_score: autoCopy ? DEFAULT_COPY_QUALITY_MIN_SCORE : quality?.score ?? 0,
      });
      if (!r.success) {
        toast.error(r.message || "发布失败");
        return;
      }
      if (reviewMode) {
        toast.success("审查模式：浏览器填完后停留 5 分钟");
      } else if (dryRun) {
        toast.success("预览模式已启动");
      } else {
        toast.success(`发布任务已创建 (${r.task_id})`);
      }

      // poll task status
      setPolling(true);
      let attempts = 0;
      const maxAttempts = reviewMode ? 240 : 120;
      const timer = setInterval(async () => {
        attempts++;
        try {
          const status = await getNoteStatus(r.task_id);
          if (status.status === "done" || status.status === "completed") {
            clearInterval(timer);
            setPolling(false);
            toast.success("发布成功！");
            onDone();
          } else if (status.status === "failed") {
            clearInterval(timer);
            setPolling(false);
            toast.error(`发布失败：${status.message}`);
          } else if (attempts > maxAttempts) {
            clearInterval(timer);
            setPolling(false);
            toast.error("发布超时");
          }
        } catch {
          if (attempts > maxAttempts) {
            clearInterval(timer);
            setPolling(false);
          }
        }
      }, 3000);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "发布失败");
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm">发布</CardTitle>
        <div className="text-xs text-slate-500">{platformMeta.label} · {platformMeta.description}</div>
      </CardHeader>
      <CardContent className="space-y-3">
        <Alert tone="info">
          <AlertDescription>
            预览模式只走流程不实际发布，正式模式会调用当前平台自动化。审查模式会在填完表单后停留 5 分钟供你检查。
          </AlertDescription>
        </Alert>

        <div className="rounded-md border border-border bg-card p-3 space-y-2">
          {autoCopy ? (
            <>
              <div className="text-sm font-medium">{product.sale_title || product.title}</div>
              <div className="text-xs text-slate-600">
                作品描述和小黄车标题由抖店自动生成。
              </div>
            </>
          ) : (
            <>
              <div className="text-sm font-medium">{title}</div>
              <div className="text-xs text-slate-600 whitespace-pre-wrap line-clamp-6">
                {content}
              </div>
              <div className="flex flex-wrap gap-1 text-xs">
                {tags.map((t) => (
                  <Badge key={t} tone="brand">
                    #{t}
                  </Badge>
                ))}
              </div>
            </>
          )}
          <div className="text-[11px] text-slate-500">
            {aiImages.length > 0
              ? `AI 生图 ${aiImages.length} 张`
              : autoCopy
                ? "请先生成 AI 图片"
                : `商品主图 ${productImages.length} 张（未生图，使用商品图发布）`}
          </div>
          {autoCopy ? null : (
            <div className="flex items-center justify-between rounded-md bg-secondary/50 px-2 py-1 text-[11px] text-slate-600">
              <span>文案评分</span>
              <Badge tone={qualityPasses ? "success" : "warning"}>
                {quality ? `${quality.score}/${quality.minScore}` : `未评分/${DEFAULT_COPY_QUALITY_MIN_SCORE}`}
              </Badge>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            variant={dryRun ? "default" : "outline"}
            onClick={() => onDryRun(true)}
            disabled={polling || !hasPublishLogin}
          >
            <Eye className="h-3.5 w-3.5" /> 预览
          </Button>
          <Button
            size="sm"
            variant={!dryRun ? "default" : "outline"}
            onClick={() => onDryRun(false)}
            disabled={polling || !hasPublishLogin}
          >
            <Send className="h-3.5 w-3.5" /> 正式发布
          </Button>
          <label className="flex items-center gap-2 text-xs text-slate-600 sm:ml-3">
            <Checkbox
              checked={reviewMode}
              onCheckedChange={(c) => onReviewMode(!!c)}
            />
            审查模式 (review_seconds=300)
          </label>
          <label className="flex items-center gap-2 text-xs text-slate-600 sm:ml-3">
            <Checkbox
              checked={runInBackground}
              onCheckedChange={(c) => setRunInBackground(!!c)}
            />
            后台执行
          </label>
        </div>

        <div className="flex items-center gap-2 pt-1">
          <Button
            size="sm"
            onClick={submit}
            disabled={publish.isPending || polling || !canPublish || !hasPublishLogin}
          >
            {polling ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                发布中…
              </>
            ) : publish.isPending ? (
              "提交中…"
            ) : dryRun ? (
              "预览发布"
            ) : (
              "立即发布"
            )}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
