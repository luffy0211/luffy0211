"use client";

export default function LoadingSpinner({ text = "" }: { text?: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-20 gap-3">
      <div className="h-8 w-8 animate-spin rounded-full border-2 border-[#4158d0] border-t-transparent" />
      {text && <p className="text-sm text-neutral-400">{text}</p>}
    </div>
  );
}
