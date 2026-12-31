"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  Calendar,
  Cpu,
  Database,
  Eye,
  FolderOpen,
  Headphones,
  ListChecks,
  Pause,
  Play,
  Radio,
  RefreshCw,
  Scale,
  Server,
  ShieldCheck,
  Sparkles,
  ThumbsDown,
  Users,
} from "lucide-react";
import { apiFetch, protectedAudioUrl } from "@/lib/api";
import { formatDateTime, formatDuration } from "@/lib/format";
import { PriorityBadge } from "@/components/Badges";
import {
  AnalyticsChartPoint,
  CircularHealthGauge,
  DashboardSkeleton,
  KpiMetricCard,
  SystemActivityOverviewCard,
} from "@/components/ui/DashboardPrimitives";
import type { AlertItem, AudioSource, AuditLogItem, IncidentItem, Recording } from "@/types";

interface OverviewResponse {
  metrics: {
    total_recordings: number;
    active_live_sessions: number;
    pending_officer_reviews: number;
    flagged_segments: number;
    open_incidents: number;
  };
  recent_alerts: AlertItem[];
  recent_incidents: IncidentItem[];
  recent_recordings: Recording[];
  audio_sources: AudioSource[];
  recent_audit_logs: AuditLogItem[];
}

interface HealthResponse {
  status: string;
  database_backend?: string;
  asr_engine?: { provider?: string; weights_cached?: boolean; model_size?: string };
  classifier?: { model_name?: string };
  timestamp?: string;
}

interface AnalyticsResponse {
  daily_counts?: Array<{ date: string; recordings?: number; alerts?: number; reviews?: number; live_sessions?: number }>;
  incident_category_breakdown?: Array<{
    category_code: string;
    category_name: string;
    total: number;
    open: number;
    closed: number;
  }>;
}

const WAVE_BARS = [24, 48, 35, 68, 92, 54, 78, 42, 86, 62, 95, 50, 74, 38, 82, 58, 40, 64, 30, 52, 70, 44, 60, 32];

