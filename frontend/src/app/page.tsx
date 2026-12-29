"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Building2,
  Calendar,
  Check,
  Clock,
  FileAudio,
<<<<<<< HEAD
  FolderOpen,
  Play,
  Radio,
  ScrollText,
  Server,
  Shield,
  ShieldAlert,
  UserCheck,
=======
  FileText,
  Gavel,
  PhoneCall,
  Plus,
  Radio,
  Scale,
  ShieldAlert,
  ShieldCheck,
  Upload,
  User,
  UserCheck,
  Users,
>>>>>>> upstream/main
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatDateTime, formatDuration } from "@/lib/format";
import { PriorityBadge, StatusBadge } from "@/components/Badges";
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

export default function OperationsDashboardPage() {
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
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
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all([
      apiFetch<OverviewResponse>("/dashboard/overview"),
      apiFetch<PrisonItem[]>("/prisons").catch(() => []),
      apiFetch<PrisonerItem[]>("/prisoners").catch(() => []),
    ])
      .then(([ov, pr, ps]) => {
        if (!active) return;
        setOverview(ov);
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

  return (
<<<<<<< HEAD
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
=======
    <div className="space-y-5">
      {/* Page Title + Live Clock + Facility Selector */}
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
        <div>
          <h1 className="font-display text-[26px] font-bold text-[#14291D] tracking-tight leading-tight">
            Operations Dashboard
          </h1>
          <p className="text-[13px] text-[#526358] mt-0.5">
            Real-time prisoner administration, voice intelligence, and incident monitoring
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="inline-flex items-center gap-2 px-3 py-2 bg-white border border-[#DCD8C8] rounded-md text-[12.5px] font-medium text-[#24372B] shadow-sm">
            <Calendar className="w-4 h-4 text-[#4A6452]" />
            <span className="tabular-nums">{nowText || "Loading time…"}</span>
          </div>

          <div className="relative">
            <Building2 className="w-4 h-4 text-[#4A6452] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <select
              value={selectedFacility}
              onChange={(e) => setSelectedFacility(e.target.value)}
              aria-label="Filter by facility"
              className="pl-9 pr-8 py-2 bg-white border border-[#DCD8C8] rounded-md text-[12.5px] font-medium text-[#1D2D23] shadow-sm focus:outline-none focus:border-[#1B432C]"
            >
              <option value="ALL">All Facilities ({prisons.length})</option>
              {prisons.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {error && (
        <div className="p-3.5 bg-[#FDF3F3] border border-[#EAC6C6] rounded-lg text-[13px] text-[#8A2424] flex items-center justify-between gap-3">
          <span>{error}</span>
          <Link href="/admin" className="text-[12px] font-semibold underline shrink-0">
            Check System
          </Link>
        </div>
      )}

      {/* Top 5 Live KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3.5">
        <Link
          href="/prisoners"
          className="bg-white border border-[#E2DFD2] hover:border-[#184029]/50 rounded-lg p-4 shadow-sm flex items-center gap-3.5 transition-colors"
        >
          <div className="w-11 h-11 rounded-md bg-[#184029] text-white flex items-center justify-center shrink-0">
            <Users className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="text-[12px] font-medium text-[#526358]">Registered Prisoners</div>
            <div className="text-[24px] font-bold text-[#14291D] tabular-nums leading-tight mt-0.5">
              {loading ? "—" : filteredPrisoners.length}
            </div>
            <div className="text-[11px] font-medium text-[#2E7D4F] mt-0.5">
              {activePrisoners} active records
            </div>
          </div>
        </Link>

        <Link
          href="/prisoners"
          className="bg-[#FFFDF7] border border-[#EAE0C8] hover:border-[#9A5B13]/40 rounded-lg p-4 shadow-sm flex items-center gap-3.5 transition-colors"
        >
          <div className="w-11 h-11 rounded-md bg-[#F7E8CC] text-[#9A5B13] flex items-center justify-center shrink-0">
            <Building2 className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="text-[12px] font-medium text-[#5A5243]">Active Facilities</div>
            <div className="text-[24px] font-bold text-[#14291D] tabular-nums leading-tight mt-0.5">
              {loading ? "—" : activeFacilities}
            </div>
            <div className="text-[11px] font-medium text-[#6B5A3E] mt-0.5">
              {readySources}/{totalSources} audio sources ready
            </div>
          </div>
        </Link>

        <Link
          href="/recordings"
          className="bg-[#F6FAFD] border border-[#D4E2EE] hover:border-[#1F5C8B]/40 rounded-lg p-4 shadow-sm flex items-center gap-3.5 transition-colors"
        >
          <div className="w-11 h-11 rounded-md bg-[#DFECF7] text-[#1F5C8B] flex items-center justify-center shrink-0">
            <FileAudio className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="text-[12px] font-medium text-[#46596B]">Recordings Analysed</div>
            <div className="text-[24px] font-bold text-[#14291D] tabular-nums leading-tight mt-0.5">
              {loading ? "—" : metrics?.total_recordings ?? 0}
            </div>
            <div className="text-[11px] font-medium text-[#1F5C8B] mt-0.5">
              {metrics?.active_live_sessions ?? 0} live sessions active
            </div>
          </div>
        </Link>

        <Link
          href="/incidents"
          className="bg-[#FBF9F2] border border-[#E7DEC7] hover:border-[#855C18]/40 rounded-lg p-4 shadow-sm flex items-center gap-3.5 transition-colors"
        >
          <div className="w-11 h-11 rounded-md bg-[#F2E5C6] text-[#855C18] flex items-center justify-center shrink-0">
            <Gavel className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="text-[12px] font-medium text-[#5E5442]">Open Cases</div>
            <div className="text-[24px] font-bold text-[#14291D] tabular-nums leading-tight mt-0.5">
              {loading ? "—" : metrics?.open_incidents ?? 0}
            </div>
            <div className="text-[11px] font-medium text-[#755A2A] mt-0.5">
              {metrics?.flagged_segments ?? 0} flagged segments
            </div>
          </div>
        </Link>

        <Link
          href="/alerts"
          className="bg-[#FDF3F3] border border-[#EAC6C6] hover:border-[#D48C8C] rounded-lg p-4 shadow-sm flex items-center gap-3.5 transition-colors"
        >
          <div className="w-11 h-11 rounded-md bg-[#FCE1E1] text-[#B32626] flex items-center justify-center shrink-0">
            <AlertTriangle className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="text-[12px] font-semibold text-[#7A2020]">Pending Alerts</div>
            <div className="text-[24px] font-bold text-[#B32626] tabular-nums leading-tight mt-0.5">
              {loading ? "—" : String(metrics?.pending_officer_reviews ?? 0).padStart(2, "0")}
            </div>
            <div className="text-[11px] font-medium text-[#A33636] mt-0.5">
              {(metrics?.pending_officer_reviews ?? 0) > 0 ? "Requires Officer Review" : "Queue Clear"}
            </div>
          </div>
        </Link>
      </div>

      {/* Main 3-Column Operational Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Left: Prisoner Profile (Selected from DB) */}
        <section className="lg:col-span-4 bg-white border border-[#DCD8C8] rounded-lg shadow-sm overflow-hidden flex flex-col">
          <div className="px-4 py-2.5 bg-[#153523] text-white flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[13.5px] font-semibold">
              <User className="w-4 h-4 text-[#D9AF4A]" />
              <span>Prisoner Profile</span>
            </div>
            <Link
              href={selectedPrisoner ? `/prisoners/${selectedPrisoner.id}` : "/prisoners"}
              className="text-[12px] text-[#DCE7DF] hover:text-white inline-flex items-center gap-1"
            >
              {selectedPrisoner ? "View Full Profile" : "Register Prisoner"} <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          {selectedPrisoner ? (
            <div className="p-4 flex-1 flex flex-col justify-between gap-4">
              {filteredPrisoners.length > 1 && (
                <select
                  value={selectedPrisoner.id}
                  onChange={(e) => setSelectedPrisonerId(e.target.value)}
                  aria-label="Select prisoner"
                  className="w-full px-2.5 py-1.5 text-[12px] bg-[#FAF9F5] border border-[#DCD8C8] rounded text-[#1D2D23]"
                >
                  {filteredPrisoners.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.prisoner_code} — {p.full_name}
                    </option>
                  ))}
                </select>
              )}

              <div className="flex items-start gap-4">
                <div className="w-20 h-24 rounded border border-[#D4D0C2] bg-[#EFF2EC] flex flex-col items-center justify-center text-[#184029] shrink-0">
                  <span className="font-display text-2xl font-bold">
                    {selectedPrisoner.full_name
                      .split(" ")
                      .map((n) => n[0])
                      .join("")
                      .slice(0, 2)
                      .toUpperCase()}
                  </span>
                  <span className="text-[9.5px] font-mono mt-1 text-[#5B6B5E]">
                    {selectedPrisoner.prison_code}
                  </span>
                </div>

                <div className="min-w-0 space-y-1.5">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-[11.5px] font-semibold text-[#5B6B5E]">PRN :</span>
                    <span className="px-2 py-0.5 text-[11.5px] font-mono font-semibold bg-[#EEF2EA] border border-[#D5DDD0] text-[#173524] rounded">
                      {selectedPrisoner.prisoner_code}
                    </span>
                  </div>
                  <div className="text-[18px] font-display font-bold text-[#13291D] leading-snug truncate">
                    {selectedPrisoner.full_name}
                  </div>
                  <div className="flex items-center gap-1.5 text-[12px] flex-wrap">
                    <span className="text-[#5B6B5E]">Facility :</span>
                    <span className="px-2 py-0.5 bg-[#EAF2EC] text-[#1A422B] font-medium rounded text-[11.5px]">
                      {selectedPrisoner.prison_name}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5 text-[12px]">
                    <span className="text-[#5B6B5E]">Status :</span>
                    <StatusBadge status={selectedPrisoner.record_status} />
                  </div>
                </div>
              </div>

              <div className="border-t border-[#ECE9DC] pt-3 space-y-2 text-[12.5px]">
                <div className="grid grid-cols-12 gap-2">
                  <span className="col-span-5 text-[#5D6E62]">Official Ref</span>
                  <span className="col-span-7 font-mono text-[12px] font-medium text-[#18291F] truncate">
                    : {selectedPrisoner.official_ref}
                  </span>
                </div>
                <div className="grid grid-cols-12 gap-2">
                  <span className="col-span-5 text-[#5D6E62]">Block / Ward</span>
                  <span className="col-span-7 font-medium text-[#18291F]">
                    : {selectedPrisoner.block_ward || "—"}
                  </span>
                </div>
                <div className="grid grid-cols-12 gap-2">
                  <span className="col-span-5 text-[#5D6E62]">Admission Date</span>
                  <span className="col-span-7 font-medium text-[#18291F]">
                    : {selectedPrisoner.admission_date || "—"}
                  </span>
                </div>
                <div className="grid grid-cols-12 gap-2">
                  <span className="col-span-5 text-[#5D6E62] flex items-center gap-1">
                    <PhoneCall className="w-3.5 h-3.5 text-[#7A8A7E]" /> Approved Contacts
                  </span>
                  <span className="col-span-7 font-medium text-[#18291F]">
                    : {selectedPrisoner.approved_contact_count} / {selectedPrisoner.contact_count} (
                    {selectedPrisoner.calling_allowed ? "Calling Allowed" : "Restricted"})
                  </span>
                </div>
              </div>
            </div>
          ) : (
            <div className="p-6 flex-1 flex flex-col items-center justify-center text-center">
              <div className="w-12 h-12 rounded-full bg-[#EEF2EA] text-[#184029] flex items-center justify-center mb-3">
                <Users className="w-6 h-6" />
              </div>
              <div className="text-[14px] font-semibold text-[#18291F]">No prisoners registered yet</div>
              <p className="text-[12px] text-[#5B6B5E] mt-1 max-w-xs">
                Add a facility and register real prisoner records to view custody profiles and call approvals here.
              </p>
              <Link
                href="/prisoners"
                className="mt-4 inline-flex items-center gap-1.5 px-3.5 py-2 text-[12.5px] font-semibold bg-[#184029] hover:bg-[#102E1D] text-white rounded transition-colors"
              >
                <Plus className="w-4 h-4" /> Register Prisoner
              </Link>
>>>>>>> upstream/main
            </div>
          )}
        </section>

<<<<<<< HEAD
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
=======
        {/* Center: Custody Workflow + Open Cases / Incidents */}
        <div className="lg:col-span-4 flex flex-col gap-4">
          {/* Custody & Calling Workflow */}
          <section className="bg-white border border-[#DCD8C8] rounded-lg shadow-sm overflow-hidden">
            <div className="px-4 py-2.5 bg-[#153523] text-white flex items-center gap-2 text-[13.5px] font-semibold">
              <UserCheck className="w-4 h-4 text-[#D9AF4A]" />
              <span>Admission &amp; Custody Status</span>
            </div>
            {custodySteps.length > 0 ? (
              <div className="p-4">
                <div className="relative">
                  <div className="absolute top-4 left-[10%] right-[10%] h-0.5 bg-[#D4D2C5]" />
                  <div className="grid grid-cols-5 gap-1.5 items-start text-center relative z-10">
                    {custodySteps.map((step) => (
                      <div key={step.label} className="flex flex-col items-center">
                        <div
                          className={`w-8 h-8 rounded-full flex items-center justify-center border-2 ${
                            step.done
                              ? "bg-[#246A3D] border-[#246A3D] text-white"
                              : "bg-[#F3F2EC] border-[#C9C6B8] text-[#8E958A]"
                          }`}
                        >
                          {step.done ? (
                            <Check className="w-4 h-4" />
                          ) : (
                            <span className="w-2 h-2 rounded-full bg-current opacity-40" />
                          )}
                        </div>
                        <div className="text-[10.5px] font-semibold text-[#1E3125] mt-2 leading-tight">
                          {step.label}
                        </div>
                        <div className="text-[9.5px] text-[#69776D] mt-0.5 truncate max-w-full">{step.sub}</div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              <div className="p-5 text-center text-[12.5px] text-[#5B6B5E]">
                Select or register a prisoner to track admission, ward allocation, and calling eligibility.
              </div>
            )}
          </section>

          {/* Active Cases & Incidents */}
          <section className="bg-white border border-[#DCD8C8] rounded-lg shadow-sm overflow-hidden flex-1 flex flex-col">
            <div className="px-4 py-2.5 bg-[#153523] text-white flex items-center justify-between">
              <div className="flex items-center gap-2 text-[13.5px] font-semibold">
                <Scale className="w-4 h-4 text-[#D9AF4A]" />
                <span>Case &amp; Incident Queue</span>
              </div>
              <Link
                href="/incidents"
                className="text-[12px] text-[#DCE7DF] hover:text-white inline-flex items-center gap-1"
              >
                View All <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>
            {recentIncidents.length > 0 ? (
              <div className="p-3 space-y-2">
                {recentIncidents.slice(0, 4).map((inc) => (
                  <Link
                    key={inc.id}
                    href="/incidents"
                    className="flex items-center justify-between gap-2 px-3 py-2 rounded border border-[#ECE9DC] bg-[#FAF9F5] hover:bg-[#F2EFE4] transition-colors"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[11px] font-semibold text-[#184029]">
                          {inc.reference_code}
                        </span>
                        <PriorityBadge priority={inc.priority} />
                      </div>
                      <div className="text-[12.5px] font-medium text-[#1C2C22] truncate mt-0.5">{inc.title}</div>
                    </div>
                    <StatusBadge status={inc.status} />
                  </Link>
                ))}
              </div>
            ) : (
              <div className="p-6 flex-1 flex flex-col items-center justify-center text-center">
                <ShieldCheck className="w-7 h-7 text-[#2E7D4F] mb-2" />
                <div className="text-[13px] font-semibold text-[#18291F]">No open cases</div>
                <p className="text-[12px] text-[#5B6B5E] mt-0.5">
                  Escalated voice intelligence alerts and officer-logged cases will appear here.
                </p>
              </div>
            )}
          </section>
        </div>

        {/* Right: Urgent Alerts + Recent Recordings */}
        <div className="lg:col-span-4 flex flex-col gap-4">
          {/* Urgent Alerts */}
          <section className="bg-white border border-[#DCD8C8] rounded-lg shadow-sm overflow-hidden">
            <div className="px-4 py-2.5 bg-[#7B2020] text-white flex items-center justify-between">
              <div className="flex items-center gap-2 text-[13.5px] font-semibold">
                <ShieldAlert className="w-4 h-4 text-[#FCD34D]" />
                <span>Urgent Alerts</span>
              </div>
              <Link
                href="/alerts"
                className="text-[12px] text-[#FDE8E8] hover:text-white inline-flex items-center gap-1"
              >
                View All <ArrowRight className="w-3.5 h-3.5" />
              </Link>
>>>>>>> upstream/main
            </div>
            {recentAlerts.length > 0 ? (
              <div className="p-3 space-y-2">
                {recentAlerts.slice(0, 3).map((item) => (
                  <Link
                    key={item.id}
                    href="/alerts"
                    className="flex items-center justify-between gap-2.5 p-2.5 rounded border border-[#EFE3E0] bg-[#FFFDFB] hover:bg-[#FDF5F3] transition-colors"
                  >
                    <div className="flex items-start gap-2.5 min-w-0">
                      <div className="w-7 h-7 rounded bg-[#FCE4E4] text-[#B32626] flex items-center justify-center shrink-0 mt-0.5">
                        <Activity className="w-4 h-4" />
                      </div>
                      <div className="min-w-0">
                        <div className="text-[12.5px] font-semibold text-[#1E2E23] truncate">{item.summary}</div>
                        <div className="text-[11px] text-[#617065] font-mono truncate">
                          {item.alert_code} · {formatDateTime(item.created_at)}
                        </div>
                      </div>
                    </div>
                    <PriorityBadge priority={item.priority} />
                  </Link>
                ))}
              </div>
            ) : (
              <div className="p-5 text-center">
                <div className="text-[13px] font-semibold text-[#18291F]">No alerts in queue</div>
                <p className="text-[12px] text-[#5B6B5E] mt-1">
                  Start live monitoring or upload a call recording to run real-time threat screening.
                </p>
                <div className="mt-3 flex items-center justify-center gap-2">
                  <Link
                    href="/live"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-[12px] font-semibold bg-[#184029] text-white rounded"
                  >
                    <Radio className="w-3.5 h-3.5" /> Live Monitor
                  </Link>
                  <Link
                    href="/recordings"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-[12px] font-medium bg-[#FAF9F5] border border-[#DCD8C8] text-[#1D2D23] rounded"
                  >
                    <Upload className="w-3.5 h-3.5" /> Upload Audio
                  </Link>
                </div>
              </div>
            )}
          </section>

          {/* Recent Audio Recordings & Evidence */}
          <section className="bg-white border border-[#DCD8C8] rounded-lg shadow-sm overflow-hidden flex-1 flex flex-col">
            <div className="px-4 py-2.5 bg-[#153523] text-white flex items-center justify-between">
              <div className="flex items-center gap-2 text-[13.5px] font-semibold">
                <FileText className="w-4 h-4 text-[#D9AF4A]" />
                <span>Recent Audio Evidence</span>
              </div>
              <Link
                href="/recordings"
                className="px-2.5 py-1 text-[11.5px] font-semibold bg-[#245439] hover:bg-[#2F6A49] border border-[#447D5D] rounded inline-flex items-center gap-1"
              >
                <Upload className="w-3 h-3" /> Upload
              </Link>
            </div>
            {recentRecordings.length > 0 ? (
              <div className="divide-y divide-[#ECE9DC]">
                {recentRecordings.slice(0, 4).map((rec) => (
                  <Link
                    key={rec.id}
                    href="/recordings"
                    className="px-3.5 py-2.5 flex items-center justify-between gap-2 hover:bg-[#FAF9F5] transition-colors"
                  >
                    <div className="min-w-0">
                      <div className="text-[12.5px] font-medium text-[#1D2D23] truncate">
                        {rec.original_filename}
                      </div>
                      <div className="text-[11px] text-[#66766B] font-mono">
                        {formatDuration(rec.duration_seconds)} ·{" "}
                        {rec.detected_languages.length > 0 ? rec.detected_languages.join(", ") : "Pending"}
                      </div>
                    </div>
                    <StatusBadge status={rec.processing_status} />
                  </Link>
                ))}
              </div>
            ) : (
              <div className="p-5 flex-1 flex flex-col items-center justify-center text-center">
                <FileAudio className="w-7 h-7 text-[#4F6556] mb-2" />
                <div className="text-[13px] font-semibold text-[#18291F]">No recordings uploaded</div>
                <p className="text-[12px] text-[#5B6B5E] mt-0.5">
                  Uploaded WAV, MP3, WebM, or M4A evidence files will appear here with SHA-256 verification.
                </p>
              </div>
            )}
          </section>
        </div>
      </div>

<<<<<<< HEAD
      {/* C. Recent Operational Activity & Recent Recordings */}
      <div className="grid lg:grid-cols-12 gap-5">
        <section className="lg:col-span-6 bg-white border border-[#E2E8E3] rounded-xl shadow-sm overflow-hidden">
          <div className="px-5 py-3 bg-[#064E32] text-white flex items-center justify-between">
            <h2 className="text-[14px] font-semibold text-white flex items-center gap-2">
              <ScrollText className="w-4 h-4 text-[#86EFAC]" /> Recent Operational Activity
            </h2>
            <Link href="/audit-logs" className="text-[12px] text-white/85 hover:text-white inline-flex items-center gap-1">
              All logs <ArrowRight className="w-3 h-3" />
=======
      {/* Bottom Row: Facility Statistics + Recent Operations */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Facility Statistics */}
        <section className="lg:col-span-6 bg-white border border-[#DCD8C8] rounded-lg shadow-sm overflow-hidden">
          <div className="px-4 py-2.5 bg-[#153523] text-white flex items-center justify-between">
            <div className="flex items-center gap-2 text-[13.5px] font-semibold">
              <Building2 className="w-4 h-4 text-[#D9AF4A]" />
              <span>
                Facility Statistics – {selectedPrisonObj ? selectedPrisonObj.name : "All Karnataka Facilities"}
              </span>
            </div>
            <Link
              href="/prisoners"
              className="text-[12px] text-[#DCE7DF] hover:text-white inline-flex items-center gap-1"
            >
              Manage Facilities <ArrowRight className="w-3.5 h-3.5" />
>>>>>>> upstream/main
            </Link>
          </div>
          {prisons.length > 0 ? (
            <div className="p-4 grid grid-cols-2 sm:grid-cols-4 gap-4 text-center">
              <div className="p-3 rounded bg-[#FAF9F5] border border-[#ECE9DC]">
                <div className="text-[22px] font-bold text-[#14291D] tabular-nums">
                  {selectedPrisonObj ? (selectedPrisonObj.is_active ? 1 : 0) : activeFacilities}
                </div>
                <div className="text-[11.5px] text-[#5B6B5E] mt-0.5">Active Facilities</div>
              </div>
              <div className="p-3 rounded bg-[#FAF9F5] border border-[#ECE9DC]">
                <div className="text-[22px] font-bold text-[#14291D] tabular-nums">
                  {selectedPrisonObj ? selectedPrisonObj.prisoner_count : filteredPrisoners.length}
                </div>
                <div className="text-[11.5px] text-[#5B6B5E] mt-0.5">Prisoners</div>
              </div>
              <div className="p-3 rounded bg-[#FAF9F5] border border-[#ECE9DC]">
                <div className="text-[22px] font-bold text-[#14291D] tabular-nums">
                  {selectedPrisonObj ? selectedPrisonObj.officer_count : totalOfficers}
                </div>
                <div className="text-[11.5px] text-[#5B6B5E] mt-0.5">Assigned Officers</div>
              </div>
              <div className="p-3 rounded bg-[#FAF9F5] border border-[#ECE9DC]">
                <div className="text-[22px] font-bold text-[#14291D] tabular-nums">
                  {selectedPrisonObj ? selectedPrisonObj.source_count : totalSources}
                </div>
                <div className="text-[11.5px] text-[#5B6B5E] mt-0.5">Audio Sources</div>
              </div>
            </div>
          ) : (
<<<<<<< HEAD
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
=======
            <div className="p-6 text-center">
              <div className="text-[13px] font-semibold text-[#18291F]">No prison facilities added yet</div>
              <p className="text-[12px] text-[#5B6B5E] mt-1">
                Create a facility in Prisoner Management to track prisoners, officers, and authorised audio feeds.
              </p>
            </div>
          )}
        </section>

        {/* Recent Operations (Live Audit Logs) */}
        <section className="lg:col-span-6 bg-white border border-[#DCD8C8] rounded-lg shadow-sm overflow-hidden">
          <div className="px-4 py-2.5 bg-[#153523] text-white flex items-center justify-between">
            <div className="flex items-center gap-2 text-[13.5px] font-semibold">
              <Clock className="w-4 h-4 text-[#D9AF4A]" />
              <span>Recent Operations</span>
            </div>
            <Link
              href="/audit-logs"
              className="text-[12px] text-[#DCE7DF] hover:text-white inline-flex items-center gap-1"
            >
              View Logs <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
          {recentAuditLogs.length > 0 ? (
            <div className="divide-y divide-[#ECE9DC]">
              {recentAuditLogs.slice(0, 4).map((log) => (
                <div
                  key={log.id}
                  className="px-4 py-2.5 grid grid-cols-12 gap-2 items-center text-[12.5px] hover:bg-[#FAF9F5]"
                >
                  <div className="col-span-5 font-medium text-[#18291F] truncate">
                    {log.action.replace(/_/g, " ")}
                  </div>
                  <div className="col-span-4 font-mono text-[11.5px] text-[#4C5D52] truncate">
                    {log.resource_type}
                  </div>
                  <div className="col-span-3 text-right text-[11.5px] text-[#66766B] tabular-nums truncate">
>>>>>>> upstream/main
                    {formatDateTime(log.created_at)}
                  </div>
                </div>
              ))}
            </div>
<<<<<<< HEAD
          )}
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
=======
          ) : (
            <div className="p-6 text-center">
              <div className="text-[13px] font-semibold text-[#18291F]">No operations logged yet</div>
              <p className="text-[12px] text-[#5B6B5E] mt-1">
                Every registration, audio upload, alert review, and case update is recorded here automatically.
              </p>
>>>>>>> upstream/main
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
