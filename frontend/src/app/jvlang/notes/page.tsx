"use client";

import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Eye,
  ImagePlus,
  Loader2,
  QrCode,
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
} from "@/hooks/use-notes";
import {
  usePlatforms,
  useTriggerLogin,
} from "@/hooks/use-platforms";
import { useAgentStatus } from "@/hooks/use-devices";
import { ProductImage } from "@/components/products/product-image";
import { getProductTitle } from "@/components/products/product-utils";
import { EmptyState, ErrorState } from "@/components/jvlang/state-views";
import { getStatus as getNoteStatus } from "@/lib/api/notes";
import { formatDateTime } from "@/lib/format";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";
import type { Product } from "@/lib/types";

type Step = "pick" | "image" | "copy" | "publish";

const NOTE_DRAFT_KEY = "jvlang:notes:draft:v1";

type NoteDraft = {
  step: Step;
  product: Product;
  generated: string[];
  refImagePreview: string;
  title: string;
  content: string;
  tagsInput: string;
  pinned: string;
  reviewMode: boolean;
  dryRun: boolean;
};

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

function defaultNoteTags(p: Product): string {
  return [p.style, p.season, p.material, "童装", "上新"]
    .filter(Boolean)
    .map((t) => `#${t}`)
    .join(" ");
}

const PREVIEWABLE_REF_IMAGE_TYPES = new Set([
  "image/jpeg",
  "image/png",
  "image/webp",
]);

