"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Activity, Cpu, Database, HardDrive, RefreshCw, ShieldAlert } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface SystemHealthMetrics {
  overall_status: string;
  checked_at: string;
  database: { connected: boolean; latency_ms: number };
  storage: { total_gb: number; free_gb: number; used_percent: number };
  queues: { pending_recordings: number; failed_recordings: number; active_live_sessions: number; failed_backups: number };
  ai_service: {
    asr_provider: string;
    asr_available: boolean;
    whisper_model: string;
    gpu_available: boolean;
    gpu_name: string | null;
    cpu_percent: number | null;
    ram_percent: number | null;
  };
  websockets: { alert_subscribers: number; live_subscribers: number };
  health_alerts: Array<{ code: string; severity: string; message: string }>;
}

export default function SystemHealthPage() {
  const [metrics, setMetrics] = useState<SystemHealthMetrics | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    setError("");
    apiFetch<SystemHealthMetrics>("/system-health/metrics")
      .then(setMetrics)
      .catch((e) => setError(e instanceof Error ? e.message : "Unable to load system health metrics."))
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
            <Activity className="w-5 h-5 text-[#064E32]" />
            System Health Monitoring Centre
          </h1>
          <p className="text-[13px] text-ink-secondary">
            Real-time operational health across database, storage, local Whisper ASR, and WebSocket services.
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

      {metrics && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="p-4 bg-canvas-surface border border-canvas-border rounded-sm">
              <div className="text-[11px] uppercase text-ink-secondary flex items-center gap-1.5">
                <Activity className="w-3.5 h-3.5 text-[#138A50]" /> Overall Status
              </div>
              <div className="text-2xl font-bold text-[#064E32] mt-1">{metrics.overall_status}</div>
              <div className="text-[11px] text-ink-tertiary">WS: {metrics.websockets.alert_subscribers} alerts · {metrics.websockets.live_subscribers} live</div>
            </div>
            <div className="p-4 bg-canvas-surface border border-canvas-border rounded-sm">
              <div className="text-[11px] uppercase text-ink-secondary flex items-center gap-1.5">
                <Database className="w-3.5 h-3.5 text-[#138A50]" /> Database
              </div>
              <div className="text-2xl font-bold text-ink mt-1">{metrics.database.connected ? "ONLINE" : "DOWN"}</div>
              <div className="text-[11px] text-ink-tertiary">Latency: {metrics.database.latency_ms} ms</div>
            </div>
            <div className="p-4 bg-canvas-surface border border-canvas-border rounded-sm">
              <div className="text-[11px] uppercase text-ink-secondary flex items-center gap-1.5">
                <HardDrive className="w-3.5 h-3.5 text-[#138A50]" /> Storage
              </div>
              <div className="text-2xl font-bold text-ink mt-1">{metrics.storage.used_percent}% used</div>
              <div className="text-[11px] text-ink-tertiary">{metrics.storage.free_gb} GB free of {metrics.storage.total_gb} GB</div>
            </div>
            <div className="p-4 bg-canvas-surface border border-canvas-border rounded-sm">
              <div className="text-[11px] uppercase text-ink-secondary flex items-center gap-1.5">
                <Cpu className="w-3.5 h-3.5 text-[#138A50]" /> AI &amp; Compute
              </div>
              <div className="text-2xl font-bold text-ink mt-1">{metrics.ai_service.asr_available ? "ASR READY" : "ASR OFFLINE"}</div>
              <div className="text-[11px] text-ink-tertiary">
                {metrics.ai_service.whisper_model} · {metrics.ai_service.gpu_available ? metrics.ai_service.gpu_name : "CPU mode"}
              </div>
            </div>
          </div>

          <section className="bg-canvas-surface border border-canvas-border rounded-sm p-5 space-y-3">
            <h2 className="text-sm font-semibold text-ink flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-[#138A50]" />
              Active System Health Alerts ({metrics.health_alerts.length})
            </h2>
            {metrics.health_alerts.length === 0 ? (
              <div className="text-[13px] text-ink-secondary">All monitored services are operating normally.</div>
            ) : (
              <div className="space-y-2">
                {metrics.health_alerts.map((a) => (
                  <div key={a.code} className="p-3 bg-[#F7F9F7] border border-canvas-border rounded-sm flex items-center justify-between text-[12.5px]">
                    <div>
                      <span className="font-mono font-semibold text-[#064E32] mr-2">[{a.code}]</span>
                      <span>{a.message}</span>
                    </div>
                    <span className="px-2 py-0.5 text-[11px] font-semibold bg-white border border-canvas-border rounded-sm">{a.severity}</span>
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
