import React, { useEffect } from "react";
import { AlertCircle, CheckCircle2, ChevronLeft, ChevronRight, X } from "lucide-react";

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

export function Card({
  title,
  actions,
  children,
  className = "",
}: {
  title?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={`bg-canvas-surface border border-canvas-border rounded-xl shadow-sm overflow-hidden ${className}`}>
      {title && (
        <div className="px-5 py-3 bg-[#064E32] text-white flex items-center justify-between gap-3">
          <h2 className="text-[14px] font-semibold text-white m-0">{title}</h2>
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

export function Button({
  variant = "primary",
  size = "md",
  className = "",
  children,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger" | "ghost";
  size?: "sm" | "md";
}) {
  const variantCls = {
    primary: "bg-[#064E32] hover:bg-[#138A50] text-white border border-transparent",
    secondary: "bg-white hover:bg-canvas-subtle text-ink border border-canvas-border",
    danger: "bg-critical hover:bg-critical-dark text-white border border-transparent",
    ghost: "bg-transparent hover:bg-canvas-subtle text-ink-secondary border border-transparent",
  }[variant];
  const sizeCls = size === "sm" ? "px-2.5 py-1.5 text-[12px]" : "px-3.5 py-2 text-[13px]";
  return (
    <button
      className={`inline-flex items-center justify-center gap-1.5 font-medium rounded-md transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${variantCls} ${sizeCls} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}

export function FormField({
  id,
  label,
  hint,
  children,
}: {
  id: string;
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-[12px] font-medium text-ink-secondary">
        {label}
      </label>
      {children}
      {hint && <p className="text-[11px] text-ink-tertiary">{hint}</p>}
    </div>
  );
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  if (!message) return null;
  return (
    <div role="alert" className="p-3 bg-critical-soft border border-critical/35 rounded-md flex items-center justify-between gap-3 text-[13px] text-critical-dark">
      <span className="inline-flex items-center gap-2">
        <AlertCircle className="w-4 h-4 shrink-0" />
        <span>{message}</span>
      </span>
      {onRetry && (
        <button type="button" onClick={onRetry} className="text-[12px] font-semibold underline shrink-0">
          Retry
        </button>
      )}
    </div>
  );
}

export function ToastBanner({
  type = "success",
  message,
  onDismiss,
}: {
  type?: "success" | "error";
  message: string;
  onDismiss?: () => void;
}) {
  if (!message) return null;
  const isOk = type === "success";
  return (
    <div
      role="status"
      aria-live="polite"
      className={`p-3 rounded-md border text-[13px] flex items-center justify-between gap-3 ${
        isOk ? "bg-[#ECFDF3] border-[#CBEAD7] text-[#064E32]" : "bg-critical-soft border-critical/35 text-critical-dark"
      }`}
    >
      <span className="inline-flex items-center gap-2">
        {isOk ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertCircle className="w-4 h-4 shrink-0" />}
        <span>{message}</span>
      </span>
      {onDismiss && (
        <button type="button" onClick={onDismiss} aria-label="Dismiss message" className="opacity-70 hover:opacity-100">
          <X className="w-4 h-4" />
        </button>
      )}
    </div>
  );
}

export function PaginationControls({
  offset,
  limit,
  count,
  onPrev,
  onNext,
}: {
  offset: number;
  limit: number;
  count: number;
  onPrev: () => void;
  onNext: () => void;
}) {
  return (
    <div className="flex items-center justify-between text-[12px] text-ink-secondary pt-2">
      <button
        type="button"
        disabled={offset === 0}
        onClick={onPrev}
        className="inline-flex items-center gap-1 px-3 py-1.5 bg-white border border-canvas-border rounded-md disabled:opacity-40"
      >
        <ChevronLeft className="w-3.5 h-3.5" /> Previous
      </button>
      <span className="tabular-nums">
        {count === 0 ? "0 items" : `${offset + 1}–${offset + count}`}
      </span>
      <button
        type="button"
        disabled={count < limit}
        onClick={onNext}
        className="inline-flex items-center gap-1 px-3 py-1.5 bg-white border border-canvas-border rounded-md disabled:opacity-40"
      >
        Next <ChevronRight className="w-3.5 h-3.5" />
      </button>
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
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onCancel();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onCancel]);

  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-dialog-title"
    >
      <div className="w-full max-w-md bg-canvas-surface border border-canvas-border rounded-lg shadow-xl p-6 space-y-4">
        <h2 id="confirm-dialog-title" className="text-base font-semibold text-ink">{title}</h2>
        <p className="text-[13px] text-ink-secondary leading-relaxed">{description}</p>
        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onCancel}
            className="px-3.5 py-2 text-[13px] border border-canvas-border bg-canvas-subtle text-ink rounded-md hover:border-ink-tertiary"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className={`px-4 py-2 text-[13px] font-semibold rounded-md ${
              destructive ? "bg-critical hover:bg-[#b54242] text-white" : "bg-[#064E32] hover:bg-[#138A50] text-white"
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
