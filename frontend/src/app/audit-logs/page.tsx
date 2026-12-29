"use client";

import React, { useEffect, useState } from "react";
import { ScrollText, Search } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { EmptyState } from "@/components/EmptyState";
import { PageHeader, Skeleton } from "@/components/ui/Primitives";
import type { AuditLogItem } from "@/types";

export default function AuditLogsPage() {
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionFilter, setActionFilter] = useState("");
  const [actorFilter, setActorFilter] = useState("");
  const [resourceFilter, setResourceFilter] = useState("");

  useEffect(() => {
    const p = new URLSearchParams({ limit: "250" });
    if (actionFilter.trim()) p.set("action", actionFilter.trim());
    setLoading(true);
    apiFetch<AuditLogItem[]>(`/admin/audit-logs?${p.toString()}`)
      .then(setLogs)
      .catch(() => setLogs([]))
      .finally(() => setLoading(false));
  }, [actionFilter]);

  const filtered = logs.filter((l) => {
    const matchActor = !actorFilter.trim() || l.actor_email.toLowerCase().includes(actorFilter.toLowerCase()) || l.actor_role.toLowerCase().includes(actorFilter.toLowerCase());
    const matchRes = !resourceFilter || l.resource_type === resourceFilter;
    return matchActor && matchRes;
  });

  const resourceTypes = Array.from(new Set(logs.map((l) => l.resource_type))).sort();

  return (
    <div className="space-y-6">
      <PageHeader
        title="Audit Logs"
        description="Chronological record of authentication, evidence access, configuration updates, and officer review actions."
      />

      <div className="flex flex-wrap items-center gap-2.5">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-3.5 h-3.5 absolute left-3 top-2.5 text-ink-tertiary" />
          <input
            id="audit-action-filter"
            name="actionFilter"
            aria-label="Filter by action"
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
            placeholder="Filter by action (e.g. LOGIN, PRISONER, ALERT)…"
            className="w-full pl-8 pr-3 py-2 bg-canvas-surface border border-canvas-border rounded-sm text-[13px]"
          />
        </div>
        <input
          id="audit-actor-filter"
          name="actorFilter"
          aria-label="Filter by user or role"
          value={actorFilter}
          onChange={(e) => setActorFilter(e.target.value)}
          placeholder="Filter by user or role…"
          className="px-3 py-2 bg-canvas-surface border border-canvas-border rounded-sm text-[13px] w-52"
        />
        <select
          id="audit-resource-filter"
          name="resourceFilter"
          aria-label="Filter by resource"
          value={resourceFilter}
          onChange={(e) => setResourceFilter(e.target.value)}
          className="px-3 py-2 bg-canvas-surface border border-canvas-border rounded-sm text-[13px]"
        >
          <option value="">All Resources</option>
          {resourceTypes.map((r) => (
            <option key={r} value={r}>{r}</option>
          ))}
        </select>
      </div>

      <div className="bg-canvas-surface border border-canvas-border rounded-sm overflow-x-auto">
        {loading ? (
          <div className="p-6 space-y-3">
            <Skeleton className="h-8" />
            <Skeleton className="h-8" />
            <Skeleton className="h-8" />
          </div>
        ) : filtered.length === 0 ? (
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
              {filtered.map((l) => (
                <tr key={l.id} className="hover:bg-canvas-subtle/50">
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
    </div>
  );
}

