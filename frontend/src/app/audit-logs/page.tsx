"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download, Lock, ScrollText, Search } from "lucide-react";
import { API_BASE, apiFetch, getStoredToken } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { EmptyState } from "@/components/EmptyState";
import { PageHeader, Skeleton } from "@/components/ui/Primitives";
import type { AuditLogItem } from "@/types";

export default function AuditLogsPage() {
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [selected, setSelected] = useState<AuditLogItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionFilter, setActionFilter] = useState("");
  const [actorFilter, setActorFilter] = useState("");
  const [resourceFilter, setResourceFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [offset, setOffset] = useState(0);
  const limit = 100;

  const loadLogs = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const p = new URLSearchParams({ limit: String(limit), offset: String(offset) });
      if (actionFilter.trim()) p.set("action", actionFilter.trim());
      if (actorFilter.trim()) p.set("actor", actorFilter.trim());
      if (resourceFilter) p.set("resource_type", resourceFilter);
      if (dateFrom) p.set("date_from", `${dateFrom}T00:00:00+00:00`);
      if (dateTo) p.set("date_to", `${dateTo}T23:59:59+00:00`);
      const list = await apiFetch<AuditLogItem[]>(`/admin/audit-logs?${p.toString()}`);
      setLogs(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load audit logs.");
      setLogs([]);
    } finally {
      setLoading(false);
    }
  }, [actionFilter, actorFilter, resourceFilter, dateFrom, dateTo, offset]);

  useEffect(() => {
    loadLogs();
  }, [loadLogs]);

  async function exportCsv() {
    const p = new URLSearchParams();
    if (actionFilter.trim()) p.set("action", actionFilter.trim());
    if (actorFilter.trim()) p.set("actor", actorFilter.trim());
    if (resourceFilter) p.set("resource_type", resourceFilter);
    const token = getStoredToken() || "";
    const res = await fetch(`${API_BASE}/admin/audit-logs/export.csv?${p.toString()}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "prison360_audit_logs.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  const resourceTypes = Array.from(new Set(logs.map((l) => l.resource_type))).sort();

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <PageHeader
          title="Audit Logs"
          description="Chronological, append-only record of authentication, evidence access, configuration updates, and officer review actions."
        />
        <div className="flex items-center gap-2 shrink-0">
          <span className="inline-flex items-center gap-1 px-2.5 py-1.5 text-[11.5px] bg-[#F7F9F7] border border-[#E2E8E3] text-[#064E32] rounded-sm font-medium">
            <Lock className="w-3 h-3" /> Append-Only Read-Only History
          </span>
          <button
            type="button"
            onClick={exportCsv}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-[12.5px] font-medium bg-[#064E32] hover:bg-[#138A50] text-white rounded-sm"
          >
            <Download className="w-3.5 h-3.5" /> Export CSV
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2.5">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-3.5 h-3.5 absolute left-3 top-2.5 text-ink-tertiary" />
          <input
            id="audit-action-filter"
            name="actionFilter"
            aria-label="Filter by action"
            value={actionFilter}
            onChange={(e) => { setOffset(0); setActionFilter(e.target.value); }}
            placeholder="Filter by action (e.g. LOGIN, PRISONER, ALERT)…"
            className="w-full pl-8 pr-3 py-2 bg-canvas-surface border border-canvas-border rounded-sm text-[13px]"
          />
        </div>
        <input
          id="audit-actor-filter"
          name="actorFilter"
          aria-label="Filter by user or role"
          value={actorFilter}
          onChange={(e) => { setOffset(0); setActorFilter(e.target.value); }}
          placeholder="Filter by user or role…"
          className="px-3 py-2 bg-canvas-surface border border-canvas-border rounded-sm text-[13px] w-44"
        />
        <select
          id="audit-resource-filter"
          name="resourceFilter"
          aria-label="Filter by resource"
          value={resourceFilter}
          onChange={(e) => { setOffset(0); setResourceFilter(e.target.value); }}
          className="px-3 py-2 bg-canvas-surface border border-canvas-border rounded-sm text-[13px]"
        >
          <option value="">All Resources</option>
          {resourceTypes.map((r) => (
            <option key={r} value={r}>{r}</option>
          ))}
        </select>
        <input
          id="audit-date-from"
          type="date"
          aria-label="Date from"
          value={dateFrom}
          onChange={(e) => { setOffset(0); setDateFrom(e.target.value); }}
          className="px-2.5 py-2 bg-canvas-surface border border-canvas-border rounded-sm text-[12.5px]"
        />
        <input
          id="audit-date-to"
          type="date"
          aria-label="Date to"
          value={dateTo}
          onChange={(e) => { setOffset(0); setDateTo(e.target.value); }}
          className="px-2.5 py-2 bg-canvas-surface border border-canvas-border rounded-sm text-[12.5px]"
        />
      </div>

      {error && (
        <div className="p-3 bg-critical-soft border border-critical/35 text-critical-dark text-[12.5px] rounded-sm">
          {error}
        </div>
      )}

      <div className="bg-canvas-surface border border-canvas-border rounded-sm overflow-x-auto">
        {loading ? (
          <div className="p-6 space-y-3">
            <Skeleton className="h-8" />
            <Skeleton className="h-8" />
            <Skeleton className="h-8" />
          </div>
        ) : logs.length === 0 ? (
          <EmptyState
            icon={ScrollText}
            title="No audit events match"
            description="Persisted operational actions and security events will appear here."
          />
        ) : (
          <table className="w-full text-left text-[12.5px]">
            <thead className="bg-canvas-subtle text-[11px] uppercase tracking-wider text-ink-secondary border-b border-canvas-border">
              <tr>
                <th className="px-4 py-3 font-medium">Timestamp</th>
                <th className="px-4 py-3 font-medium">Action</th>
                <th className="px-4 py-3 font-medium">User / Role</th>
                <th className="px-4 py-3 font-medium">Resource</th>
                <th className="px-4 py-3 font-medium">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-canvas-border">
              {logs.map((l) => (
                <tr key={l.id} onClick={() => setSelected(l)} className="hover:bg-canvas-subtle/50 cursor-pointer">
                  <td className="px-4 py-2.5 whitespace-nowrap text-ink-secondary tabular-nums">
                    {formatDateTime(l.created_at)}
                  </td>
                  <td className="px-4 py-2.5 font-mono font-medium text-ink whitespace-nowrap">
                    {l.action}
                  </td>
                  <td className="px-4 py-2.5 text-ink-secondary whitespace-nowrap">
                    {l.actor_email} <span className="font-mono text-[11px] text-ink-tertiary">({l.actor_role})</span>
                  </td>
                  <td className="px-4 py-2.5 font-mono text-[11.5px] text-ink-secondary whitespace-nowrap">
                    {l.resource_type}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-[11px] text-ink-tertiary max-w-[320px] truncate" title={JSON.stringify(l.details)}>
                    {Object.keys(l.details || {}).length > 0 ? JSON.stringify(l.details) : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {selected && (
        <div className="bg-white border border-canvas-border rounded-sm p-4 space-y-2 text-[12.5px]">
          <div className="flex items-center justify-between">
            <span className="font-mono font-semibold text-[#064E32]">{selected.action} · {selected.id}</span>
            <button type="button" onClick={() => setSelected(null)} className="text-xs text-ink-secondary underline">Close</button>
          </div>
          <div className="text-ink-secondary">
            Actor: {selected.actor_email} ({selected.actor_role}) · Resource: {selected.resource_type} {selected.resource_id || ""} · IP: {selected.ip_address || "n/a"}
          </div>
          <pre className="p-2.5 bg-canvas-subtle rounded-sm text-[11.5px] overflow-x-auto">
            {JSON.stringify(selected.details || {}, null, 2)}
          </pre>
        </div>
      )}

      <div className="flex items-center justify-between text-[12px] text-ink-secondary">
        <button
          type="button"
          disabled={offset === 0}
          onClick={() => setOffset((o) => Math.max(0, o - limit))}
          className="px-3 py-1 bg-white border border-canvas-border rounded-sm disabled:opacity-40"
        >
          Previous
        </button>
        <span>Showing {offset + 1}–{offset + logs.length}</span>
        <button
          type="button"
          disabled={logs.length < limit}
          onClick={() => setOffset((o) => o + limit)}
          className="px-3 py-1 bg-white border border-canvas-border rounded-sm disabled:opacity-40"
        >
          Next
        </button>
      </div>
    </div>
  );
}
