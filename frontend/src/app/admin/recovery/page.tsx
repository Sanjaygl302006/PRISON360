"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  FileCheck2,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatBytes, formatDateTime } from "@/lib/format";
import { EmptyState } from "@/components/EmptyState";

interface RecoveryStatus {
  overall_health: string;
  last_successful_backup_at?: string | null;
  next_scheduled_backup_at?: string | null;
  total_backups: number;
  total_verified_backups: number;
  failed_backups: number;
  pending_verification: number;
  storage_usage_bytes: number;
  configured_rpo_minutes: number;
  configured_rto_minutes: number;
  measured_last_rto_seconds?: number | null;
  encryption_key_configured: boolean;
}

interface BackupArtifact {
  id: string;
  backup_job_id: string;
  storage_destination: string;
  storage_reference: string;
  file_size_bytes: number;
  sha256_checksum: string;
  encryption_algorithm: string;
  is_encrypted: boolean;
  verification_status: string;
  retention_expires_at: string;
}

interface BackupJob {
  id: string;
  backup_name: string;
  backup_type: string;
  trigger_mode: string;
  status: string;
  created_by_name: string;
  started_at: string;
  completed_at?: string | null;
  last_error_summary: string;
  artifact?: BackupArtifact | null;
}

interface BackupSchedule {
  id: string;
  name: string;
  frequency: string;
  backup_type: string;
  categories: string[];
  retention_days: number;
  storage_destination: string;
  verification_enabled: boolean;
  is_enabled: boolean;
  next_run_at?: string | null;
}

interface RestoreJob {
  id: string;
  restore_code: string;
  backup_artifact_id: string;
  restore_target: string;
  recovery_reason: string;
  requested_by_id: string;
  requested_by_name: string;
  approved_by_name: string;
  status: string;
  duration_seconds: number;
  recovery_result: Record<string, unknown>;
  error_summary: string;
  created_at: string;
}

interface RecoveryEvent {
  id: string;
  event_type: string;
  severity: string;
  description: string;
  created_at: string;
}

type TabKey = "backups" | "schedules" | "restores" | "events";

