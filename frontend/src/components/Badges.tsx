import React from "react";
import { AlertTriangle, CheckCircle2, Info, ShieldAlert } from "lucide-react";

export function PriorityBadge({ priority }: { priority: string }) {
  const p = (priority || "INFO").toUpperCase();
  const styles: Record<string, { cls: string; icon: React.ReactNode }> = {
    CRITICAL: {
      cls: "bg-critical-soft text-critical-dark border-critical/45",
      icon: <ShieldAlert className="w-3 h-3 shrink-0" />,
    },
    HIGH: {
      cls: "bg-amberx-soft text-amberx-dark border-amberx/45",
      icon: <AlertTriangle className="w-3 h-3 shrink-0" />,
    },
    MEDIUM: {
      cls: "bg-canvas-subtle text-ink border-canvas-border",
      icon: <Info className="w-3 h-3 shrink-0" />,
    },
    LOW: {
      cls: "bg-canvas-subtle text-ink-secondary border-canvas-border",
      icon: <Info className="w-3 h-3 shrink-0" />,
    },
    INFO: {
      cls: "bg-success-soft text-success-dark border-success/40",
      icon: <CheckCircle2 className="w-3 h-3 shrink-0" />,
    },
  };
  const info = styles[p] || styles.MEDIUM;
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-semibold tracking-wide uppercase border rounded-sm whitespace-nowrap ${info.cls}`}
      aria-label={`Severity: ${p}`}
    >
      {info.icon}
      {p}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const s = (status || "UNKNOWN").toUpperCase();
  let cls = "bg-canvas-subtle text-ink-secondary border-canvas-border";
  let dot = "bg-ink-tertiary";
  if (["NEW", "INTERRUPTED", "FAILED", "OFFLINE", "DISCONNECTED", "SUSPENDED", "REVOKED"].includes(s)) {
    cls = "bg-critical-soft text-critical-dark border-critical/35";
    dot = "bg-critical";
  } else if (
    [
      "ACKNOWLEDGED",
      "UNDER_REVIEW",
      "UNDER_INVESTIGATION",
      "PENDING_REVIEW",
      "PENDING",
      "TRANSCRIPTION_PENDING",
      "DEGRADED",
      "CONNECTING",
      "ESCALATED",
      "RESTRICTED",
    ].includes(s)
  ) {
    cls = "bg-amberx-soft text-amberx-dark border-amberx/40";
    dot = "bg-amberx";
  } else if (
    [
      "COMPLETED",
      "RESOLVED",
      "READY",
      "ACTIVE",
      "RECEIVING",
      "APPROVED",
      "ALLOWED",
      "CONNECTED",
      "CLOSED_ACTION_TAKEN",
      "CLOSED_NO_ISSUE",
      "OK",
    ].includes(s)
  ) {
    cls = "bg-success-soft text-success-dark border-success/35";
    dot = "bg-success";
  }
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 text-[11px] font-medium border rounded-sm whitespace-nowrap ${cls}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${dot}`} aria-hidden="true" />
      {s.replace(/_/g, " ")}
    </span>
  );
}

export function ContextBadge({ context }: { context: string }) {
  const c = (context || "").toUpperCase();
  const map: Record<string, { label: string; cls: string }> = {
    DIRECT_INDICATOR: {
      label: "Contextual Flag · Direct",
      cls: "border-critical/40 bg-critical-soft text-critical-dark",
    },
    REPORTED_SPEECH: {
      label: "Reported Speech",
      cls: "border-amberx/40 bg-amberx-soft text-amberx-dark",
    },
    HYPOTHETICAL: {
      label: "Hypothetical / Negated",
      cls: "border-canvas-border bg-canvas-subtle text-ink-secondary",
    },
    ROUTINE_CONTEXT: {
      label: "Routine Context",
      cls: "border-success/35 bg-success-soft text-success-dark",
    },
  };
  const info = map[c] || {
    label: c.replace(/_/g, " "),
    cls: "border-canvas-border bg-canvas-subtle text-ink-secondary",
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 text-[11px] font-medium border rounded-sm ${info.cls}`}>
      {info.label}
    </span>
  );
}
