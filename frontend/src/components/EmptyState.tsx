import React from "react";
import Link from "next/link";
import type { LucideIcon } from "lucide-react";

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: string;
  actionLabel?: string;
  actionHref?: string;
  onAction?: () => void;
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  actionLabel,
  actionHref,
  onAction,
}: EmptyStateProps) {
  return (
    <div className="py-12 px-6 text-center flex flex-col items-center justify-center">
      <div className="w-10 h-10 rounded-sm bg-canvas-subtle border border-canvas-border flex items-center justify-center text-ink-secondary mb-3">
        <Icon className="w-5 h-5" />
      </div>
      <div className="text-[14px] font-semibold text-ink">{title}</div>
      <p className="text-[12.5px] text-ink-secondary mt-1.5 max-w-sm leading-relaxed">
        {description}
      </p>
      {actionLabel && actionHref && (
        <Link
          href={actionHref}
          className="mt-4 inline-flex items-center px-3.5 py-2 text-[12.5px] font-semibold bg-[#3B4A32] hover:bg-[#2D3926] text-white rounded-sm transition-colors"
        >
          {actionLabel}
        </Link>
      )}
      {actionLabel && onAction && !actionHref && (
        <button
          type="button"
          onClick={onAction}
          className="mt-4 inline-flex items-center px-3.5 py-2 text-[12.5px] font-semibold bg-[#3B4A32] hover:bg-[#2D3926] text-white rounded-sm transition-colors"
        >
          {actionLabel}
        </button>
      )}
    </div>
  );
}