export default function DisasterRecoveryPage() {
  const { user } = useAuth();
  const [tab, setTab] = useState<TabKey>("backups");
  const [status, setStatus] = useState<RecoveryStatus | null>(null);
  const [backups, setBackups] = useState<BackupJob[]>([]);
  const [schedules, setSchedules] = useState<BackupSchedule[]>([]);
  const [restores, setRestores] = useState<RestoreJob[]>([]);
  const [events, setEvents] = useState<RecoveryEvent[]>([]);
  const [manifestPreview, setManifestPreview] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  // Restore request form
  const [restoreArtifactId, setRestoreArtifactId] = useState("");
  const [restoreTarget, setRestoreTarget] = useState("ISOLATED_SANDBOX");
  const [restoreReason, setRestoreReason] = useState("");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [st, bks, sch, rst, evs] = await Promise.all([
        apiFetch<RecoveryStatus>("/admin/recovery/status"),
        apiFetch<BackupJob[]>("/admin/backups"),
        apiFetch<BackupSchedule[]>("/admin/backups/schedules"),
        apiFetch<RestoreJob[]>("/admin/restores"),
        apiFetch<RecoveryEvent[]>("/admin/recovery/events"),
      ]);
      setStatus(st);
      setBackups(bks);
      setSchedules(sch);
      setRestores(rst);
      setEvents(evs);
      const verifiedArt = bks.find((b) => b.artifact?.verification_status === "VERIFIED")?.artifact;
      if (!restoreArtifactId && verifiedArt) {
        setRestoreArtifactId(verifiedArt.id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Disaster Recovery Centre.");
    } finally {
      setLoading(false);
    }
  }, [restoreArtifactId]);

  useEffect(() => {
    void loadAll();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function handleCreateBackup() {
    setCreating(true);
    setNotice("");
    setError("");
    try {
      const created = await apiFetch<BackupJob>("/admin/backups", {
        method: "POST",
        body: JSON.stringify({ backup_type: "FULL", verify_after_create: true }),
      });
      setNotice(`Backup ${created.backup_name} created and verified (${created.status}).`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Backup creation failed.");
    } finally {
      setCreating(false);
    }
  }

  async function handleVerify(backupId: string) {
    setNotice("");
    setError("");
    try {
      const res = await apiFetch<{ verification_result: string }>(`/admin/backups/${backupId}/verify`, {
        method: "POST",
      });
      setNotice(`Integrity verification result: ${res.verification_result}`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed.");
    }
  }

  async function handleViewManifest(backupId: string) {
    try {
      const man = await apiFetch<Record<string, unknown>>(`/admin/backups/${backupId}/manifest`);
      setManifestPreview(man);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load manifest.");
    }
  }

  async function handleToggleSchedule(s: BackupSchedule) {
    try {
      await apiFetch("/admin/backups/schedules", {
        method: "PATCH",
        body: JSON.stringify({ id: s.id, is_enabled: !s.is_enabled }),
      });
      setNotice(`Schedule '${s.name}' updated.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update schedule.");
    }
  }

  async function handleRequestRestore(e: React.FormEvent) {
    e.preventDefault();
    setNotice("");
    setError("");
    try {
      const rj = await apiFetch<RestoreJob>("/admin/restores", {
        method: "POST",
        body: JSON.stringify({
          backup_artifact_id: restoreArtifactId,
          restore_target: restoreTarget,
          recovery_reason: restoreReason.trim(),
        }),
      });
      setRestoreReason("");
      setNotice(`Restore request ${rj.restore_code} created. An independent second admin must approve.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to request restore.");
    }
  }

  async function handleApproveRestore(restoreId: string) {
    setNotice("");
    setError("");
    try {
      const rj = await apiFetch<RestoreJob>(`/admin/restores/${restoreId}/approve`, {
        method: "POST",
        body: JSON.stringify({ remarks: "Approved via Disaster Recovery Centre." }),
      });
      setNotice(`Restore ${rj.restore_code} completed in ${rj.duration_seconds}s (${rj.status}).`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Restore approval failed.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="border-b border-canvas-border pb-4 flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-secondary">
            Business Continuity &amp; Encrypted Recovery
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink mt-1">
            Backup &amp; Disaster Recovery Centre
          </h1>
          <p className="text-[12.5px] text-ink-secondary mt-1">
            Monitor backup health, verify cryptographic manifests, and execute dual-authorized recovery workflows.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => void loadAll()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-canvas-border bg-white px-3 py-1.5 text-xs font-medium hover:bg-slate-50"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>
          <button
            disabled={creating}
            onClick={() => void handleCreateBackup()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#064E32] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#053e28] disabled:opacity-50"
          >
            <Play className="w-3.5 h-3.5" />
            {creating ? "Creating Backup..." : "Create Verified Backup"}
          </button>
        </div>
      </div>

      {status && (
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="rounded-xl border border-canvas-border bg-white p-3.5">
            <div className="text-[11px] font-semibold uppercase text-ink-secondary">Backup Health</div>
            <div className={`text-lg font-semibold mt-1 ${status.overall_health === "HEALTHY" ? "text-emerald-700" : "text-amber-700"}`}>
              {status.overall_health}
            </div>
            <div className="text-[11px] text-ink-tertiary">
              Key: {status.encryption_key_configured ? "AES-256-GCM Ready" : "Unencrypted (Dev)"}
            </div>
          </div>
          <div className="rounded-xl border border-canvas-border bg-white p-3.5">
            <div className="text-[11px] font-semibold uppercase text-ink-secondary">Verified Backups</div>
            <div className="text-lg font-semibold text-ink mt-1">
              {status.total_verified_backups} / {status.total_backups}
            </div>
            <div className="text-[11px] text-ink-tertiary">Failed: {status.failed_backups}</div>
          </div>
          <div className="rounded-xl border border-canvas-border bg-white p-3.5">
            <div className="text-[11px] font-semibold uppercase text-ink-secondary">Storage Usage</div>
            <div className="text-lg font-semibold text-ink mt-1">{formatBytes(status.storage_usage_bytes)}</div>
            <div className="text-[11px] text-ink-tertiary">Pending verify: {status.pending_verification}</div>
          </div>
          <div className="rounded-xl border border-canvas-border bg-white p-3.5">
            <div className="text-[11px] font-semibold uppercase text-ink-secondary">RPO / RTO Targets</div>
            <div className="text-lg font-semibold text-ink mt-1">
              {status.configured_rpo_minutes}m / {status.configured_rto_minutes}m
            </div>
            <div className="text-[11px] text-ink-tertiary">
              Last RTO: {status.measured_last_rto_seconds != null ? `${status.measured_last_rto_seconds}s` : "Not measured"}
            </div>
          </div>
          <div className="rounded-xl border border-canvas-border bg-white p-3.5">
            <div className="text-[11px] font-semibold uppercase text-ink-secondary">Last Successful</div>
            <div className="text-xs font-medium text-ink mt-1">
              {status.last_successful_backup_at ? formatDateTime(status.last_successful_backup_at) : "None yet"}
            </div>
          </div>
        </div>
      )}

      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs text-emerald-900 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{notice}</span>
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs text-rose-900 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="flex flex-wrap gap-1.5 border-b border-canvas-border pb-2">
        {(
          [
            ["backups", `Backups (${backups.length})`],
            ["schedules", `Schedules (${schedules.length})`],
            ["restores", `Restore Jobs (${restores.length})`],
            ["events", `Recovery Events (${events.length})`],
          ] as [TabKey, string][]
        ).map(([k, lbl]) => (
          <button
            key={k}
            onClick={() => setTab(k)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
              tab === k ? "bg-[#064E32] text-white" : "bg-white border border-canvas-border text-ink-secondary"
            }`}
          >
            {lbl}
          </button>
        ))}
      </div>

      {tab === "backups" && (
        <div className="space-y-4">
          {loading ? (
            <div className="text-xs text-ink-secondary">Loading backups...</div>
          ) : backups.length === 0 ? (
            <EmptyState icon={Database} title="No backups recorded" description="Create a manual verified backup to establish a recovery point." />
          ) : (
            <div className="rounded-xl border border-canvas-border bg-white overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-slate-50 border-b border-canvas-border text-ink-secondary">
                  <tr>
                    <th className="text-left px-3 py-2.5">Backup Name</th>
                    <th className="text-left px-3 py-2.5">Type</th>
                    <th className="text-left px-3 py-2.5">Size</th>
                    <th className="text-left px-3 py-2.5">Encryption</th>
                    <th className="text-left px-3 py-2.5">Status</th>
                    <th className="text-left px-3 py-2.5">Verification</th>
                    <th className="text-right px-3 py-2.5">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-canvas-border">
                  {backups.map((b) => (
                    <tr key={b.id}>
                      <td className="px-3 py-2.5 font-mono font-medium">{b.backup_name}</td>
                      <td className="px-3 py-2.5">{b.backup_type} ({b.trigger_mode})</td>
                      <td className="px-3 py-2.5">{b.artifact ? formatBytes(b.artifact.file_size_bytes) : "—"}</td>
                      <td className="px-3 py-2.5">{b.artifact?.encryption_algorithm || "NONE"}</td>
                      <td className="px-3 py-2.5">{b.status}</td>
                      <td className="px-3 py-2.5">{b.artifact?.verification_status || "—"}</td>
                      <td className="px-3 py-2.5 text-right space-x-2">
                        <button
                          onClick={() => void handleVerify(b.id)}
                          className="inline-flex items-center gap-1 rounded border border-canvas-border px-2 py-1 hover:bg-slate-50"
                        >
                          <FileCheck2 className="w-3 h-3" />
                          Verify
                        </button>
                        <button
                          onClick={() => void handleViewManifest(b.id)}
                          className="inline-flex items-center gap-1 rounded border border-canvas-border px-2 py-1 hover:bg-slate-50"
                        >
                          Manifest
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {manifestPreview && (
            <div className="rounded-xl border border-canvas-border bg-white p-4">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-semibold">Backup Manifest Preview</span>
                <button onClick={() => setManifestPreview(null)} className="text-xs text-ink-secondary hover:underline">
                  Close
                </button>
              </div>
              <pre className="text-[11px] font-mono bg-slate-50 p-3 rounded-lg overflow-x-auto max-h-64">
                {JSON.stringify(manifestPreview, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}

      {tab === "schedules" && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {schedules.map((s) => (
            <div key={s.id} className="rounded-xl border border-canvas-border bg-white p-4 space-y-2 text-xs">
              <div className="font-semibold text-sm text-ink">{s.name}</div>
              <div className="text-ink-secondary">Frequency: {s.frequency} • Retention: {s.retention_days} days</div>
              <div className="text-ink-tertiary">Destination: {s.storage_destination}</div>
              <button
                onClick={() => void handleToggleSchedule(s)}
                className="mt-2 rounded-lg border border-canvas-border px-3 py-1 font-medium hover:bg-slate-50"
              >
                {s.is_enabled ? "Enabled (Click to Pause)" : "Paused (Click to Enable)"}
              </button>
            </div>
          ))}
        </div>
      )}

      {tab === "restores" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <form onSubmit={handleRequestRestore} className="lg:col-span-5 rounded-xl border border-canvas-border bg-white p-4 space-y-3 text-xs">
            <div className="font-semibold text-sm text-ink flex items-center gap-1.5">
              <RotateCcw className="w-4 h-4 text-[#064E32]" />
              Request Disaster Recovery Restore
            </div>
            <div>
              <label className="block font-medium text-ink-secondary mb-1">Verified Recovery Point</label>
              <select
                value={restoreArtifactId}
                onChange={(e) => setRestoreArtifactId(e.target.value)}
                className="w-full rounded-lg border border-canvas-border px-2.5 py-2 bg-white"
              >
                {backups
                  .filter((b) => b.artifact?.verification_status === "VERIFIED")
                  .map((b) => (
                    <option key={b.id} value={b.artifact!.id}>
                      {b.backup_name} ({formatBytes(b.artifact!.file_size_bytes)})
                    </option>
                  ))}
              </select>
            </div>
            <div>
              <label className="block font-medium text-ink-secondary mb-1">Restore Target</label>
              <select
                value={restoreTarget}
                onChange={(e) => setRestoreTarget(e.target.value)}
                className="w-full rounded-lg border border-canvas-border px-2.5 py-2 bg-white"
              >
                <option value="ISOLATED_SANDBOX">ISOLATED_SANDBOX (Safe Validation)</option>
                <option value="STAGING">STAGING</option>
                <option value="PRODUCTION">PRODUCTION (Requires Pre-Restore Snapshot)</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-ink-secondary mb-1">Recovery Justification</label>
              <textarea
                rows={3}
                required
                minLength={5}
                value={restoreReason}
                onChange={(e) => setRestoreReason(e.target.value)}
                placeholder="Reason and expected recovery scope..."
                className="w-full rounded-lg border border-canvas-border px-2.5 py-2"
              />
            </div>
            <button
              type="submit"
              disabled={!restoreArtifactId}
              className="rounded-lg bg-[#064E32] px-4 py-2 font-semibold text-white hover:bg-[#053e28] disabled:opacity-50"
            >
              Submit Restore Request
            </button>
          </form>

          <div className="lg:col-span-7 space-y-2">
            {restores.map((r) => {
              const isSelf = r.requested_by_id === user?.id;
              return (
                <div key={r.id} className="rounded-xl border border-canvas-border bg-white p-4 text-xs space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-semibold">{r.restore_code}</span>
                    <span className="font-semibold text-emerald-800">{r.status}</span>
                  </div>
                  <div className="text-ink-secondary">
                    Target: {r.restore_target} • Requested by: {r.requested_by_name}
                  </div>
                  <div className="text-ink">{r.recovery_reason}</div>
                  {r.status === "PENDING_APPROVAL" && (
                    <div className="pt-2">
                      {isSelf ? (
                        <span className="inline-flex items-center gap-1 text-amber-800 bg-amber-50 px-2.5 py-1 rounded border border-amber-200">
                          <ShieldCheck className="w-3.5 h-3.5" />
                          Self-approval prohibited; second admin required.
                        </span>
                      ) : (
                        <button
                          onClick={() => void handleApproveRestore(r.id)}
                          className="rounded-lg bg-[#064E32] px-3 py-1.5 font-semibold text-white hover:bg-[#053e28]"
                        >
                          Approve &amp; Execute Restore
                        </button>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {tab === "events" && (
        <div className="space-y-2">
          {events.map((ev) => (
            <div key={ev.id} className="rounded-xl border border-canvas-border bg-white px-4 py-3 text-xs flex items-center justify-between gap-4">
              <div>
                <div className="font-semibold text-ink">{ev.event_type} ({ev.severity})</div>
                <div className="text-ink-secondary mt-0.5">{ev.description}</div>
              </div>
              <div className="text-ink-tertiary shrink-0">{formatDateTime(ev.created_at)}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