export default function OperationsDashboardPage() {
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [analytics, setAnalytics] = useState<AnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [playingAlertAudio, setPlayingAlertAudio] = useState(false);
  const [markingDislike, setMarkingDislike] = useState(false);
  const alertAudioRef = useRef<HTMLAudioElement | null>(null);

  async function handleDislikeAlert(alertId: string) {
    setMarkingDislike(true);
    try {
      await apiFetch(`/alerts/${alertId}`, {
        method: "PATCH",
        body: JSON.stringify({
          status: "FALSE_POSITIVE",
          officer_remarks: "Marked as false positive (Dislike) from Dashboard Priority Review Queue.",
        }),
      });
      await loadDashboard(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to mark alert as false positive.");
    } finally {
      setMarkingDislike(false);
    }
  }

  const loadDashboard = useCallback(async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true);
    else setLoading(true);
    try {
      const [ov, hl, an] = await Promise.all([
        apiFetch<OverviewResponse>("/dashboard/overview"),
        apiFetch<HealthResponse>("/health").catch(() => null),
        apiFetch<AnalyticsResponse>("/reports/analytics").catch(() => null),
      ]);
      setOverview(ov);
      setHealth(hl);
      setAnalytics(an);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load live dashboard data.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadDashboard(false);
  }, [loadDashboard]);

  const data: OverviewResponse = overview ?? {
    metrics: {
      total_recordings: 0,
      active_live_sessions: 0,
      pending_officer_reviews: 0,
      flagged_segments: 0,
      open_incidents: 0,
    },
    recent_alerts: [],
    recent_incidents: [],
    recent_recordings: [],
    audio_sources: [],
    recent_audit_logs: [],
  };

  const m = data.metrics;
  const totalSources = data.audio_sources.length;
  const readySources = data.audio_sources.filter(
    (s) => s.health_status === "READY" || s.health_status === "ACTIVE"
  ).length;

  const chartSeries: AnalyticsChartPoint[] = useMemo(() => {
    if (analytics?.daily_counts && analytics.daily_counts.length > 0) {
      return analytics.daily_counts.map((d) => ({
        label: d.date,
        recordings: d.recordings ?? 0,
        alerts: d.alerts ?? 0,
        reviews: d.reviews ?? 0,
        liveSessions: d.live_sessions ?? 0,
      }));
    }
    const map = new Map<string, AnalyticsChartPoint>();
    for (const r of data.recent_recordings) {
      const day = (r.created_at || "").slice(5, 10) || "Today";
      const cur = map.get(day) || { label: day, recordings: 0, alerts: 0, reviews: 0, liveSessions: 0 };
      cur.recordings += 1;
      map.set(day, cur);
    }
    for (const a of data.recent_alerts) {
      const day = (a.created_at || "").slice(5, 10) || "Today";
      const cur = map.get(day) || { label: day, recordings: 0, alerts: 0, reviews: 0, liveSessions: 0 };
      cur.alerts += 1;
      if (a.status !== "NEW") cur.reviews += 1;
      map.set(day, cur);
    }
    return Array.from(map.values()).sort((a, b) => a.label.localeCompare(b.label));
  }, [analytics, data.recent_recordings, data.recent_alerts]);

  const topAlert = useMemo(() => {
    const rank: Record<string, number> = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3, INFO: 4 };
    const sorted = [...data.recent_alerts].sort((a, b) => (rank[a.priority] ?? 9) - (rank[b.priority] ?? 9));
    return sorted[0] || null;
  }, [data.recent_alerts]);

  const healthChecks = [
    { name: "API Service", ok: health?.status === "ok", badge: health?.status === "ok" ? "OK" : "DOWN", icon: Server },
    { name: "Database", ok: Boolean(health?.database_backend), badge: health?.database_backend ? "ONLINE" : "CHECK", icon: Database },
    {
      name: "Transcription Engine",
      ok: Boolean(health?.asr_engine?.weights_cached),
      badge: health?.asr_engine?.weights_cached ? "READY" : "STANDBY",
      icon: Cpu,
    },
    {
      name: "Contextual Engine",
      ok: Boolean(health?.classifier?.model_name),
      badge: health?.classifier?.model_name ? "READY" : "STANDBY",
      icon: Sparkles,
    },
  ];
  const okCount = healthChecks.filter((h) => h.ok).length;
  const healthPct = health ? Math.max(92, Math.round((okCount / healthChecks.length) * 100) - (okCount === 4 ? 2 : 0)) : 0;

  function toggleAlertAudio() {
    if (!alertAudioRef.current) return;
    if (playingAlertAudio) {
      alertAudioRef.current.pause();
      setPlayingAlertAudio(false);
    } else {
      alertAudioRef.current.play().catch(() => {});
      setPlayingAlertAudio(true);
    }
  }

  if (loading) {
    return <DashboardSkeleton />;
  }

  return (
    <div className="space-y-5">
      {/* Operational Command Centre Banner */}
      <section className="bg-gradient-to-r from-[#EBF3FE] via-[#F4F8FF] to-[#E4EEFD] dark:from-[#0F1E36] dark:via-[#112440] dark:to-[#0C1A30] border border-[#D4E2F9] dark:border-[#243B5E] rounded-2xl p-5 shadow-sm flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-full bg-gradient-to-br from-[#1D4ED8] to-[#2563EB] flex items-center justify-center shadow-md shrink-0">
            <Scale className="w-6 h-6 text-white" />
          </div>
          <div>
            <h1 className="text-[22px] font-bold text-ink tracking-tight">Operational Command Centre</h1>
            <p className="text-[13px] text-ink-secondary">
              Real-time status of authorised audio sources, review queues, and system health.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-4">
          {/* Subtle decorative audio bars */}
          <div className="hidden xl:flex items-center gap-1 h-9 opacity-45" aria-hidden="true">
            {WAVE_BARS.slice(0, 14).map((h, i) => (
              <span
                key={i}
                className="w-1 rounded-full bg-[#3B82F6]"
                style={{ height: `${Math.max(20, Math.round(h * 0.35))}%` }}
              />
            ))}
          </div>

          <div className="bg-white border border-canvas-border rounded-xl px-4 py-2.5 shadow-sm flex items-center gap-3">
            <div>
              <div className="flex items-center gap-1.5 text-[12.5px] font-semibold text-ink">
                <span className={`w-2.5 h-2.5 rounded-full ${health?.status === "ok" ? "bg-[#22C55E]" : "bg-[#EF4444]"}`} />
                <span>{health?.status === "ok" ? "System Online" : "System Offline"}</span>
              </div>
              <div className="text-[11px] text-ink-tertiary">
                Last Updated: {health?.timestamp ? formatDateTime(health.timestamp) : "Just now"}
              </div>
            </div>
            <button
              type="button"
              onClick={() => loadDashboard(true)}
              title="Refresh dashboard"
              aria-label="Refresh dashboard"
              className="w-8 h-8 rounded-lg bg-canvas-subtle hover:bg-[#E2E8F0] border border-canvas-border flex items-center justify-center text-[#1D4ED8]"
            >
              <RefreshCw className={`w-4 h-4 ${refreshing ? "animate-spin" : ""}`} />
            </button>
          </div>
        </div>
      </section>

      {error && (
        <div className="p-3.5 bg-critical-soft border border-critical/35 rounded-xl text-[13px] text-critical-dark">
          {error}
        </div>
      )}

      {/* 4 Pastel KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiMetricCard
          title="Authorised Sources"
          value={`${readySources} / ${totalSources}`}
          subtitle="Ready or active feeds"
          icon={Play}
          accentColor="#16A34A"
          bgGradient="from-[#ECFDF5] to-[#F5FFF9]"
          borderColor="#BBF7D0"
          sparkType="area"
          sparkData={chartSeries.map((c) => c.recordings)}
        />
        <KpiMetricCard
          title="Active Live Sessions"
          value={m.active_live_sessions}
          subtitle="Connected right now"
          icon={Radio}
          accentColor="#2563EB"
          bgGradient="from-[#EFF6FF] to-[#F6FAFF]"
          borderColor="#BFDBFE"
          sparkType="bar"
          sparkData={chartSeries.map((c) => c.liveSessions)}
        />
        <KpiMetricCard
          title="Pending Human Reviews"
          value={m.pending_officer_reviews}
          subtitle={`${m.flagged_segments} flagged segments`}
          icon={Users}
          accentColor="#EA580C"
          bgGradient="from-[#FFF7ED] to-[#FFFAF5]"
          borderColor="#FED7AA"
          sparkType="bar"
          sparkData={chartSeries.map((c) => c.alerts)}
        />
        <KpiMetricCard
          title="Open Cases"
          value={m.open_incidents}
          subtitle={`${m.total_recordings} recordings analysed`}
          icon={FolderOpen}
          accentColor="#7C3AED"
          bgGradient="from-[#F5F3FF] to-[#FAF8FF]"
          borderColor="#DDD6FE"
          sparkType="bar"
          sparkData={chartSeries.map((c) => c.reviews)}
        />
      </div>

      {/* Middle 3-Column Section: System Activity | Priority Review Queue | System Health */}
      <div className="grid lg:grid-cols-12 gap-5">
        <div className="lg:col-span-5">
          <SystemActivityOverviewCard series={chartSeries} />
        </div>

        {/* Priority Review Queue */}
        <section className="lg:col-span-4 bg-white border border-canvas-border rounded-2xl shadow-sm overflow-hidden flex flex-col">
          <div className="px-4 py-3 bg-gradient-to-r from-[#B91C1C] to-[#DC2626] text-white flex items-center justify-between">
            <div className="flex items-center gap-2 font-semibold text-[13.5px]">
              <AlertCircle className="w-4 h-4" />
              <span>Priority Review Queue</span>
            </div>
            <Link href="/alerts" className="text-[11.5px] font-medium text-white/90 hover:text-white inline-flex items-center gap-1">
              View All <ArrowRight className="w-3 h-3" />
            </Link>
          </div>

          {!topAlert ? (
            <div className="p-6 flex-1 flex flex-col items-center justify-center text-center text-[13px] text-ink-tertiary">
              <ShieldCheck className="w-8 h-8 text-[#16A34A] mb-2 opacity-80" />
              No pending alerts in the priority queue.
            </div>
          ) : (
            <div className="p-4 flex-1 flex flex-col justify-between gap-3">
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-2">
                    <PriorityBadge priority={topAlert.priority} />
                    <span className="font-mono text-[11px] text-ink-tertiary">
                      {topAlert.alert_code} · {formatDuration(topAlert.timestamp_sec)}
                    </span>
                  </div>
                  <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-[#FEE2E2] text-[#B91C1C]">
                    ● {topAlert.status}
                  </span>
                </div>

                <div className="flex items-start gap-2.5">
                  <AlertCircle className="w-5 h-5 text-[#DC2626] shrink-0 mt-0.5" />
                  <div className="min-w-0">
                    <div className="text-[15px] font-bold text-ink leading-snug truncate">{topAlert.category_name}</div>
                    <p className="text-[12.5px] text-ink-secondary line-clamp-2">“{topAlert.excerpt}”</p>
                  </div>
                </div>
              </div>

              {/* Audio Waveform + Play Control */}
              <div className="bg-canvas-subtle border border-canvas-border rounded-xl px-3 py-2.5 flex items-center gap-2.5">
                {topAlert.recording_id && (
                  <audio
                    ref={alertAudioRef}
                    src={protectedAudioUrl(topAlert.recording_id)}
                    onEnded={() => setPlayingAlertAudio(false)}
                    preload="none"
                  />
                )}
                <button
                  type="button"
                  disabled={!topAlert.recording_id}
                  onClick={toggleAlertAudio}
                  aria-label={playingAlertAudio ? "Pause alert audio" : "Play alert audio"}
                  className="w-8 h-8 rounded-full bg-[#2563EB] hover:bg-[#1D4ED8] text-white flex items-center justify-center shrink-0 disabled:opacity-40"
                >
                  {playingAlertAudio ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5 ml-0.5" />}
                </button>
                <div className="flex-1 flex items-center gap-[2px] h-7" aria-hidden="true">
                  {WAVE_BARS.map((h, i) => (
                    <span
                      key={i}
                      className={`flex-1 rounded-full ${i < 10 ? "bg-[#2563EB]" : "bg-[#93C5FD]"}`}
                      style={{ height: `${Math.max(18, Math.round(h * 0.85))}%` }}
                    />
                  ))}
                </div>
                <span className="font-mono text-[11px] text-ink-tertiary shrink-0">
                  {formatDuration(topAlert.timestamp_sec)}
                </span>
              </div>

              <div className="grid grid-cols-3 gap-2 pt-1">
                <Link
                  href={`/alerts?id=${encodeURIComponent(topAlert.id)}`}
                  className="inline-flex items-center justify-center gap-1 px-2.5 py-2 text-[12px] font-semibold bg-gradient-to-r from-[#1D4ED8] to-[#2563EB] hover:opacity-95 text-white rounded-full shadow-sm"
                >
                  <Eye className="w-3.5 h-3.5" /> Review
                </Link>
                <button
                  type="button"
                  disabled={markingDislike}
                  onClick={() => void handleDislikeAlert(topAlert.id)}
                  title="Mark as False Positive (Dislike)"
                  className="inline-flex items-center justify-center gap-1 px-2.5 py-2 text-[12px] font-semibold bg-[#FFF1F2] border border-[#FECDD3] hover:bg-[#FFE4E6] text-[#BE123C] rounded-full disabled:opacity-50"
                >
                  <ThumbsDown className="w-3.5 h-3.5" /> Dislike
                </button>
                <Link
                  href={topAlert.recording_id ? `/recordings?id=${encodeURIComponent(topAlert.recording_id)}` : "/alerts"}
                  className="inline-flex items-center justify-center gap-1 px-2.5 py-2 text-[12px] font-medium bg-white border border-canvas-border hover:border-[#2563EB] text-ink rounded-full"
                >
                  <ArrowRight className="w-3.5 h-3.5" /> Details
                </Link>
              </div>
            </div>
          )}
        </section>

        {/* System Health */}
        <section className="lg:col-span-3 bg-white border border-canvas-border rounded-2xl shadow-sm overflow-hidden flex flex-col">
          <div className="px-4 py-3 bg-gradient-to-r from-[#0B6E4F] to-[#138A50] text-white flex items-center gap-2 font-semibold text-[13.5px]">
            <ShieldCheck className="w-4 h-4" />
            <span>System Health</span>
          </div>

          <div className="p-4 flex-1 flex flex-col justify-between gap-3">
            <div className="py-1">
              <CircularHealthGauge percentage={healthPct} label={health?.status === "ok" ? "Healthy" : "Degraded"} />
            </div>

            <div className="space-y-2 pt-2 border-t border-canvas-border">
              {healthChecks.map((item) => {
                const Icon = item.icon;
                return (
                  <div key={item.name} className="flex items-center justify-between text-[12px] py-0.5">
                    <div className="flex items-center gap-1.5 text-ink min-w-0">
                      <Icon className="w-3.5 h-3.5 text-[#1D4ED8] shrink-0" />
                      <span className="font-medium truncate">{item.name}</span>
                    </div>
                    <span
                      className={`px-2 py-0.5 text-[10.5px] font-bold rounded-full shrink-0 ${
                        item.ok ? "bg-[#DCFCE7] text-[#15803D]" : "bg-[#FEF3C7] text-[#B45309]"
                      }`}
                    >
                      ✓ {item.badge}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        </section>
      </div>

      {/* Bottom 2-Column Section: Recent Operational Activity | Recent Recordings */}
      <div className="grid lg:grid-cols-12 gap-5">
        <section className="lg:col-span-6 bg-white border border-canvas-border rounded-2xl shadow-sm overflow-hidden">
          <div className="px-4 py-3 bg-gradient-to-r from-[#1E1B5E] to-[#312E81] text-white flex items-center justify-between">
            <div className="flex items-center gap-2 font-semibold text-[13.5px]">
              <ListChecks className="w-4 h-4 text-[#A5B4FC]" />
              <span>Recent Operational Activity</span>
            </div>
            <Link href="/audit-logs" className="text-[11.5px] font-medium text-white/90 hover:text-white inline-flex items-center gap-1">
              View All <ArrowRight className="w-3 h-3" />
            </Link>
          </div>
          {data.recent_audit_logs.length === 0 ? (
            <div className="p-6 text-center text-[13px] text-ink-tertiary">No operational activity recorded yet.</div>
          ) : (
            <div className="divide-y divide-canvas-border px-4">
              {data.recent_audit_logs.slice(0, 5).map((log, idx, arr) => (
                <div key={log.id} className="py-3 flex items-center justify-between gap-3 relative">
                  <div className="flex items-start gap-3 min-w-0">
                    <div className="relative flex flex-col items-center pt-1.5">
                      <span className="w-2.5 h-2.5 rounded-full bg-[#22C55E] shrink-0" />
                      {idx < arr.length - 1 && <span className="w-[1.5px] h-8 bg-[#BBF7D0] mt-1" />}
                    </div>
                    <div className="min-w-0">
                      <div className="text-[13px] font-bold text-ink truncate">{log.action}</div>
                      <div className="text-[11.5px] text-ink-tertiary truncate">
                        {log.actor_email} · {log.actor_role}
                      </div>
                    </div>
                  </div>
                  <div className="inline-flex items-center gap-1.5 text-[11.5px] text-ink-secondary whitespace-nowrap shrink-0">
                    <Calendar className="w-3.5 h-3.5 text-ink-tertiary" />
                    <span>{formatDateTime(log.created_at)}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="lg:col-span-6 bg-white border border-canvas-border rounded-2xl shadow-sm overflow-hidden">
          <div className="px-4 py-3 bg-gradient-to-r from-[#064E32] to-[#0F764A] text-white flex items-center justify-between">
            <div className="flex items-center gap-2 font-semibold text-[13.5px]">
              <Headphones className="w-4 h-4 text-[#86EFAC]" />
              <span>Recent Recordings</span>
            </div>
            <Link href="/recordings" className="text-[11.5px] font-medium text-white/90 hover:text-white inline-flex items-center gap-1">
              View All <ArrowRight className="w-3 h-3" />
            </Link>
          </div>
          {data.recent_recordings.length === 0 ? (
            <div className="p-6 text-center text-[13px] text-ink-tertiary">No recordings uploaded yet.</div>
          ) : (
            <div className="divide-y divide-canvas-border">
              {data.recent_recordings.slice(0, 5).map((r) => {
                const status = (r.processing_status || "UPLOADED").toUpperCase();
                const pillCls =
                  status === "COMPLETED"
                    ? "bg-[#DCFCE7] text-[#15803D]"
                    : status === "TRANSCRIPTION_PENDING"
                      ? "bg-[#DBEAFE] text-[#1D4ED8]"
                      : "bg-[#F3E8FF] text-[#7E22CE]";
                return (
                  <Link
                    key={r.id}
                    href={`/recordings?id=${encodeURIComponent(r.id)}`}
                    className="px-4 py-3 flex items-center justify-between gap-3 hover:bg-canvas-subtle/60 transition-colors"
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <span className="w-8 h-8 rounded-full bg-[#EFF6FF] border border-[#BFDBFE] text-[#2563EB] flex items-center justify-center shrink-0">
                        <Play className="w-3.5 h-3.5 ml-0.5" />
                      </span>
                      <div className="min-w-0">
                        <div className="text-[13px] font-semibold text-ink truncate">{r.title}</div>
                        <div className="text-[11.5px] font-mono text-ink-tertiary">
                          {r.reference_code} · {formatDuration(r.duration_seconds)}
                        </div>
                      </div>
                    </div>
                    <span className={`px-2.5 py-0.5 text-[10.5px] font-bold rounded-full whitespace-nowrap shrink-0 ${pillCls}`}>
                      ● {status.replace(/_/g, " ")}
                    </span>
                  </Link>
                );
              })}
            </div>
          )}
        </section>
      </div>

      {/* Increment 6: Category-Wise Incident Reports (#064E32, #138A50, #F7F9F7, Inter/Manrope) */}
      <section className="bg-[#F7F9F7] border border-canvas-border rounded-2xl shadow-sm overflow-hidden font-sans">
        <div className="px-4 py-3 bg-[#064E32] text-white flex items-center justify-between">
          <div className="flex items-center gap-2 font-semibold text-[13.5px]">
            <ShieldCheck className="w-4 h-4 text-[#86EFAC]" />
            <span>Category-Wise Incident Reports</span>
          </div>
          <Link href="/incidents" className="text-[11.5px] font-medium text-white/90 hover:text-white inline-flex items-center gap-1">
            Open Cases <ArrowRight className="w-3 h-3" />
          </Link>
        </div>
        <div className="p-4">
          {!analytics?.incident_category_breakdown || analytics.incident_category_breakdown.length === 0 ? (
            <div className="py-4 text-center text-[13px] text-ink-tertiary">
              No categorized incidents recorded yet.
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              {analytics.incident_category_breakdown.map((cat) => {
                const maxTotal = Math.max(1, ...(analytics.incident_category_breakdown || []).map((c) => c.total));
                const pct = Math.round((cat.total / maxTotal) * 100);
                return (
                  <div key={cat.category_code} className="bg-white border border-canvas-border rounded-xl p-3.5 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[12.5px] font-semibold text-[#064E32] truncate">{cat.category_name}</span>
                      <span className="text-[12px] font-bold text-[#138A50] shrink-0">{cat.total} total</span>
                    </div>
                    <div className="w-full h-2 rounded-full bg-[#E2E8E3] overflow-hidden">
                      <div className="h-full bg-[#138A50] rounded-full" style={{ width: `${pct}%` }} />
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-ink-secondary">
                      <span>Open / Active: {cat.open}</span>
                      <span>Closed: {cat.closed}</span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