export default function NotesPage() {
  const [step, setStep] = useState<Step>("pick");
  const [product, setProduct] = useState<Product | null>(null);
  const [generated, setGenerated] = useState<string[]>([]);
  const [refImageFile, setRefImageFile] = useState<File | null>(null);
  const [refImagePreview, setRefImagePreview] = useState<string>("");
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [tagsInput, setTagsInput] = useState("");
  const [pinned, setPinned] = useState("");
  const [reviewMode, setReviewMode] = useState(false);
  const [dryRun, setDryRun] = useState(true);
  const [showQr, setShowQr] = useState(false);
  const loadedDraftForRef = useRef<number | null>(null);

  const { data: savedDraft } = useNoteDraft(product?.id ?? null);
  const { data: history, isLoading: historyLoading, isError: historyError, error: historyErr } = useNoteHistory();
  const { data: platforms } = usePlatforms(true, ["xhs_note"]);
  const { data: agentStatus } = useAgentStatus();
  const triggerLogin = useTriggerLogin();
  const agentOnline = agentStatus?.connected ?? false;
  const xhsNote = (platforms ?? []).find((p) => p.code === "xhs_note");
  const xhsLogin = xhsNote?.login_active ?? false;

  useEffect(() => {
    try {
      const raw = localStorage.getItem(NOTE_DRAFT_KEY);
      if (!raw) return;
      const draft = JSON.parse(raw) as Partial<NoteDraft>;
      if (!draft.product?.id) return;
      const draftStep: Step = ["pick", "image", "copy", "publish"].includes(draft.step || "")
        ? (draft.step as Step)
        : "image";
      setProduct(draft.product);
      setStep(draftStep === "pick" ? "image" : draftStep);
      setGenerated(Array.isArray(draft.generated) ? draft.generated : []);
      setRefImageFile(null);
      setRefImagePreview(draft.refImagePreview || "");
      setTitle(draft.title || "");
      setContent(draft.content || "");
      setTagsInput(draft.tagsInput || "");
      setPinned(draft.pinned || "");
      setReviewMode(Boolean(draft.reviewMode));
      setDryRun(draft.dryRun !== false);
      toast.info("已恢复上次笔记发布草稿");
    } catch {
      localStorage.removeItem(NOTE_DRAFT_KEY);
    }
  }, []);

  useEffect(() => {
    if (!product) return;
    const draft: NoteDraft = {
      step,
      product,
      generated,
      refImagePreview,
      title,
      content,
      tagsInput,
      pinned,
      reviewMode,
      dryRun,
    };
    localStorage.setItem(NOTE_DRAFT_KEY, JSON.stringify(draft));
  }, [step, product, generated, refImagePreview, title, content, tagsInput, pinned, reviewMode, dryRun]);

  useEffect(() => {
    if (!product || !savedDraft?.success) return;
    if (loadedDraftForRef.current === product.id) return;

    const nextImages = Array.isArray(savedDraft.images) ? savedDraft.images : [];
    const nextTags = Array.isArray(savedDraft.tags) ? savedDraft.tags.join(" ") : "";
    const defaultTitle = product.sale_title || product.title || "";
    const defaultTags = defaultNoteTags(product);
    let applied = false;

    loadedDraftForRef.current = product.id;
    if (nextImages.length > 0 && generated.length === 0) {
      setGenerated(nextImages);
      applied = true;
    }
    if (savedDraft.title && (!title.trim() || title === defaultTitle)) {
      setTitle(savedDraft.title);
      applied = true;
    }
    if (savedDraft.content && !content.trim()) {
      setContent(savedDraft.content);
      applied = true;
    }
    if (nextTags && (!tagsInput.trim() || tagsInput === defaultTags)) {
      setTagsInput(nextTags);
      applied = true;
    }
    if (savedDraft.pinned_comment && !pinned.trim()) {
      setPinned(savedDraft.pinned_comment);
      applied = true;
    }
    if (applied) {
      toast.info("已加载该商品上次保存的图片和文案");
    }
  }, [product, savedDraft, generated.length, title, content, tagsInput, pinned]);

  // Poll login state when QR is shown
  useEffect(() => {
    if (!showQr) return;
    let attempts = 0;
    const timer = setInterval(() => {
      attempts++;
      // platforms query has its own refetch; just check the latest cache
      if (xhsLogin) {
        clearInterval(timer);
        setShowQr(false);
        toast.success("创作者中心登录成功");
      } else if (attempts >= 60) {
        clearInterval(timer);
        setShowQr(false);
      }
    }, 4000);
    return () => clearInterval(timer);
  }, [showQr, xhsLogin]);

  function pickProduct(p: Product) {
    loadedDraftForRef.current = null;
    setProduct(p);
    // auto-fill title + tags
    setTitle(p.sale_title || p.title || "");
    setTagsInput(defaultNoteTags(p));
    setContent("");
    setPinned("");
    setGenerated([]);
    setRefImageFile(null);
    setRefImagePreview("");
    setStep("image");
  }

  function reset() {
    localStorage.removeItem(NOTE_DRAFT_KEY);
    loadedDraftForRef.current = null;
    setStep("pick");
    setProduct(null);
    setGenerated([]);
    setRefImageFile(null);
    setRefImagePreview("");
    setTitle("");
    setContent("");
    setTagsInput("");
    setPinned("");
    setReviewMode(false);
    setDryRun(true);
  }

  async function handleLoginXhs() {
    if (!agentOnline) return toast.error("Agent 未连接");
    try {
      await triggerLogin.mutateAsync("xhs_note");
      setShowQr(true);
      toast.info("已启动登录，请在 Agent 端浏览器中扫码");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "登录启动失败");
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
                AI 生图 → 视觉分析 → 文案 → 发布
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
                disabled={!agentOnline || triggerLogin.isPending}
              >
                <QrCode className="h-3 w-3" /> 登录小红书
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Step indicator */}
      <ol className="flex items-center gap-1 text-xs">
        {[
          { id: "pick", label: "1 选品" },
          { id: "image", label: "2 生图" },
          { id: "copy", label: "3 文案" },
          { id: "publish", label: "4 发布" },
        ].map((s, i) => {
          const idx = ["pick", "image", "copy", "publish"].indexOf(step);
          const active = step === s.id;
          const done = i < idx;
          return (
            <li key={s.id} className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => {
                  if (i <= idx) setStep(s.id as Step);
                }}
                className={cn(
                  "px-2.5 py-1 rounded-md font-medium transition-colors",
                  active && "bg-brand-500 text-white",
                  done && "bg-brand-50 text-brand-700",
                  !active && !done && "bg-secondary text-slate-500",
                )}
              >
                {s.label}
              </button>
              {i < 3 && <ArrowRight className="h-3 w-3 text-slate-300" />}
            </li>
          );
        })}
      </ol>

      {step === "pick" && <PickStep onPick={pickProduct} />}

      {step === "image" && product && (
        <ImageStep
          product={product}
          generated={generated}
          setGenerated={setGenerated}
          refImageFile={refImageFile}
          setRefImageFile={setRefImageFile}
          refImagePreview={refImagePreview}
          setRefImagePreview={setRefImagePreview}
          agentOnline={agentOnline}
          onBack={() => setStep("pick")}
          onNext={() => setStep("copy")}
        />
      )}

      {step === "copy" && product && (
        <CopyStep
          product={product}
          title={title}
          content={content}
          tagsInput={tagsInput}
          pinned={pinned}
          hasAiImages={generated.length > 0}
          onChange={(p) => {
            if (p.title !== undefined) setTitle(p.title);
            if (p.content !== undefined) setContent(p.content);
            if (p.tags !== undefined) setTagsInput(p.tags);
            if (p.pinned !== undefined) setPinned(p.pinned);
          }}
          onBack={() => setStep("image")}
          onNext={() => setStep("publish")}
        />
      )}

      {step === "publish" && product && (
        <PublishStep
          product={product}
          title={title}
          content={content}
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
          onBack={() => setStep("copy")}
          onDone={reset}
        />
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-sm">发布历史</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-44">时间</TableHead>
                <TableHead>标题</TableHead>
                <TableHead className="w-24">状态</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {historyLoading ? (
                <TableRow>
                  <TableCell colSpan={3}>
                    <Skeleton className="h-9" />
                  </TableCell>
                </TableRow>
              ) : historyError ? (
                <TableRow>
                  <TableCell colSpan={3}>
                    <ErrorState title="发布历史加载失败" error={historyErr} className="min-h-20" />
                  </TableCell>
                </TableRow>
              ) : (
                (history?.items ?? []).map((h) => (
                  <TableRow key={h.task_id}>
                    <TableCell className="text-xs text-slate-500">
                      {formatDateTime(h.published_at)}
                    </TableCell>
                    <TableCell className="text-xs truncate max-w-[480px]">
                      {h.url ? (
                        <a
                          href={h.url}
                          target="_blank"
                          rel="noreferrer"
                          className="text-brand-500 hover:underline"
                        >
                          {h.title}
                        </a>
                      ) : (
                        h.title
                      )}
                    </TableCell>
                    <TableCell>
                      <Badge tone={h.success ? "success" : "danger"}>
                        {h.success ? "已发布" : "失败"}
                      </Badge>
                    </TableCell>
                  </TableRow>
                ))
              )}
              {!historyLoading && !historyError && history && history.items.length === 0 && (
                <TableRow>
                  <TableCell
                    colSpan={3}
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

function PickStep({ onPick }: { onPick: (p: Product) => void }) {
  const [search, setSearch] = useState("");
  const { data, isLoading, isError, error } = useProducts({
    page: 1,
    page_size: 12,
    search: search || undefined,
    listed_only: true,
    has_platform_id: true,
  });
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center justify-between text-sm">
          <span>选择商品</span>
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="搜索…"
            className="max-w-xs"
          />
        </CardTitle>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
            {Array.from({ length: 8 }).map((_, i) => (
              <Skeleton key={i} className="h-32" />
            ))}
          </div>
        ) : isError ? (
          <ErrorState title="商品列表加载失败" error={error} />
        ) : (data?.items.length ?? 0) === 0 ? (
          <EmptyState title="暂无可发布商品" description="只有从系统上架成功的商品会出现在这里。" />
        ) : (
          <ul className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
            {(data?.items ?? []).map((p) => (
              <li
                key={p.id}
                onClick={() => onPick(p)}
                className="cursor-pointer rounded-md border border-border bg-card p-3 hover:border-brand-500 hover:bg-brand-50 transition-colors"
              >
                <ProductImage product={p} size={80} />
                <div className="mt-2 text-xs font-medium text-slate-700 line-clamp-2">
                  {getProductTitle(p)}
                </div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function ImageStep({
  product,
  generated,
  setGenerated,
  refImageFile,
  setRefImageFile,
  refImagePreview,
  setRefImagePreview,
  agentOnline,
  onBack,
  onNext,
}: {
  product: Product;
  generated: string[];
  setGenerated: (v: string[]) => void;
  refImageFile: File | null;
  setRefImageFile: (f: File | null) => void;
  refImagePreview: string;
  setRefImagePreview: (v: string) => void;
  agentOnline: boolean;
  onBack: () => void;
  onNext: () => void;
}) {
  const gen = useGenerateImages();
  const fileRef = useRef<HTMLInputElement>(null);

  const productImages = (product.main_images || "")
    .split(";")
    .map((s) => s.trim())
    .filter(Boolean);

  async function onPickFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.type && !PREVIEWABLE_REF_IMAGE_TYPES.has(file.type)) {
      toast.error("参考图仅支持 JPG、PNG、WebP");
      e.currentTarget.value = "";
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
            <input
              ref={fileRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              className="hidden"
              onChange={onPickFile}
            />
            {refImagePreview ? (
              <div className="relative">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={refImagePreview}
                  alt=""
                  className="h-20 w-20 rounded-md border border-border object-cover"
                  onError={clearRef}
                />
                <button
                  onClick={clearRef}
                  className="absolute -top-1.5 -right-1.5 h-4 w-4 rounded-full bg-slate-900 text-white flex items-center justify-center"
                >
                  <XIcon className="h-2.5 w-2.5" />
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => fileRef.current?.click()}
                className="h-20 w-20 rounded-md border border-dashed border-border bg-secondary/50 hover:bg-secondary flex flex-col items-center justify-center text-slate-400 transition-colors"
              >
                <ImagePlus className="h-4 w-4" />
                <span className="text-[10px] mt-0.5">上传</span>
              </button>
            )}
            <p className="text-[11px] text-slate-400 max-w-xs leading-relaxed">
              上传一张白底产品图作为参考。AI 会用产品图 + 模特生成展示场景。
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Button size="sm" onClick={generate} disabled={gen.isPending || !agentOnline}>
            <Sparkles className="h-3.5 w-3.5" />
            {gen.isPending ? "生成中…" : generated.length > 0 ? "重新生成" : "开始生成"}
          </Button>
          {generated.length > 0 && (
            <span className="text-xs text-slate-500">已生成 {generated.length} 张</span>
          )}
          {productImages.length > 0 && generated.length === 0 && (
            <span className="text-[11px] text-slate-400">
              不生图也可：将用 {productImages.length} 张商品主图发布
            </span>
          )}
        </div>

        {generated.length > 0 && (
          <div className="grid grid-cols-3 md:grid-cols-4 gap-2">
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

        <div className="flex items-center gap-2 pt-2">
          <Button variant="outline" size="sm" onClick={onBack}>
            <ArrowLeft className="h-3 w-3" /> 返回
          </Button>
          <Button size="sm" onClick={onNext}>
            下一步 <ArrowRight className="h-3 w-3" />
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

function CopyStep({
  product,
  title,
  content,
  tagsInput,
  pinned,
  hasAiImages,
  onChange,
  onBack,
  onNext,
}: {
  product: Product;
  title: string;
  content: string;
  tagsInput: string;
  pinned: string;
  hasAiImages: boolean;
  onChange: (p: {
    title?: string;
    content?: string;
    tags?: string;
    pinned?: string;
  }) => void;
  onBack: () => void;
  onNext: () => void;
}) {
  const gen = useGenerateCopy();

  async function generate() {
    try {
      const r = await gen.mutateAsync({
        productId: product.id,
        force: Boolean(content.trim()),
      });
      if (r.success) {
        onChange({
          title: r.title,
          content: r.content,
          tags: (r.tags || []).join(" "),
          pinned: r.pinned_comment,
        });
        toast.success(
          r.cached
            ? "已加载历史文案"
            : `文案已生成 (DeepSeek-V4${hasAiImages ? " + 视觉分析" : ""})`,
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
          <span>编辑文案</span>
          <Button
            size="sm"
            variant="outline"
            onClick={generate}
            disabled={gen.isPending}
          >
            <Sparkles className="h-3.5 w-3.5" />
            {gen.isPending ? "生成中…" : content.trim() ? "重新生成" : "AI 生成"}
          </Button>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <div>
          <Label>标题</Label>
          <Input
            className="mt-1.5"
            value={title}
            onChange={(e) => onChange({ title: e.target.value })}
          />
        </div>
        <div>
          <Label>正文</Label>
          <Textarea
            className="mt-1.5 min-h-[160px]"
            value={content}
            onChange={(e) => onChange({ content: e.target.value })}
          />
        </div>
        <div>
          <Label>标签（# 开头，空格分隔）</Label>
          <Input
            className="mt-1.5"
            value={tagsInput}
            onChange={(e) => onChange({ tags: e.target.value })}
          />
        </div>
        <div>
          <Label>置顶评论（可选）</Label>
          <Input
            className="mt-1.5"
            value={pinned}
            onChange={(e) => onChange({ pinned: e.target.value })}
          />
        </div>
        <div className="flex items-center gap-2 pt-1">
          <Button variant="outline" size="sm" onClick={onBack}>
            <ArrowLeft className="h-3 w-3" /> 返回
          </Button>
          <Button size="sm" onClick={onNext} disabled={!title || !content}>
            下一步 <ArrowRight className="h-3 w-3" />
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

function PublishStep({
  product,
  title,
  content,
  tags,
  aiImages,
  refImageFile,
  refImagePreview,
  dryRun,
  onDryRun,
  reviewMode,
  onReviewMode,
  onBack,
  onDone,
}: {
  product: Product;
  title: string;
  content: string;
  tags: string[];
  aiImages: string[];
  refImageFile: File | null;
  refImagePreview: string;
  dryRun: boolean;
  onDryRun: (v: boolean) => void;
  reviewMode: boolean;
  onReviewMode: (v: boolean) => void;
  onBack: () => void;
  onDone: () => void;
}) {
  const publish = usePublishNote();
  const [polling, setPolling] = useState(false);

  const productImages = (product.main_images || "")
    .split(";")
    .map((s) => s.trim())
    .filter(Boolean);
  const finalImages = aiImages.length > 0 ? aiImages : productImages;

  async function submit() {
    if (!title.trim()) return toast.error("请输入标题");
    try {
      const refBase64 = refImageFile ? await fileToBase64(refImageFile) : dataUrlToBase64(refImagePreview);
      const r = await publish.mutateAsync({
        product_id: product.id,
        title: title.trim(),
        content: content.trim(),
        tags,
        images: finalImages,
        product_name: title.trim(),
        dry_run: dryRun,
        review_seconds: reviewMode ? 300 : 0,
        ref_image_base64: refBase64,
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
          } else if (attempts > 120) {
            clearInterval(timer);
            setPolling(false);
            toast.error("发布超时");
          }
        } catch {
          if (attempts > 120) {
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
      </CardHeader>
      <CardContent className="space-y-3">
        <Alert tone="info">
          <AlertDescription>
            预览模式只走流程不实际发布，正式模式会调用小红书创作者中心。审查模式会在填完表单后停留 5 分钟供你检查。
          </AlertDescription>
        </Alert>

        <div className="rounded-md border border-border bg-card p-3 space-y-2">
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
          <div className="text-[11px] text-slate-500">
            {aiImages.length > 0
              ? `AI 生图 ${aiImages.length} 张`
              : `商品主图 ${productImages.length} 张（未生图，使用商品图发布）`}
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant={dryRun ? "default" : "outline"}
            onClick={() => onDryRun(true)}
            disabled={polling}
          >
            <Eye className="h-3.5 w-3.5" /> 预览
          </Button>
          <Button
            size="sm"
            variant={!dryRun ? "default" : "outline"}
            onClick={() => onDryRun(false)}
            disabled={polling}
          >
            <Send className="h-3.5 w-3.5" /> 正式发布
          </Button>
          <label className="ml-3 flex items-center gap-2 text-xs text-slate-600">
            <Checkbox
              checked={reviewMode}
              onCheckedChange={(c) => onReviewMode(!!c)}
            />
            审查模式 (review_seconds=300)
          </label>
        </div>

        <div className="flex items-center gap-2 pt-1">
          <Button variant="outline" size="sm" onClick={onBack} disabled={polling}>
            <ArrowLeft className="h-3 w-3" /> 返回
          </Button>
          <Button
            size="sm"
            onClick={submit}
            disabled={publish.isPending || polling}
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
