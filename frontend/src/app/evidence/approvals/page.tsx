"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  Download,
  FileLock2,
  Plus,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { API_BASE, apiFetch, getStoredToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatBytes, formatDateTime } from "@/lib/format";
import { EmptyState } from "@/components/EmptyState";
import type {
  EvidenceApprovalPolicy,
  EvidenceApprovalRequest,
  EvidenceItem,
} from "@/types";

type TabKey = "inbox" | "mine" | "all" | "create" | "policies";

const STATUS_BADGE: Record<string, string> = {
  PENDING: "bg-amber-50 text-amber-800 border-amber-200",
  APPROVED: "bg-sky-50 text-sky-800 border-sky-200",
  EXECUTED: "bg-emerald-50 text-emerald-800 border-emerald-200",
  REJECTED: "bg-rose-50 text-rose-800 border-rose-200",
  CANCELLED: "bg-slate-100 text-slate-700 border-slate-200",
  EXPIRED: "bg-orange-50 text-orange-800 border-orange-200",
  EXECUTION_FAILED: "bg-red-100 text-red-900 border-red-300",
};

const RISK_BADGE: Record<string, string> = {
  CRITICAL: "bg-rose-100 text-rose-800 border-rose-200",
  HIGH: "bg-amber-100 text-amber-800 border-amber-200",
  MEDIUM: "bg-sky-100 text-sky-800 border-sky-200",
  LOW: "bg-slate-100 text-slate-700 border-slate-200",
};

