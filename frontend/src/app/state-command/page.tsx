"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Building2, MapPin, RefreshCw, ShieldAlert } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface FacilityMetric {
  prison_id: string;
  code: string;
  name: string;
  location: string;
  district: string;
  state: string;
  operational_status: string;
  is_active: boolean;
  recordings_total: number;
  recordings_failed: number;
  active_live_sessions: number;
  open_alerts: number;
  critical_alerts: number;
  open_incidents: number;
  pending_evidence_approvals: number;
}

interface StateDashboard {
  scope: string;
  total_prisons: number;
  active_prisons: number;
  active_live_sessions: number;
  recordings_total: number;
  recordings_failed: number;
  open_alerts: number;
  critical_alerts: number;
  open_incidents: number;
  pending_evidence_approvals: number;
  system_availability: string;
  facilities: FacilityMetric[];
}

export default function StateCommandPage() {
  const [data, setData] = useState<StateDashboard | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    setError("");
    apiFetch<StateDashboard>("/state-command/dashboard")
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load state command data."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-xl font-bold text-ink flex items-center gap-2">
            <Building2 className="w-5 h-5 text-[#064E32]" />
            Multi-Prison State Command Centre
          </h1>
          <p className="text-[13px] text-ink-secondary">
            Aggregated facility-level operational status with strict prison-level data isolation.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-[#064E32] hover:bg-[#138A50] text-white text-xs font-medium rounded-sm disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="p-3 bg-critical-soft border border-critical/35 rounded-sm text-[13px] text-critical-dark">
          {error}
        </div>
      )}

      {data && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="p-4 bg-canvas-surface border border-canvas-border rounded-sm">
              <div className="text-[11px] uppercase text-ink-secondary">Registered Prisons</div>
              <div className="text-2xl font-bold text-[#064E32] mt-1">{data.total_prisons}</div>
              <div className="text-[11px] text-ink-tertiary">{data.active_prisons} active · {data.scope}</div>
            </div>
            <div className="p-4 bg-canvas-surface border border-canvas-border rounded-sm">
              <div className="text-[11px] uppercase text-ink-secondary">Active Live Sessions</div>
              <div className="text-2xl font-bold text-ink mt-1">{data.active_live_sessions}</div>
              <div className="text-[11px] text-ink-tertiary">{data.recordings_total} total recordings</div>
            </div>
            <div className="p-4 bg-canvas-surface border border-canvas-border rounded-sm">
              <div className="text-[11px] uppercase text-ink-secondary">Open / Critical Alerts</div>
              <div className="text-2xl font-bold text-critical-dark mt-1">
                {data.open_alerts} <span className="text-sm font-normal text-ink-tertiary">({data.critical_alerts} critical)</span>
              </div>
              <div className="text-[11px] text-ink-tertiary">{data.open_incidents} open incidents</div>
            </div>
            <div className="p-4 bg-canvas-surface border border-canvas-border rounded-sm">
              <div className="text-[11px] uppercase text-ink-secondary">Pending Approvals</div>
              <div className="text-2xl font-bold text-ink mt-1">{data.pending_evidence_approvals}</div>
              <div className="text-[11px] text-ink-tertiary">Availability: {data.system_availability}</div>
            </div>
          </div>

          <section className="bg-canvas-surface border border-canvas-border rounded-sm p-5 space-y-3">
            <h2 className="text-sm font-semibold text-ink flex items-center gap-2">
              <MapPin className="w-4 h-4 text-[#138A50]" />
              Facility Overview &amp; Comparison
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[12.5px] border-collapse">
                <thead>
                  <tr className="border-b border-canvas-border text-ink-secondary uppercase text-[11px]">
                    <th className="py-2 pr-3">Code</th>
                    <th className="py-2 pr-3">Facility</th>
                    <th className="py-2 pr-3">District / State</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3 text-right">Recordings</th>
                    <th className="py-2 pr-3 text-right">Live</th>
                    <th className="py-2 pr-3 text-right">Open Alerts</th>
                    <th className="py-2 pr-3 text-right">Incidents</th>
                    <th className="py-2 text-right">Approvals</th>
                  </tr>
                </thead>
                <tbody>
                  {data.facilities.map((f) => (
                    <tr key={f.prison_id} className="border-b border-canvas-border/60">
                      <td className="py-2.5 pr-3 font-mono font-semibold text-[#064E32]">{f.code}</td>
                      <td className="py-2.5 pr-3 font-medium text-ink">{f.name}</td>
                      <td className="py-2.5 pr-3 text-ink-secondary">
                        {[f.district, f.state].filter(Boolean).join(", ") || f.location || "—"}
                      </td>
                      <td className="py-2.5 pr-3">
                        <span className="px-2 py-0.5 rounded-sm text-[11px] font-medium bg-[#F7F9F7] border border-[#138A50]/35 text-[#064E32]">
                          {f.operational_status}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 text-right font-mono">{f.recordings_total}</td>
                      <td className="py-2.5 pr-3 text-right font-mono">{f.active_live_sessions}</td>
                      <td className="py-2.5 pr-3 text-right font-mono">{f.open_alerts}</td>
                      <td className="py-2.5 pr-3 text-right font-mono">{f.open_incidents}</td>
                      <td className="py-2.5 text-right font-mono">{f.pending_evidence_approvals}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex items-start gap-2 text-[11.5px] text-ink-tertiary pt-1">
              <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5 text-[#138A50]" />
              <span>
                Raw alert counts reflect call volume and rule matches across facilities and must not be used as a measure of prison quality or officer performance.
              </span>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
