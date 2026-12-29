"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Bell, Search } from "lucide-react";
import { apiFetch, protectedAudioUrl } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, formatDuration } from "@/lib/format";
import { PriorityBadge, StatusBadge } from "@/components/Badges";
import type { AlertItem } from "@/types";

const ALERT_STATUSES = ["", "NEW", "ACKNOWLEDGED", "UNDER_REVIEW", "ESCALATED", "RESOLVED", "FALSE_POSITIVE"];
const PRIORITIES = ["", "CRITICAL", "HIGH", "MEDIUM", "LOW"];

export default function AlertsPage() {
  const { hasPermission } = useAuth();
  const canManage = hasPermission("alerts:manage");
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [selected, setSelected] = useState<AlertItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [search, setSearch] = useState("");
  const [remarks, setRemarks] = useState("");
  const [saving, setSaving] = useState(false);
  const [translateLang, setTranslateLang] = useState("en");
  const [translating, setTranslating] = useState(false);
  const [translatedExcerpt, setTranslatedExcerpt] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      if (statusFilter) params.set("status", statusFilter);
      if (priorityFilter) params.set("priority", priorityFilter);
      if (search) params.set("search", search);
      const list = await apiFetch<AlertItem[]>(`/alerts?${params.toString()}`);
      const rank: Record<string, number> = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3, INFO: 4 };
      list.sort((a, b) => {
        const diff = (rank[a.priority] ?? 9) - (rank[b.priority] ?? 9);
        if (diff !== 0) return diff;
        return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
      });
      setAlerts(list);
      const targetId = typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("id") : null;
      if (targetId) {
        const found = list.find((a) => a.id === targetId);
        if (found) {
          setSelected(found);
          setRemarks(found.officer_remarks || "");
          return;
        }
      }
      if (selected) {
        const updated = list.find((a) => a.id === selected.id);
        if (updated) setSelected(updated);
      } else if (list.length > 0) {
        setSelected(list[0]);
        setRemarks(list[0].officer_remarks || "");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load alerts.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, priorityFilter, search, selected]);

  const loadRef = useRef(load);
  useEffect(() => {
    loadRef.current = load;
  }, [load]);

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusFilter, priorityFilter, search]);

  useEffect(() => {
    const onAlert = () => {
      loadRef.current();
    };
    window.addEventListener("prison360:alert", onAlert);
    window.addEventListener("prison360:alert_updated", onAlert);
    return () => {
      window.removeEventListener("prison360:alert", onAlert);
      window.removeEventListener("prison360:alert_updated", onAlert);
    };
  }, []);

  async function applyAction(newStatus: string) {
    if (!selected) return;
    setSaving(true);
    setActionError("");
    try {
      const updated = await apiFetch<AlertItem>(`/alerts/${selected.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: newStatus, officer_remarks: remarks }),
      });
      setSelected(updated);
      setAlerts((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not update alert.");
    } finally {
      setSaving(false);
    }
  }

  async function translateSelected() {
    if (!selected?.excerpt) return;
    setTranslating(true);
    try {
      const res = await apiFetch<{ translated_text: string }>("/translate", {
        method: "POST",
        body: JSON.stringify({ text: selected.excerpt, target_lang: translateLang }),
      });
      setTranslatedExcerpt(res.translated_text);
    } catch {
      setTranslatedExcerpt("Translation unavailable right now.");
    } finally {
      setTranslating(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="border-b border-canvas-border pb-4 flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-secondary">
            Module 4 · Real-Time Notification &amp; Triage
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink mt-1">
            Alert Management
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 absolute left-2.5 top-2.5 text-ink-tertiary" />
            <input
              id="alerts-search"
              name="search"
              aria-label="Search alerts"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search alerts…"
              className="pl-8 pr-3 py-1.5 bg-white border border-canvas-border rounded-sm text-[13px] w-48 focus:outline-none focus:border-obsidian"
            />
          </div>
          <select
            id="alerts-priority-filter"
            name="priorityFilter"
            aria-label="Filter by priority"
            value={priorityFilter}
            onChange={(e) => setPriorityFilter(e.target.value)}
            className="px-2.5 py-1.5 bg-white border border-canvas-border rounded-sm text-[13px]"
          >
            {PRIORITIES.map((p) => (
              <option key={p} value={p}>{p || "All Priorities"}</option>
            ))}
          </select>
          <select
            id="alerts-status-filter"
            name="statusFilter"
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-2.5 py-1.5 bg-white border border-canvas-border rounded-sm text-[13px]"
          >
            {ALERT_STATUSES.map((s) => (
              <option key={s} value={s}>{s ? s.replace(/_/g, " ") : "All Statuses"}</option>
            ))}
          </select>
        </div>
      </div>

      {/* Summary Count Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        {[
          { label: "Critical", count: alerts.filter((a) => a.priority === "CRITICAL").length, cls: "bg-[#FEF2F2] border-[#FECACA] text-[#991B1B]" },
          { label: "High", count: alerts.filter((a) => a.priority === "HIGH").length, cls: "bg-[#FFFBEB] border-[#FDE68A] text-[#92400E]" },
          { label: "Medium", count: alerts.filter((a) => a.priority === "MEDIUM").length, cls: "bg-[#EFF6FF] border-[#BFDBFE] text-[#1E40AF]" },
          { label: "Low", count: alerts.filter((a) => a.priority === "LOW").length, cls: "bg-[#F7F9F7] border-[#E2E8E3] text-[#17231D]" },
        ].map((card) => (
          <div key={card.label} className={`border rounded-sm px-4 py-3 ${card.cls}`}>
            <div className="text-[11px] font-semibold uppercase tracking-wider opacity-80">{card.label}</div>
            <div className="text-xl font-bold tabular-nums mt-0.5">{card.count}</div>
          </div>
        ))}
      </div>

      <div className="grid lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 bg-white border border-canvas-border rounded-sm divide-y divide-canvas-border max-h-[680px] overflow-y-auto">
          {loading ? (
            <div className="p-8 text-center text-sm text-ink-tertiary">Loading alerts…</div>
          ) : error ? (
            <div className="p-6 text-center text-sm text-critical-dark">{error}</div>
          ) : alerts.length === 0 ? (
            <div className="p-8 text-center text-sm text-ink-tertiary">No matching alerts found.</div>
          ) : (
            alerts.map((a) => {
              const active = selected?.id === a.id;
              return (
                <button
                  key={a.id}
                  onClick={() => {
                    setSelected(a);
                    setRemarks(a.officer_remarks || "");
                    setTranslatedExcerpt("");
                  }}
                  className={`w-full text-left px-4 py-3.5 transition-colors ${active ? "bg-[#FAF6E6] border-l-2 border-l-[#4A5D3F]" : "hover:bg-[#FAF6E6]/40"}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <PriorityBadge priority={a.priority} />
                      <span className={`font-mono text-[11px] ${active ? "text-[#36462E] font-medium" : "text-ink-secondary"}`}>{a.alert_code}</span>
                    </div>
                    <StatusBadge status={a.status} />
                  </div>
                  <div className={`text-[13px] font-medium mt-1.5 ${active ? "text-[#36462E] font-semibold" : "text-ink"}`}>
                    {a.summary}
                  </div>
                  <div className="text-[11.5px] mt-0.5 line-clamp-1 text-ink-secondary">
                    “{a.excerpt}”
                  </div>
                </button>
              );
            })
          )}
        </div>

        <div className="lg:col-span-7">
          {!selected ? (
            <div className="bg-white border border-canvas-border rounded-sm p-12 text-center text-sm text-ink-secondary">
              Select an alert to review details and record officer remarks.
            </div>
          ) : (
            <div className="bg-white border border-canvas-border rounded-sm p-5 space-y-5">
              <div className="flex items-start justify-between gap-3 flex-wrap border-b border-canvas-border pb-4">
                <div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <Bell className="w-4 h-4 text-amberx" />
                    <span className="font-mono text-[12px] text-ink-secondary">{selected.alert_code}</span>
                    <PriorityBadge priority={selected.priority} />
                    <StatusBadge status={selected.status} />
                  </div>
                  <h2 className="text-lg font-semibold text-ink mt-1.5">{selected.summary}</h2>
                  <div className="text-[12px] text-ink-secondary mt-1">
                    {selected.category_name} · Timestamp {formatDuration(selected.timestamp_sec)} · Created {formatDateTime(selected.created_at)}
                  </div>
                </div>
                {selected.recording_id && (
                  <Link
                    href={`/recordings?id=${selected.recording_id}`}
                    className="px-3 py-1.5 text-[12px] font-medium bg-canvas border border-canvas-border hover:border-obsidian rounded-sm"
                  >
                    Open Recording
                  </Link>
                )}
              </div>

              <div>
                <div className="flex items-center justify-between gap-2 flex-wrap mb-1.5">
                  <span className="text-[11px] uppercase tracking-wider font-semibold text-ink-secondary">
                    Flagged Transcript &amp; Translation
                  </span>
                  <div className="flex items-center gap-1.5">
                    <select
                      id="alert-translate-lang"
                      name="translateLang"
                      aria-label="Translate excerpt language"
                      value={translateLang}
                      onChange={(e) => setTranslateLang(e.target.value)}
                      className="px-2 py-1 text-[11.5px] bg-canvas border border-canvas-border rounded-sm"
                    >
                      <option value="en">English</option>
                      <option value="kn">Kannada (ಕನ್ನಡ)</option>
                      <option value="hi">Hindi (हिन्दी)</option>
                      <option value="ta">Tamil (தமிழ்)</option>
                      <option value="te">Telugu (తెలుగు)</option>
                    </select>
                    <button
                      type="button"
                      onClick={translateSelected}
                      disabled={translating}
                      className="px-2.5 py-1 text-[11.5px] font-medium bg-[#064E32] hover:bg-[#138A50] text-white rounded-sm disabled:opacity-40"
                    >
                      {translating ? "Translating…" : "Translate"}
                    </button>
                  </div>
                </div>
                <blockquote className="p-3.5 bg-canvas-subtle border-l-2 border-critical text-[13.5px] leading-relaxed text-ink">
                  “{selected.excerpt}”
                </blockquote>
                {translatedExcerpt && (
                  <p className="mt-2 p-3 bg-[#F7F9F7] border border-[#E2E8E3] rounded-sm text-[13px] text-[#064E32]">
                    {translatedExcerpt}
                  </p>
                )}
              </div>

              {/* Keywords, Category & Why Flagged */}
              <div className="p-3.5 bg-canvas-subtle/60 border border-canvas-border rounded-sm space-y-2">
                <div className="flex items-center justify-between gap-2 flex-wrap text-[12px]">
                  <span className="font-semibold text-ink">Category: {selected.category_name} ({selected.category_code})</span>
                  <span className="font-mono text-ink-secondary">Timestamp: {formatDuration(selected.timestamp_sec)}</span>
                </div>
                {selected.matched_signals && selected.matched_signals.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-secondary mr-1">Keywords:</span>
                    {selected.matched_signals.map((kw) => (
                      <span
                        key={kw}
                        className="px-2 py-0.5 text-[11px] font-medium bg-white border border-critical/40 text-critical rounded-sm"
                      >
                        {kw}
                      </span>
                    ))}
                  </div>
                )}
                {selected.explanation && (
                  <p className="text-[12px] text-ink-secondary">{selected.explanation}</p>
                )}
              </div>

              {/* Direct Evidence Audio & Chain-of-Custody Links */}
              {selected.recording_id && (
                <div className="p-4 bg-[#FAF6E6] border border-[#E2DCC5] rounded-sm space-y-2.5">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <span className="text-[11px] font-bold uppercase tracking-wider text-[#36462E]">
                      Attached Audio Evidence
                    </span>
                    <div className="flex items-center gap-2 text-[11.5px] font-medium">
                      <Link href={`/recordings?id=${selected.recording_id}`} className="text-[#4A5D3F] hover:underline">
                        Full Recording →
                      </Link>
                      <span className="text-canvas-border">|</span>
                      <Link href="/evidence" className="text-[#4A5D3F] hover:underline">
                        Evidence Vault →
                      </Link>
                      <span className="text-canvas-border">|</span>
                      <Link href="/incidents" className="text-[#4A5D3F] hover:underline">
                        Case Record →
                      </Link>
                    </div>
                  </div>
                  <audio
                    controls
                    preload="metadata"
                    src={protectedAudioUrl(selected.recording_id)}
                    className="w-full h-9"
                  />
                </div>
              )}

              <div>
                <label htmlFor="alert-officer-remarks" className="block text-[11px] uppercase tracking-wider font-semibold text-ink-secondary mb-1.5">
                  Officer Remarks &amp; Verification Notes
                </label>
                <textarea
                  id="alert-officer-remarks"
                  name="remarks"
                  value={remarks}
                  onChange={(e) => setRemarks(e.target.value)}
                  rows={3}
                  className="w-full px-3 py-2 bg-canvas border border-canvas-border rounded-sm text-sm focus:outline-none focus:border-obsidian"
                  placeholder="Document verification findings before confirming, escalating, or marking false alarm…"
                />
              </div>

              {actionError && (
                <div className="p-2.5 bg-critical-soft border border-critical/35 rounded-sm text-[12.5px] text-critical-dark">
                  {actionError}
                </div>
              )}

              {canManage ? (
                <div className="flex flex-wrap gap-2">
                  <button
                    disabled={saving || selected.status === "RESOLVED" || selected.status === "FALSE_POSITIVE"}
                    onClick={() => applyAction("CONFIRMED")}
                    className="px-3 py-1.5 text-[12.5px] font-medium bg-[#064E32] text-white rounded-sm hover:bg-[#138A50] disabled:opacity-40"
                  >
                    Confirm
                  </button>
                  <button
                    disabled={saving || selected.status === "RESOLVED" || selected.status === "FALSE_POSITIVE"}
                    onClick={() => applyAction("FALSE_POSITIVE")}
                    className="px-3 py-1.5 text-[12.5px] font-medium bg-critical-soft border border-critical/30 text-critical-dark rounded-sm disabled:opacity-40"
                  >
                    False alarm
                  </button>
                  <button
                    disabled={saving || selected.status === "RESOLVED" || selected.status === "FALSE_POSITIVE" || selected.status === "ESCALATED"}
                    onClick={() => applyAction("ESCALATED")}
                    className="px-3 py-1.5 text-[12.5px] font-medium bg-[#FFFBEB] border border-[#FDE68A] text-[#92400E] rounded-sm disabled:opacity-40"
                  >
                    Escalate
                  </button>
                  <button
                    disabled={saving || selected.status === "RESOLVED" || selected.status === "FALSE_POSITIVE"}
                    onClick={() => applyAction("RESOLVED")}
                    className="px-3 py-1.5 text-[12.5px] font-medium bg-success text-white rounded-sm disabled:opacity-40"
                  >
                    Resolve
                  </button>
                </div>
              ) : (
                <div className="text-[12px] text-ink-tertiary">
                  Read-only role: alert review and escalation actions require officer permissions.
                </div>
              )}

              <div className="pt-4 border-t border-canvas-border">
                <div className="text-[11px] uppercase tracking-wider font-semibold text-ink-secondary mb-2.5">
                  Review History
                </div>
                <div className="space-y-2">
                  {selected.history.map((h, i) => (
                    <div key={i} className="text-[12px] flex items-start justify-between gap-3 py-1.5 border-b border-canvas-border/60 last:border-0">
                      <div>
                        <span className="font-mono font-medium text-ink">{h.action}</span>
                        <span className="text-ink-secondary"> — {h.note}</span>
                        <div className="text-[11px] text-ink-tertiary">{h.actor}</div>
                      </div>
                      <span className="text-[11px] text-ink-tertiary whitespace-nowrap">{formatDateTime(h.timestamp)}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

