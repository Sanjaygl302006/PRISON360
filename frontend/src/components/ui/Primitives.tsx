import React from "react";

export function Skeleton({ className = "h-4 w-full" }: { className?: string }) {
  return (
    <div
      className={`animate-pulse bg-canvas-subtle border border-canvas-border/50 rounded-sm ${className}`}
      aria-hidden="true"
    />
  );
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-5 border-b border-canvas-border">
      <div className="space-y-1">
        <h1 className="m-0">{title}</h1>
        {description && (
          <p className="text-[13.5px] text-ink-secondary m-0 leading-relaxed max-w-2xl">{description}</p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5 shrink-0">{actions}</div>}
    </div>
  );
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = "Confirm",
  destructive = false,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  destructive?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4" role="dialog" aria-modal="true">
      <div className="w-full max-w-md bg-canvas-surface border border-canvas-border rounded-sm p-6 space-y-4">
        <h2 className="text-base font-semibold text-ink">{title}</h2>
        <p className="text-[13px] text-ink-secondary leading-relaxed">{description}</p>
        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onCancel}
            className="px-3.5 py-2 text-[13px] border border-canvas-border bg-canvas-subtle text-ink rounded-sm hover:border-ink-tertiary"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className={`px-4 py-2 text-[13px] font-semibold rounded-sm ${
              destructive ? "bg-critical hover:bg-[#b54242] text-white" : "bg-amberx text-[#0F1115]"
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