export default function EvidenceApprovalsPage() {
  const { user } = useAuth();
  const roleCode = (user?.role?.code || "").toUpperCase();
  const isAdmin = roleCode === "SUPER_ADMIN" || roleCode === "ADMIN";
  const isAuditor = roleCode === "AUDITOR";

  const [tab, setTab] = useState<TabKey>("inbox");
  const [requests, setRequests] = useState<EvidenceApprovalRequest[]>([]);
  const [selected, setSelected] = useState<EvidenceApprovalRequest | null>(null);
  const [policies, setPolicies] = useState<EvidenceApprovalPolicy[]>([]);
  const [evidenceItems, setEvidenceItems] = useState<EvidenceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  // Decision form state
  const [decisionRemarks, setDecisionRemarks] = useState("");
  const [acting, setActing] = useState(false);

  // Create request form state
  const [newEvidenceId, setNewEvidenceId] = useState("");
  const [newActionType, setNewActionType] = useState("RESTRICTED_EXPORT");
  const [newReason, setNewReason] = useState("");
  const [newRetentionDays, setNewRetentionDays] = useState("730");
  const [newLegalHold, setNewLegalHold] = useState(true);
  const [newTargetCustodianId, setNewTargetCustodianId] = useState("");
  const [creating, setCreating] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [reqs, pols, evs] = await Promise.all([
        apiFetch<EvidenceApprovalRequest[]>("/evidence/approval-requests?limit=100"),
        apiFetch<EvidenceApprovalPolicy[]>("/admin/evidence/approval-policies"),
        apiFetch<EvidenceItem[]>("/evidence"),
      ]);
      setRequests(reqs);
      setPolicies(pols);
      setEvidenceItems(evs);
      if (!newEvidenceId && evs.length > 0) {
        setNewEvidenceId(evs[0].id);
      }
      if (selected) {
        const refreshed = await apiFetch<EvidenceApprovalRequest>(`/evidence/approval-requests/${selected.id}`);
        setSelected(refreshed);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load approval requests.");
    } finally {
      setLoading(false);
    }
  }, [newEvidenceId, selected]);

  useEffect(() => {
    void loadAll();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function selectRequest(reqId: string) {
    setNotice("");
    setError("");
    try {
      const detail = await apiFetch<EvidenceApprovalRequest>(`/evidence/approval-requests/${reqId}`);
      setSelected(detail);
      setDecisionRemarks("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load request detail.");
    }
  }

  async function handleDecision(mode: "approve" | "reject" | "cancel") {
    if (!selected) return;
    setActing(true);
    setNotice("");
    setError("");
    try {
      const updated = await apiFetch<EvidenceApprovalRequest>(
        `/evidence/approval-requests/${selected.id}/${mode}`,
        {
          method: "POST",
          body: JSON.stringify({ remarks: decisionRemarks.trim() }),
        }
      );
      setSelected(updated);
      setDecisionRemarks("");
      setNotice(`Request ${updated.request_code} transitioned to ${updated.status}.`);
      const list = await apiFetch<EvidenceApprovalRequest[]>("/evidence/approval-requests?limit=100");
      setRequests(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to ${mode} request.`);
    } finally {
      setActing(false);
    }
  }

  async function handleCreateRequest(e: React.FormEvent) {
    e.preventDefault();
    if (!newEvidenceId) {
      setError("Select a target evidence item.");
      return;
    }
    setCreating(true);
    setError("");
    setNotice("");
    try {
      const payload: Record<string, unknown> = {};
      if (newActionType === "RETENTION_EXCEPTION") {
        payload.retention_days = Number(newRetentionDays) || 365;
        payload.legal_hold = newLegalHold;
      } else if (newActionType === "CUSTODY_TRANSFER" && newTargetCustodianId.trim()) {
        payload.to_custodian_id = newTargetCustodianId.trim();
      }
      const created = await apiFetch<EvidenceApprovalRequest>("/evidence/approval-requests", {
        method: "POST",
        body: JSON.stringify({
          evidence_id: newEvidenceId,
          action_type: newActionType,
          reason: newReason.trim(),
          request_payload: payload,
        }),
      });
      setNewReason("");
      setNotice(`Dual-authorization request ${created.request_code} submitted for independent review.`);
      setSelected(created);
      setTab("mine");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit approval request.");
    } finally {
      setCreating(false);
    }
  }

  async function downloadExportPackage(req: EvidenceApprovalRequest) {
    setError("");
    const token = getStoredToken() || "";
    const res = await fetch(`${API_BASE}/evidence/approval-requests/${req.id}/export`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) {
      const msg = await res.text();
      setError(`Export download failed (${res.status}): ${msg}`);
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = req.export_package?.package_filename || `${req.request_code}.zip`;
    a.click();
    URL.revokeObjectURL(url);
    await selectRequest(req.id);
  }

  async function togglePolicy(policy: EvidenceApprovalPolicy, field: "requires_dual_approval" | "is_active") {
    try {
      const updated = await apiFetch<EvidenceApprovalPolicy>(
        `/admin/evidence/approval-policies/${policy.action_type}`,
        {
          method: "PATCH",
          body: JSON.stringify({ [field]: !policy[field] }),
        }
      );
      setPolicies((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
      setNotice(`Policy ${updated.display_name} updated.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update policy.");
    }
  }

  const inboxRequests = useMemo(
    () => requests.filter((r) => r.status === "PENDING" && r.requester_id !== user?.id),
    [requests, user?.id]
  );
  const myRequests = useMemo(
    () => requests.filter((r) => r.requester_id === user?.id),
    [requests, user?.id]
  );
  const executedCount = useMemo(
    () => requests.filter((r) => r.status === "EXECUTED").length,
    [requests]
  );

  const visibleList =
    tab === "inbox" ? inboxRequests : tab === "mine" ? myRequests : requests;

  const isSelfRequest = Boolean(selected && user?.id && selected.requester_id === user.id);

  return (
    <div className="space-y-6">
      <div className="border-b border-canvas-border pb-4 flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <Link
            href="/evidence"
            className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700 hover:underline mb-1"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            Back to Evidence Vault
          </Link>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">
            Two-Person Evidence Approval Centre
          </h1>
          <p className="text-[12.5px] text-ink-secondary mt-1">
            Dual authorization for restricted exports, custody transfers, exceptional access, and retention exceptions. Self-approval is strictly blocked.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => void loadAll()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-canvas-border bg-white px-3 py-1.5 text-xs font-medium text-ink hover:bg-slate-50"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>
          {!isAuditor && (
            <button
              onClick={() => setTab("create")}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#064E32] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#053e28]"
            >
              <Plus className="w-3.5 h-3.5" />
              New Approval Request
            </button>
          )}
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="rounded-xl border border-canvas-border bg-white p-4">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
            Pending Review Inbox
          </div>
          <div className="text-2xl font-semibold text-amber-700 mt-1">{inboxRequests.length}</div>
          <div className="text-xs text-ink-tertiary mt-0.5">Awaiting independent officer</div>
        </div>
        <div className="rounded-xl border border-canvas-border bg-white p-4">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
            Executed Actions
          </div>
          <div className="text-2xl font-semibold text-emerald-700 mt-1">{executedCount}</div>
          <div className="text-xs text-ink-tertiary mt-0.5">Verified &amp; ledger-recorded</div>
        </div>
        <div className="rounded-xl border border-canvas-border bg-white p-4">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
            My Submitted Requests
          </div>
          <div className="text-2xl font-semibold text-ink mt-1">{myRequests.length}</div>
          <div className="text-xs text-ink-tertiary mt-0.5">Self-approval disabled</div>
        </div>
        <div className="rounded-xl border border-canvas-border bg-white p-4">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
            Active Governance Policies
          </div>
          <div className="text-2xl font-semibold text-ink mt-1">
            {policies.filter((p) => p.is_active && p.requires_dual_approval).length} / {policies.length}
          </div>
          <div className="text-xs text-ink-tertiary mt-0.5">Dual-auth rules enforced</div>
        </div>
      </div>

      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-emerald-900 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{notice}</span>
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-900 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Tabs */}
      <div className="flex flex-wrap gap-1.5 border-b border-canvas-border pb-2">
        {(
          [
            ["inbox", `Pending Inbox (${inboxRequests.length})`],
            ["mine", `My Requests (${myRequests.length})`],
            ["all", `All Requests (${requests.length})`],
            ["create", "Request Dual Auth"],
            ["policies", "Approval Policies"],
          ] as [TabKey, string][]
        ).map(([key, label]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              tab === key
                ? "bg-[#064E32] text-white"
                : "bg-white text-ink-secondary border border-canvas-border hover:bg-slate-50"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "create" ? (
        <form
          onSubmit={handleCreateRequest}
          className="rounded-xl border border-canvas-border bg-white p-5 max-w-2xl space-y-4"
        >
          <div className="flex items-center gap-2 text-sm font-semibold text-ink">
            <FileLock2 className="w-4 h-4 text-[#064E32]" />
            Submit Dual-Authorization Request
          </div>
          <div>
            <label className="block text-xs font-medium text-ink-secondary mb-1">
              Target Evidence Item
            </label>
            <select
              value={newEvidenceId}
              onChange={(e) => setNewEvidenceId(e.target.value)}
              className="w-full rounded-lg border border-canvas-border px-3 py-2 text-xs bg-white"
            >
              {evidenceItems.map((ev) => (
                <option key={ev.id} value={ev.id}>
                  {ev.evidence_code} — {ev.title} {ev.legal_hold ? "[LEGAL HOLD]" : ""}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-ink-secondary mb-1">
              Sensitive Action Type
            </label>
            <select
              value={newActionType}
              onChange={(e) => setNewActionType(e.target.value)}
              className="w-full rounded-lg border border-canvas-border px-3 py-2 text-xs bg-white"
            >
              <option value="RESTRICTED_EXPORT">RESTRICTED_EXPORT — Export Protected Evidence Package</option>
              <option value="CUSTODY_TRANSFER">CUSTODY_TRANSFER — Transfer Evidence Custody</option>
              <option value="EXCEPTIONAL_ACCESS">EXCEPTIONAL_ACCESS — Exceptional Access to Legal-Hold Evidence</option>
              <option value="RETENTION_EXCEPTION">RETENTION_EXCEPTION — Retention / Legal-Hold Exception</option>
            </select>
          </div>
          {newActionType === "RETENTION_EXCEPTION" && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-lg bg-slate-50 p-3 border border-canvas-border">
              <div>
                <label className="block text-xs font-medium text-ink-secondary mb-1">
                  New Retention Days
                </label>
                <input
                  type="number"
                  min={30}
                  value={newRetentionDays}
                  onChange={(e) => setNewRetentionDays(e.target.value)}
                  className="w-full rounded-lg border border-canvas-border px-2.5 py-1.5 text-xs bg-white"
                />
              </div>
              <label className="flex items-center gap-2 text-xs text-ink mt-5">
                <input
                  type="checkbox"
                  checked={newLegalHold}
                  onChange={(e) => setNewLegalHold(e.target.checked)}
                />
                Keep / Place under Legal Hold
              </label>
            </div>
          )}
          {newActionType === "CUSTODY_TRANSFER" && (
            <div>
              <label className="block text-xs font-medium text-ink-secondary mb-1">
                Receiving Custodian User ID
              </label>
              <input
                value={newTargetCustodianId}
                onChange={(e) => setNewTargetCustodianId(e.target.value)}
                placeholder="UUID of receiving officer"
                className="w-full rounded-lg border border-canvas-border px-3 py-2 text-xs"
              />
            </div>
          )}
          <div>
            <label className="block text-xs font-medium text-ink-secondary mb-1">
              Operational Justification (min 5 characters)
            </label>
            <textarea
              rows={3}
              required
              minLength={5}
              value={newReason}
              onChange={(e) => setNewReason(e.target.value)}
              placeholder="Explain why this sensitive evidence operation is required..."
              className="w-full rounded-lg border border-canvas-border px-3 py-2 text-xs"
            />
          </div>
          <button
            type="submit"
            disabled={creating || isAuditor}
            className="rounded-lg bg-[#064E32] px-4 py-2 text-xs font-semibold text-white hover:bg-[#053e28] disabled:opacity-50"
          >
            {creating ? "Submitting..." : "Submit for Second-Officer Approval"}
          </button>
        </form>
      ) : tab === "policies" ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {policies.map((pol) => (
            <div key={pol.id} className="rounded-xl border border-canvas-border bg-white p-4 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-sm font-semibold text-ink">{pol.display_name}</div>
                  <div className="text-[11px] font-mono text-ink-tertiary">{pol.action_type}</div>
                </div>
                <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${RISK_BADGE[pol.risk_level] || RISK_BADGE.HIGH}`}>
                  {pol.risk_level}
                </span>
              </div>
              <p className="text-xs text-ink-secondary">{pol.description}</p>
              <div className="text-[11px] text-ink-secondary space-y-1">
                <div>Eligible Approvers: {pol.eligible_approver_roles.join(", ")}</div>
                <div>Default Expiry: {pol.default_expiry_hours} hours</div>
              </div>
              {isAdmin && (
                <div className="flex items-center gap-2 pt-2 border-t border-canvas-border">
                  <button
                    onClick={() => void togglePolicy(pol, "requires_dual_approval")}
                    className="rounded-md border border-canvas-border px-2.5 py-1 text-[11px] font-medium hover:bg-slate-50"
                  >
                    Dual Auth: {pol.requires_dual_approval ? "ON" : "OFF"}
                  </button>
                  <button
                    onClick={() => void togglePolicy(pol, "is_active")}
                    className="rounded-md border border-canvas-border px-2.5 py-1 text-[11px] font-medium hover:bg-slate-50"
                  >
                    Policy: {pol.is_active ? "ACTIVE" : "DISABLED"}
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          {/* Request List */}
          <div className="lg:col-span-6 space-y-2">
            {loading ? (
              <div className="rounded-xl border border-canvas-border bg-white p-6 text-xs text-ink-secondary">
                Loading approval queue...
              </div>
            ) : visibleList.length === 0 ? (
              <EmptyState
                icon={ShieldCheck}
                title="No approval requests in this view"
                description="Requests awaiting independent second-officer review will appear here."
              />
            ) : (
              visibleList.map((req) => (
                <button
                  key={req.id}
                  onClick={() => void selectRequest(req.id)}
                  className={`w-full text-left rounded-xl border p-3.5 transition ${
                    selected?.id === req.id
                      ? "border-[#064E32] bg-emerald-50/40"
                      : "border-canvas-border bg-white hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-mono font-semibold text-ink">
                      {req.request_code}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${RISK_BADGE[req.risk_classification] || RISK_BADGE.HIGH}`}>
                        {req.risk_classification}
                      </span>
                      <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${STATUS_BADGE[req.status] || STATUS_BADGE.PENDING}`}>
                        {req.status}
                      </span>
                    </div>
                  </div>
                  <div className="text-xs font-semibold text-ink mt-1">{req.action_type}</div>
                  <div className="text-[11px] text-ink-secondary line-clamp-2 mt-0.5">{req.reason}</div>
                  <div className="text-[10.5px] text-ink-tertiary mt-2 flex items-center justify-between">
                    <span>Requested by {req.requester_name} ({req.requester_role})</span>
                    <span>{formatDateTime(req.created_at)}</span>
                  </div>
                </button>
              ))
            )}
          </div>

          {/* Detail Panel */}
          <div className="lg:col-span-6">
            {!selected ? (
              <div className="rounded-xl border border-dashed border-canvas-border bg-white p-8 text-center text-xs text-ink-secondary">
                Select an approval request to inspect payload integrity, audit history, and execute dual authorization.
              </div>
            ) : (
              <div className="rounded-xl border border-canvas-border bg-white p-5 space-y-4">
                <div className="flex items-start justify-between gap-2 border-b border-canvas-border pb-3">
                  <div>
                    <div className="text-xs font-mono text-ink-tertiary">{selected.request_code}</div>
                    <h2 className="text-base font-semibold text-ink">{selected.action_type}</h2>
                  </div>
                  <span className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full border ${STATUS_BADGE[selected.status] || STATUS_BADGE.PENDING}`}>
                    {selected.status}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div>
                    <div className="text-ink-tertiary">Requesting Officer</div>
                    <div className="font-medium text-ink">{selected.requester_name} ({selected.requester_role})</div>
                  </div>
                  <div>
                    <div className="text-ink-tertiary">Reviewing Officer</div>
                    <div className="font-medium text-ink">
                      {selected.approver_name ? `${selected.approver_name} (${selected.approver_role})` : "Pending independent reviewer"}
                    </div>
                  </div>
                  <div>
                    <div className="text-ink-tertiary">Expires At</div>
                    <div className="font-medium text-ink flex items-center gap-1">
                      <Clock className="w-3 h-3" />
                      {formatDateTime(selected.expires_at)}
                    </div>
                  </div>
                  <div>
                    <div className="text-ink-tertiary">Payload Hash (SHA-256)</div>
                    <div className="font-mono text-[10.5px] text-ink truncate" title={selected.payload_hash}>
                      {selected.payload_hash}
                    </div>
                  </div>
                </div>

                <div className="rounded-lg bg-slate-50 border border-canvas-border p-3 text-xs">
                  <div className="font-semibold text-ink mb-1">Operational Justification</div>
                  <p className="text-ink-secondary">{selected.reason}</p>
                </div>

                {selected.status === "PENDING" && !isAuditor && (
                  <div className="rounded-lg border border-canvas-border p-3.5 space-y-3">
                    {isSelfRequest ? (
                      <div className="rounded-md bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-900 flex items-center gap-2">
                        <ShieldCheck className="w-4 h-4 shrink-0" />
                        <span>
                          Self-approval is prohibited. A separate authorized officer must review this request.
                        </span>
                      </div>
                    ) : null}

                    <textarea
                      rows={2}
                      value={decisionRemarks}
                      onChange={(e) => setDecisionRemarks(e.target.value)}
                      placeholder="Enter review remarks (required for rejection)..."
                      className="w-full rounded-lg border border-canvas-border px-2.5 py-1.5 text-xs"
                    />
                    <div className="flex flex-wrap gap-2">
                      {!isSelfRequest && (
                        <>
                          <button
                            disabled={acting}
                            onClick={() => void handleDecision("approve")}
                            className="inline-flex items-center gap-1.5 rounded-lg bg-[#064E32] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#053e28] disabled:opacity-50"
                          >
                            <CheckCircle2 className="w-3.5 h-3.5" />
                            Approve &amp; Execute
                          </button>
                          <button
                            disabled={acting}
                            onClick={() => void handleDecision("reject")}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-rose-300 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-800 hover:bg-rose-100 disabled:opacity-50"
                          >
                            <XCircle className="w-3.5 h-3.5" />
                            Reject
                          </button>
                        </>
                      )}
                      {(isSelfRequest || isAdmin) && (
                        <button
                          disabled={acting}
                          onClick={() => void handleDecision("cancel")}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-canvas-border px-3 py-1.5 text-xs font-medium text-ink hover:bg-slate-50 disabled:opacity-50"
                        >
                          Cancel Request
                        </button>
                      )}
                    </div>
                  </div>
                )}

                {selected.export_package && selected.status === "EXECUTED" && (
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3.5 flex items-center justify-between gap-3">
                    <div className="text-xs">
                      <div className="font-semibold text-emerald-950">
                        Controlled Export Package Ready
                      </div>
                      <div className="text-emerald-800 font-mono text-[10.5px] mt-0.5">
                        {selected.export_package.package_filename} ({formatBytes(selected.export_package.package_size_bytes)}) • Downloads: {selected.export_package.download_count}
                      </div>
                    </div>
                    <button
                      onClick={() => void downloadExportPackage(selected)}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-[#064E32] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#053e28] shrink-0"
                    >
                      <Download className="w-3.5 h-3.5" />
                      Download ZIP
                    </button>
                  </div>
                )}

                {selected.execution_error && (
                  <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900">
                    Execution Error: {selected.execution_error}
                  </div>
                )}

                <div>
                  <div className="text-xs font-semibold text-ink mb-2">Approval Audit Timeline</div>
                  <div className="space-y-2">
                    {(selected.history || []).map((h) => (
                      <div key={h.id} className="rounded-lg border border-canvas-border px-3 py-2 text-xs">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-ink">{h.event_type}</span>
                          <span className="text-[10.5px] text-ink-tertiary">{formatDateTime(h.created_at)}</span>
                        </div>
                        <div className="text-[11px] text-ink-secondary mt-0.5">
                          {h.actor_name} ({h.actor_role}) • {h.previous_status || "NEW"} → {h.new_status}
                        </div>
                        {h.remarks && <div className="text-[11px] text-ink mt-1">{h.remarks}</div>}
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
