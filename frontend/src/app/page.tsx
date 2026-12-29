"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Bell,
  Building2,
  Calendar,
  Check,
  Clock,
  Database,
  FileAudio,
  FolderOpen,
  Play,
  Radio,
  ScrollText,
  Server,
  Shield,
  ShieldAlert,
  UserCheck,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatDateTime, formatDuration } from "@/lib/format";
import { PriorityBadge, StatusBadge } from "@/components/Badges";
import { EmptyState } from "@/components/EmptyState";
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

interface PrisonItem {
  id: string;
  code: string;
  name: string;
  location: string;
  is_active: boolean;
  prisoner_count: number;
  officer_count: number;
  source_count: number;
}

interface PrisonerItem {
  id: string;
  prisoner_code: string;
  official_ref: string;
  full_name: string;
  prison_id: string;
  prison_name: string;
  prison_code: string;
  block_ward: string;
  admission_date?: string | null;
  record_status: string;
  calling_allowed: boolean;
  contact_count: number;
  approved_contact_count: number;
  notes?: string | null;
}

interface HealthResponse {
  status: string;
  database_backend?: string;
  asr_engine?: { provider?: string; weights_cached?: boolean };
  classifier?: { model_name?: string };
}

export default function OperationsDashboardPage() {
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [prisons, setPrisons] = useState<PrisonItem[]>([]);
  const [prisoners, setPrisoners] = useState<PrisonerItem[]>([]);
  const [selectedFacility, setSelectedFacility] = useState("ALL");
  const [selectedPrisonerId, setSelectedPrisonerId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [nowText, setNowText] = useState("");

  useEffect(() => {
    const updateClock = () => {
      const d = new Date();
      const datePart = d.toLocaleDateString("en-GB", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        weekday: "short",
      });
      const timePart = d.toLocaleTimeString("en-GB", { hour12: false });
      setNowText(`${datePart} · ${timePart} IST`);
    };
    updateClock();
    const timer = setInterval(updateClock, 1000);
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

  return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all([
      apiFetch<OverviewResponse>("/dashboard/overview"),
      apiFetch<HealthResponse>("/health").catch(() => null),
      apiFetch<PrisonItem[]>("/prisons").catch(() => []),
      apiFetch<PrisonerItem[]>("/prisoners").catch(() => []),
    ])
      .then(([ov, hl, pr, ps]) => {
        if (!active) return;
        setOverview(ov);
        setHealth(hl);
        setPrisons(Array.isArray(pr) ? pr : []);
        const pList = Array.isArray(ps) ? ps : [];
        setPrisoners(pList);
        if (pList.length > 0) {
          setSelectedPrisonerId((prev) => prev || pList[0].id);
        }
        setError("");
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Unable to load live dashboard data.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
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

  return () => {
      active = false;
    };
  }, []);

  const filteredPrisoners = useMemo(() => {
    if (selectedFacility === "ALL") return prisoners;
    return prisoners.filter((p) => p.prison_id === selectedFacility);
  }, [prisoners, selectedFacility]);

  const selectedPrisoner = useMemo(() => {
    if (filteredPrisoners.length === 0) return null;
    return filteredPrisoners.find((p) => p.id === selectedPrisonerId) || filteredPrisoners[0];
  }, [filteredPrisoners, selectedPrisonerId]);

  const selectedPrisonObj = useMemo(() => {
    if (selectedFacility === "ALL") return null;
    return prisons.find((p) => p.id === selectedFacility) || null;
  }, [prisons, selectedFacility]);

  const metrics = overview?.metrics;
  const activeFacilities = prisons.filter((p) => p.is_active).length;
  const totalSources = overview?.audio_sources?.length ?? 0;
  const readySources =
    overview?.audio_sources?.filter((s) => s.health_status === "READY" || s.health_status === "ACTIVE").length ?? 0;
  const activePrisoners = filteredPrisoners.filter((p) => p.record_status === "ACTIVE").length;
  const totalOfficers = prisons.reduce((acc, p) => acc + p.officer_count, 0);

  const recentAlerts = overview?.recent_alerts ?? [];
  const recentIncidents = overview?.recent_incidents ?? [];
  const recentRecordings = overview?.recent_recordings ?? [];
  const recentAuditLogs = overview?.recent_audit_logs ?? [];

  const custodySteps = selectedPrisoner
    ? [
        {
          label: "Registered",
          sub: selectedPrisoner.prisoner_code,
          done: true,
        },
        {
          label: "Facility & Ward",
          sub: selectedPrisoner.block_ward || "Assigned",
          done: Boolean(selectedPrisoner.block_ward),
        },
        {
          label: "Contacts Verified",
          sub: `${selectedPrisoner.approved_contact_count}/${selectedPrisoner.contact_count} approved`,
          done: selectedPrisoner.approved_contact_count > 0,
        },
        {
          label: "Call Access",
          sub: selectedPrisoner.calling_allowed ? "Permitted" : "Restricted",
          done: selectedPrisoner.calling_allowed,
        },
        {
          label: "Custody Status",
          sub: selectedPrisoner.record_status,
          done: selectedPrisoner.record_status === "ACTIVE",
        },
      ]
    : [];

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

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-center gap-3.5">
          <div className="w-11 h-11 rounded-full bg-[#064E32] flex items-center justify-center shadow-sm shrink-0">
            <Shield className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="text-[22px] font-bold text-[#17231D] tracking-tight">Operational Command Centre</h1>
            <p className="text-[13px] text-[#68756D]">
              Real-time status of authorised audio sources, review queues, and system health.
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2.5 shrink-0">
          <Link
            href="/recordings"
            className="inline-flex items-center gap-2 px-3.5 py-2 text-[13px] font-medium bg-white border border-[#E2E8E3] hover:border-[#138A50] text-[#17231D] rounded-lg shadow-sm transition-colors"
          >
            <FileAudio className="w-4 h-4 text-[#68756D]" /> Recorded Audio
          </Link>
          <Link
            href="/live"
            className="inline-flex items-center gap-2 px-3.5 py-2 text-[13px] font-semibold bg-[#064E32] hover:bg-[#138A50] text-white rounded-lg shadow-sm transition-colors"
          >
            <Radio className="w-4 h-4" /> Live Monitoring
            <span className="w-2 h-2 rounded-full bg-[#4ADE80]" />
          </Link>
        </div>
      </div>

      {/* A. 4 Distinct KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          {
            label: "Authorised Sources",
            value: `${readySources} / ${data.audio_sources.length}`,
            sub: "Ready or active feeds",
            icon: Play,
            cardCls: "bg-[#ECFDF3] border-[#CBEAD7]",
            iconBg: "bg-[#D1F5DF] text-[#064E32]",
          },
          {
            label: "Active Live Sessions",
            value: m.active_live_sessions,
            sub: "Connected right now",
            icon: Radio,
            cardCls: "bg-[#EFF6FF] border-[#D3E3FD]",
            iconBg: "bg-[#DBEAFE] text-[#1D4ED8]",
          },
          {
            label: "Pending Human Reviews",
            value: m.pending_officer_reviews,
            sub: `${m.flagged_segments} flagged segments`,
            icon: UserCheck,
            cardCls: "bg-[#FFFBEB] border-[#FDE68A]",
            iconBg: "bg-[#FEF3C7] text-[#B45309]",
          },
          {
            label: "Open Cases",
            value: m.open_incidents,
            sub: `${m.total_recordings} recordings analysed`,
            icon: FolderOpen,
            cardCls: "bg-[#EEF2FF] border-[#D6DDFC]",
            iconBg: "bg-[#E0E7FF] text-[#3730A3]",
          },
        ].map((kpi) => {
          const Icon = kpi.icon;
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

  return (
            <div key={kpi.label} className={`p-4 rounded-xl border shadow-sm flex items-center gap-3.5 ${kpi.cardCls}`}>
              <div className={`w-10 h-10 rounded-full flex items-center justify-center shrink-0 ${kpi.iconBg}`}>
                <Icon className="w-5 h-5" />
              </div>
              <div className="min-w-0">
                <div className="text-[10.5px] font-bold uppercase tracking-wider text-[#17231D]/75">{kpi.label}</div>
                <div className="text-[26px] font-bold tabular-nums text-[#17231D] leading-tight mt-0.5">
                  {kpi.value}
                </div>
                <div className="text-[11.5px] text-[#68756D] mt-0.5 truncate">{kpi.sub}</div>
              </div>
            </div>
          );
        })}
      </div>

      {/* B. Priority Review Queue + System Health */}
      <div className="grid lg:grid-cols-12 gap-5">
        <section className="lg:col-span-8 bg-white border border-[#E2E8E3] rounded-xl shadow-sm overflow-hidden flex flex-col">
          <div className={`px-5 py-3 text-white flex items-center justify-between ${data.recent_alerts.length > 0 ? "bg-[#7F1D1D]" : "bg-[#064E32]"}`}>
            <h2 className="text-[14px] font-semibold text-white flex items-center gap-2">
              <Bell className="w-4 h-4 text-[#FDE68A]" /> Priority Review Queue
            </h2>
            <Link href="/alerts" className="text-[12px] text-white/85 hover:text-white inline-flex items-center gap-1">
              View all <ArrowRight className="w-3 h-3" />
            </Link>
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
            <div className="divide-y divide-[#E2E8E3]">
              {data.recent_alerts.map((a) => (
                <Link key={a.id} href="/alerts" className="block px-5 py-3.5 hover:bg-[#F7F9F7] transition-colors">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div className="flex items-center gap-2">
                      <PriorityBadge priority={a.priority} />
                      <span className="font-mono text-[11.5px] text-[#68756D]">{a.alert_code}</span>
                      <span className="font-mono text-[11px] text-[#7F8D84]">@ {formatDuration(a.timestamp_sec)}</span>
                    </div>
                    <StatusBadge status={a.status} />
                  </div>
                  <div className="text-[13.5px] font-medium text-[#17231D] mt-1.5">{a.summary}</div>
                  <div className="text-[12px] text-[#68756D] mt-0.5 line-clamp-1">“{a.excerpt}”</div>
                </Link>
              ))}
            </div>
          )}
        </section>

        {/* System Health */}
        <section className="lg:col-span-4 bg-white border border-[#E2E8E3] rounded-xl shadow-sm overflow-hidden">
          <div className="px-5 py-3 bg-[#064E32] text-white flex items-center gap-2">
            <Server className="w-4 h-4 text-[#86EFAC]" />
            <h2 className="text-[14px] font-semibold text-white">System Health</h2>
          </div>
          <div className="divide-y divide-[#E2E8E3] text-[13px]">
            <div className="px-5 py-3.5 flex items-center justify-between gap-2">
              <span className="text-[#17231D] flex items-center gap-2"><Activity className="w-4 h-4 text-[#68756D]" /> API Service</span>
              <StatusBadge status={health?.status === "ok" ? "OK" : "OFFLINE"} />
            </div>
            <div className="px-5 py-3.5 flex items-center justify-between gap-2">
              <span className="text-[#17231D] flex items-center gap-2"><Database className="w-4 h-4 text-[#68756D]" /> Database</span>
              <span className="font-mono text-[12px] font-semibold text-[#17231D] uppercase">{health?.database_backend || "unknown"}</span>
            </div>
            <div className="px-5 py-3.5 space-y-1">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[#17231D]">Transcription Engine</span>
                <StatusBadge status={health?.asr_engine?.weights_cached ? "READY" : "DEGRADED"} />
              </div>
              <p className="text-[11px] text-[#68756D] leading-snug">
                {health?.asr_engine?.provider || "unavailable"} — {health?.asr_engine?.weights_cached ? "Local weights cached" : "Weights not cached locally"}
              </p>
            </div>
            <div className="px-5 py-3.5 flex items-center justify-between gap-2">
              <span className="text-[#17231D]">Contextual Engine</span>
              <span className="font-mono text-[11.5px] text-[#17231D]">{health?.classifier?.model_name || "unavailable"}</span>
            </div>
          </div>
        </section>
      </div>

      {/* C. Recent Operational Activity & Recent Recordings */}
      <div className="grid lg:grid-cols-12 gap-5">
        <section className="lg:col-span-6 bg-white border border-[#E2E8E3] rounded-xl shadow-sm overflow-hidden">
          <div className="px-5 py-3 bg-[#064E32] text-white flex items-center justify-between">
            <h2 className="text-[14px] font-semibold text-white flex items-center gap-2">
              <ScrollText className="w-4 h-4 text-[#86EFAC]" /> Recent Operational Activity
            </h2>
            <Link href="/audit-logs" className="text-[12px] text-white/85 hover:text-white inline-flex items-center gap-1">
              All logs <ArrowRight className="w-3 h-3" />
            </Link>
          </div>
          <div className="divide-y divide-[#E2E8E3]">
              {data.recent_audit_logs.slice(0, 6).map((log) => (
                <div key={log.id} className="px-5 py-3 flex items-center justify-between gap-3">
                  <div className="flex items-start gap-2.5 min-w-0">
                    <span className="w-2 h-2 rounded-full bg-[#138A50] mt-1.5 shrink-0" />
                    <div className="min-w-0">
                      <div className="font-mono text-[12px] font-semibold text-[#17231D] truncate">{log.action}</div>
                      <div className="text-[11.5px] text-[#68756D] truncate">
                        {log.actor_email} · {log.actor_role}
                      </div>
                    </div>
                  </div>
                  <span className="text-[11px] text-[#68756D] whitespace-nowrap tabular-nums">
                    {formatDateTime(log.created_at)}
                  </span>
                </div>
              ))}
            </div>
        </section>

        <section className="lg:col-span-6 bg-white border border-[#E2E8E3] rounded-xl shadow-sm overflow-hidden">
          <div className="px-5 py-3 bg-[#064E32] text-white flex items-center justify-between">
            <h2 className="text-[14px] font-semibold text-white flex items-center gap-2">
              <FileAudio className="w-4 h-4 text-[#86EFAC]" /> Recent Recordings
            </h2>
            <Link href="/recordings" className="text-[12px] text-white/85 hover:text-white inline-flex items-center gap-1">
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
            <div className="divide-y divide-[#E2E8E3]">
              {data.recent_recordings.slice(0, 6).map((rec) => (
                <Link key={rec.id} href={`/recordings?id=${rec.id}`} className="px-5 py-3 flex items-center justify-between gap-3 hover:bg-[#F7F9F7] transition-colors">
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="w-7 h-7 rounded-full bg-[#F1F5F2] border border-[#E2E8E3] flex items-center justify-center shrink-0">
                      <Play className="w-3.5 h-3.5 text-[#064E32]" />
                    </div>
                    <div className="min-w-0">
                      <div className="text-[13px] font-medium text-[#17231D] truncate">{rec.title}</div>
                      <div className="text-[11.5px] font-mono text-[#68756D]">{rec.reference_code} · {formatDuration(rec.duration_seconds)}</div>
                    </div>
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
