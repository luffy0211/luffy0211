import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-[5px] px-2 py-0.5 text-xs font-medium transition-colors gap-1",
  {
    variants: {
      tone: {
        default: "bg-secondary text-secondary-foreground border border-transparent",
        brand: "bg-brand-50 text-brand-700 border border-brand-100",
        success: "bg-success-bg text-success border border-green-100",
        warning: "bg-warning-bg text-warning border border-amber-100",
        danger: "bg-danger-bg text-danger border border-red-100",
        info: "bg-info-bg text-info border border-sky-100",
        muted: "bg-slate-100 text-slate-600 border border-slate-200",
        outline: "border border-border text-foreground",
      },
    },
    defaultVariants: {
      tone: "default",
    },
  },
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, tone, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
}

export { Badge, badgeVariants };
