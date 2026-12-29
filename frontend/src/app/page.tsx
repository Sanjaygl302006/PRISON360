"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  Bell,
  Database,
  FileAudio,
  Radio,
  ScrollText,
  Server,
  ShieldAlert,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatDateTime, formatDuration } from "@/lib/format";
import { PriorityBadge, StatusBadge } from "@/components/Badges";
import { EmptyState } from "@/components/EmptyState";
import { PageHeader, Skeleton } from "@/components/ui/Primitives";
import type { AlertItem, AudioSource, AuditLogItem, Recording } from "@/types";

interface OverviewResponse {
  metrics: {
    total_recordings: number;
    active_live_sessions: number;
    pending_officer_reviews: number;
    flagged_segments: number;
    open_incidents: number;
  };
  category_distribution: { category: string; count: number }[];
  recent_alerts: AlertItem[];
  recent_recordings: Recording[];
  audio_sources: AudioSource[];
  recent_audit_logs: AuditLogItem[];
}

interface HealthResponse {
  status: string;
  database_backend: string;
  asr_engine: {
    provider?: string;
    weights_cached?: boolean;
    package_installed?: boolean;
    note?: string;
  };
  classifier: { provider?: string; model_name?: string };
}

export default function OverviewPage() {
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      apiFetch<OverviewResponse>("/dashboard/overview"),
      apiFetch<HealthResponse>("/health").catch(() => null),
    ])
      .then(([ov, hl]) => {
        setData(ov);
        setHealth(hl);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load operational overview."));
  }, []);

  if (error) {
    return (
      <div className="p-4 bg-critical-soft border border-critical/35 rounded-sm text-sm text-critical-dark">
        {error}
      </div>
    );
  }

  if (!data) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-14 w-80" />
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
        </div>
        <Skeleton className="h-64" />
      </div>
    );
  }

  const m = data.metrics;
  const readySources = data.audio_sources.filter((s) => s.health_status === "READY" || s.health_status === "ACTIVE").length;

  return (
    <div className="space-y-7">
      <PageHeader
        title="Operational Command Centre"
        description="Real-time status of authorised audio sources, review queues, and system health."
        actions={
          <>
            <Link
              href="/recordings"
              className="inline-flex items-center gap-2 px-3.5 py-2 text-[13px] font-medium bg-canvas-surface border border-canvas-border hover:border-ink-tertiary text-ink rounded-sm transition-colors"
            >
              <FileAudio className="w-4 h-4" /> Recorded Audio
            </Link>
            <Link
              href="/live"
              className="inline-flex items-center gap-2 px-3.5 py-2 text-[13px] font-semibold bg-[#3B4A32] hover:bg-[#2D3926] text-white rounded-sm transition-colors"
            >
              <Radio className="w-4 h-4" /> Live Monitoring
            </Link>
          </>
        }
      />

      {/* A. Operational Status Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 bg-canvas-surface border border-canvas-border divide-y lg:divide-y-0 lg:divide-x divide-canvas-border rounded-sm">
        {[
          { label: "Authorised Sources", value: `${readySources} / ${data.audio_sources.length}`, sub: "Ready or active feeds" },
          { label: "Active Live Sessions", value: m.active_live_sessions, sub: "Connected right now" },
          { label: "Pending Human Reviews", value: m.pending_officer_reviews, sub: `${m.flagged_segments} flagged segments`, accent: m.pending_officer_reviews > 0 ? "text-amberx-dark" : "" },
          { label: "Open Cases", value: m.open_incidents, sub: `${m.total_recordings} recordings analysed`, accent: m.open_incidents > 0 ? "text-critical-dark" : "" },
        ].map((kpi) => (
          <div key={kpi.label} className="p-5">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">{kpi.label}</div>
            <div className={`text-[28px] font-semibold tabular-nums mt-1.5 leading-none ${kpi.accent || "text-ink"}`}>
              {kpi.value}
            </div>
            <div className="text-[11.5px] text-ink-tertiary mt-2">{kpi.sub}</div>
          </div>
        ))}
      </div>

      {/* B. Priority Review Queue + D. System Health */}
      <div className="grid lg:grid-cols-12 gap-6">
        <section className="lg:col-span-8 bg-canvas-surface border border-canvas-border rounded-sm flex flex-col">
          <div className="px-5 py-3.5 border-b border-canvas-border flex items-center justify-between">
            <h2 className="text-[14px] flex items-center gap-2">
              <Bell className="w-4 h-4 text-amberx" /> Priority Review Queue
            </h2>
            {data.recent_alerts.length > 0 && (
              <Link href="/alerts" className="text-[12px] text-ink-secondary hover:text-ink inline-flex items-center gap-1">
                Open Queue <ArrowRight className="w-3 h-3" />
              </Link>
            )}
          </div>
          {data.recent_alerts.length === 0 ? (
            <EmptyState
              icon={ShieldAlert}
              title="No alerts waiting for review"
              description="Preliminary AI review suggestions generated from recordings or authorised live sessions will appear here for human verification."
              actionLabel="Upload Audio for Analysis"
              actionHref="/recordings"
            />
          ) : (
            <div className="divide-y divide-canvas-border">
              {data.recent_alerts.map((a) => (
                <Link key={a.id} href="/alerts" className="block px-5 py-3.5 hover:bg-canvas-subtle/60 transition-colors">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div className="flex items-center gap-2">
                      <PriorityBadge priority={a.priority} />
                      <span className="font-mono text-[11.5px] text-ink-secondary">{a.alert_code}</span>
                      <span className="font-mono text-[11px] text-ink-tertiary">@ {formatDuration(a.timestamp_sec)}</span>
                    </div>
                    <StatusBadge status={a.status} />
                  </div>
                  <div className="text-[13.5px] font-medium text-ink mt-1.5">{a.summary}</div>
                  <div className="text-[12px] text-ink-secondary mt-0.5 line-clamp-1">“{a.excerpt}”</div>
                </Link>
              ))}
            </div>
          )}
        </section>

        {/* System Health */}
        <section className="lg:col-span-4 bg-canvas-surface border border-canvas-border rounded-sm">
          <div className="px-5 py-3.5 border-b border-canvas-border flex items-center gap-2">
            <Server className="w-4 h-4 text-ink-secondary" />
            <h2 className="text-[14px]">System Health</h2>
          </div>
          <div className="divide-y divide-canvas-border text-[13px]">
            <div className="px-5 py-3.5 flex items-center justify-between gap-2">
              <span className="text-ink-secondary flex items-center gap-2"><Activity className="w-3.5 h-3.5" /> API Service</span>
              <StatusBadge status={health?.status === "ok" ? "OK" : "OFFLINE"} />
            </div>
            <div className="px-5 py-3.5 flex items-center justify-between gap-2">
              <span className="text-ink-secondary flex items-center gap-2"><Database className="w-3.5 h-3.5" /> Database</span>
              <span className="font-mono text-[12px] text-ink uppercase">{health?.database_backend || "unknown"}</span>
            </div>
            <div className="px-5 py-3.5 space-y-1">
              <div className="flex items-center justify-between gap-2">
                <span className="text-ink-secondary">Transcription Engine</span>
                <StatusBadge status={health?.asr_engine?.weights_cached ? "READY" : "DEGRADED"} />
              </div>
              <p className="text-[11px] text-ink-tertiary leading-snug">
                {health?.asr_engine?.provider || "unavailable"} — {health?.asr_engine?.weights_cached ? "Local weights cached" : "Weights not cached locally"}
              </p>
            </div>
            <div className="px-5 py-3.5 flex items-center justify-between gap-2">
              <span className="text-ink-secondary">Contextual Engine</span>
              <span className="font-mono text-[11.5px] text-ink">{health?.classifier?.model_name || "unavailable"}</span>
            </div>
          </div>
        </section>
      </div>

      {/* C. Recent Operational Activity & Recent Recordings */}
      <div className="grid lg:grid-cols-12 gap-6">
        <section className="lg:col-span-6 bg-canvas-surface border border-canvas-border rounded-sm">
          <div className="px-5 py-3.5 border-b border-canvas-border flex items-center justify-between">
            <h2 className="text-[14px] flex items-center gap-2">
              <ScrollText className="w-4 h-4 text-ink-secondary" /> Recent Operational Activity
            </h2>
            <Link href="/audit-logs" className="text-[12px] text-ink-secondary hover:text-ink inline-flex items-center gap-1">
              All logs <ArrowRight className="w-3 h-3" />
            </Link>
          </div>
          {data.recent_audit_logs.length === 0 ? (
            <EmptyState
              icon={ScrollText}
              title="No activity recorded yet"
              description="System actions, uploads, and officer reviews are logged automatically."
            />
          ) : (
            <div className="divide-y divide-canvas-border">
              {data.recent_audit_logs.slice(0, 6).map((log) => (
                <div key={log.id} className="px-5 py-3 flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="font-mono text-[12px] font-medium text-ink truncate">{log.action}</div>
                    <div className="text-[11.5px] text-ink-secondary truncate">
                      {log.actor_email} · {log.actor_role}
                    </div>
                  </div>
                  <span className="text-[11px] text-ink-tertiary whitespace-nowrap tabular-nums">
                    {formatDateTime(log.created_at)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="lg:col-span-6 bg-canvas-surface border border-canvas-border rounded-sm">
          <div className="px-5 py-3.5 border-b border-canvas-border flex items-center justify-between">
            <h2 className="text-[14px] flex items-center gap-2">
              <FileAudio className="w-4 h-4 text-ink-secondary" /> Recent Recordings
            </h2>
            <Link href="/recordings" className="text-[12px] text-ink-secondary hover:text-ink inline-flex items-center gap-1">
              View all <ArrowRight className="w-3 h-3" />
            </Link>
          </div>
          {data.recent_recordings.length === 0 ? (
            <EmptyState
              icon={FileAudio}
              title="No recordings uploaded"
              description="Upload authorised WAV, MP3, or M4A recordings to run speech-to-text and review."
              actionLabel="Upload Audio"
              actionHref="/recordings"
            />
          ) : (
            <div className="divide-y divide-canvas-border">
              {data.recent_recordings.slice(0, 6).map((rec) => (
                <Link key={rec.id} href={`/recordings?id=${rec.id}`} className="px-5 py-3 flex items-center justify-between gap-3 hover:bg-canvas-subtle/60 transition-colors">
                  <div className="min-w-0">
                    <div className="text-[13px] font-medium text-ink truncate">{rec.title}</div>
                    <div className="text-[11.5px] font-mono text-ink-secondary">{rec.reference_code} · {formatDuration(rec.duration_seconds)}</div>
                  </div>
                  <StatusBadge status={rec.processing_status} />
                </Link>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
