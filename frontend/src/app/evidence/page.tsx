"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, Download, FolderLock, Lock, Search, ShieldCheck, Upload } from "lucide-react";
import { API_BASE, apiFetch, getStoredToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatBytes, formatDateTime, formatDuration } from "@/lib/format";
import { StatusBadge } from "@/components/Badges";
import { EmptyState } from "@/components/EmptyState";
import type { EvidenceDetail, EvidenceItem, EvidenceLedgerEventItem, EvidenceLedgerHealth, Recording } from "@/types";

export default function EvidencePage() {
  const { user } = useAuth();
  const isAuditor = (user?.role?.code || "").toUpperCase() === "AUDITOR";

  const [evidenceList, setEvidenceList] = useState<EvidenceItem[]>([]);
  const [selectedEv, setSelectedEv] = useState<EvidenceDetail | null>(null);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Upload state
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [upTitle, setUpTitle] = useState("");
  const [upType, setUpType] = useState("DOCUMENT");
  const [upSource, setUpSource] = useState("Authorised Facility Source");
  const [upLegalHold, setUpLegalHold] = useState(false);
  const [upFile, setUpFile] = useState<File | null>(null);

  // Legacy recordings integrity table
  const [recordings, setRecordings] = useState<Recording[]>([]);
  const [verifiedMap, setVerifiedMap] = useState<Record<string, string>>({});
  const [ledgerHealth, setLedgerHealth] = useState<EvidenceLedgerHealth | null>(null);
  const [ledgerEvents, setLedgerEvents] = useState<EvidenceLedgerEventItem[]>([]);
  const [verifyOutcome, setVerifyOutcome] = useState<string>("");

  const loadEvidence = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const p = new URLSearchParams();
      if (search.trim()) p.set("search", search.trim());
      if (typeFilter) p.set("evidence_type", typeFilter);
      const list = await apiFetch<EvidenceItem[]>(`/evidence?${p.toString()}`);
      setEvidenceList(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load evidence vault.");
    } finally {
      setLoading(false);
    }
  }, [search, typeFilter]);

  useEffect(() => {
    loadEvidence();
    apiFetch<Recording[]>("/recordings").then(setRecordings).catch(() => {});
    apiFetch<EvidenceLedgerHealth>("/admin/evidence-ledger/health").then(setLedgerHealth).catch(() => {});
  }, [loadEvidence]);

  async function selectItem(id: string) {
    setNotice("");
    setVerifyOutcome("");
    try {
      const [detail, led] = await Promise.all([
        apiFetch<EvidenceDetail>(`/evidence/${id}`),
        apiFetch<EvidenceLedgerEventItem[]>(`/evidence/${id}/ledger`).catch(() => []),
      ]);
      setSelectedEv(detail);
      setLedgerEvents(Array.isArray(led) ? led : []);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Unable to load evidence details.");
    }
  }

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!upFile) return;
    setUploading(true);
    setNotice("");
    try {
      const form = new FormData();
      form.append("file", upFile);
      form.append("title", upTitle);
      form.append("evidence_type", upType);
      form.append("source_label", upSource);
      form.append("legal_hold", String(upLegalHold));
      const token = getStoredToken() || "";
      const res = await fetch(`${API_BASE}/evidence/upload`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      });
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        throw new Error(errBody.detail || "Evidence upload failed.");
      }
      const created: EvidenceDetail = await res.json();
      setSelectedEv(created);
      setUploadOpen(false);
      setUpTitle("");
      setUpFile(null);
      setNotice(`Stored ${created.evidence_code} with SHA-256 checksum.`);
      await loadEvidence();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Evidence upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function verifyEvidence(ev: EvidenceItem) {
    setNotice("");
    try {
      const res = await apiFetch<{ verified: boolean; outcome?: string; checked_at: string; note: string }>(`/evidence/${ev.id}/verify`);
      setVerifyOutcome(res.outcome || (res.verified ? "VERIFIED" : "HASH_MISMATCH"));
      setNotice(res.verified ? `SHA-256 & Ledger verified (${formatDateTime(res.checked_at)}).` : `Verification warning: ${res.outcome || "FAILED"}`);
      apiFetch<EvidenceLedgerHealth>("/admin/evidence-ledger/health").then(setLedgerHealth).catch(() => {});
      await selectItem(ev.id);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Verification failed.");
    }
  }

  async function toggleLegalHold(ev: EvidenceDetail) {
    setNotice("");
    try {
      const nextHold = !ev.legal_hold;
      const updated = await apiFetch<EvidenceDetail>(`/evidence/${ev.id}/custody`, {
        method: "POST",
        body: JSON.stringify({
          action: nextHold ? "LEGAL_HOLD_APPLIED" : "LEGAL_HOLD_RELEASED",
          purpose: nextHold ? "Placed under legal hold by reviewing officer." : "Legal hold released by authorized officer.",
          source_or_destination: "Evidence Vault",
          legal_hold: nextHold,
        }),
      });
      setSelectedEv(updated);
      await loadEvidence();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Unable to update legal hold.");
    }
  }

  async function downloadEvidence(ev: EvidenceItem) {
    const token = getStoredToken() || "";
    const res = await fetch(`${API_BASE}/evidence/${ev.id}/download`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) {
      setNotice("Download denied or file missing.");
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = ev.original_filename;
    a.click();
    URL.revokeObjectURL(url);
    await selectItem(ev.id);
  }

  async function verifyRecording(rec: Recording) {
    const res = await apiFetch<{ verified: boolean; reason?: string }>(`/recordings/${rec.id}/verify`);
    setVerifiedMap((prev) => ({
      ...prev,
      [rec.id]: res.verified ? "VERIFIED" : res.reason || "UNVERIFIED",
    }));
  }

  return (
    <div className="space-y-6">
      <div className="border-b border-canvas-border pb-4 flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-secondary">
            Protected Storage &amp; Append-Only Chain of Custody
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink mt-1">
            Evidence Management Vault
          </h1>
          <p className="text-[12.5px] text-ink-secondary mt-1">
            Sensitive evidence is stored outside public web directories. Every access, verification, and custody change is logged.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/evidence/approvals"
            className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
          >
            <ShieldCheck className="w-3.5 h-3.5" />
            Approval Centre
          </Link>
          <div className="relative">
            <Search className="w-3.5 h-3.5 absolute left-2.5 top-2.5 text-ink-tertiary" />
            <input
              id="evidence-search"
              name="search"
              aria-label="Search evidence"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search evidence…"
              className="pl-8 pr-3 py-1.5 bg-white border border-canvas-border rounded-sm text-[13px] w-44"
            />
          </div>
          <select
            id="evidence-type"
            name="typeFilter"
            aria-label="Filter evidence type"
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            className="px-2.5 py-1.5 bg-white border border-canvas-border rounded-sm text-[13px]"
          >
            <option value="">All Types</option>
            <option value="AUDIO">AUDIO</option>
            <option value="DOCUMENT">DOCUMENT</option>
            <option value="TRANSCRIPT">TRANSCRIPT</option>
            <option value="IMAGE">IMAGE</option>
            <option value="LOG">LOG</option>
          </select>
          {!isAuditor && (
            <button
              type="button"
              onClick={() => setUploadOpen((v) => !v)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-[#064E32] hover:bg-[#138A50] text-white text-[13px] font-medium rounded-sm"
            >
              <Upload className="w-3.5 h-3.5" /> Upload Evidence
            </button>
          )}
        </div>
      </div>

      {/* Evidence Integrity Dashboard */}
      {ledgerHealth && (
        <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
          <div className="bg-white border border-canvas-border rounded-sm p-3">
            <div className="text-[10.5px] uppercase text-ink-tertiary font-semibold">Total Evidence</div>
            <div className="text-lg font-bold text-ink mt-0.5 tabular-nums">{ledgerHealth.total_evidence}</div>
          </div>
          <div className="bg-white border border-canvas-border rounded-sm p-3">
            <div className="text-[10.5px] uppercase text-ink-tertiary font-semibold">Verified</div>
            <div className="text-lg font-bold text-[#064E32] mt-0.5 tabular-nums">{ledgerHealth.verified_evidence}</div>
          </div>
          <div className="bg-white border border-canvas-border rounded-sm p-3">
            <div className="text-[10.5px] uppercase text-ink-tertiary font-semibold">Failed</div>
            <div className="text-lg font-bold text-critical mt-0.5 tabular-nums">{ledgerHealth.failed_verification}</div>
          </div>
          <div className="bg-white border border-canvas-border rounded-sm p-3">
            <div className="text-[10.5px] uppercase text-ink-tertiary font-semibold">Incomplete</div>
            <div className="text-lg font-bold text-[#92400E] mt-0.5 tabular-nums">{ledgerHealth.incomplete_verification}</div>
          </div>
          <div className="bg-white border border-canvas-border rounded-sm p-3">
            <div className="text-[10.5px] uppercase text-ink-tertiary font-semibold">Chain Health</div>
            <div className={`text-sm font-bold mt-1 ${ledgerHealth.chain_valid ? "text-[#064E32]" : "text-critical"}`}>
              {ledgerHealth.chain_valid ? `VALID (${ledgerHealth.total_events} ev)` : "CHAIN BROKEN"}
            </div>
          </div>
          <div className="bg-white border border-canvas-border rounded-sm p-3">
            <div className="text-[10.5px] uppercase text-ink-tertiary font-semibold">Pending Transfers</div>
            <div className="text-lg font-bold text-ink mt-0.5 tabular-nums">{ledgerHealth.pending_custody_transfers}</div>
          </div>
        </div>
      )}

      {notice && (
        <div className="p-3 bg-[#ECFDF3] border border-[#CBEAD7] text-[#064E32] text-[12.5px] rounded-sm">
          {notice}
        </div>
      )}

      {uploadOpen && !isAuditor && (
        <form onSubmit={handleUpload} className="bg-white border border-canvas-border rounded-sm p-4 grid sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
          <div>
            <label htmlFor="ev-title" className="block text-[11px] font-semibold uppercase text-ink-secondary mb-1">Title</label>
            <input id="ev-title" required value={upTitle} onChange={(e) => setUpTitle(e.target.value)} className="w-full px-2.5 py-1.5 border border-canvas-border rounded-sm text-sm" placeholder="Evidence title" />
          </div>
          <div>
            <label htmlFor="ev-type" className="block text-[11px] font-semibold uppercase text-ink-secondary mb-1">Type</label>
            <select id="ev-type" value={upType} onChange={(e) => setUpType(e.target.value)} className="w-full px-2.5 py-1.5 border border-canvas-border rounded-sm text-sm">
              <option value="DOCUMENT">DOCUMENT</option>
              <option value="AUDIO">AUDIO</option>
              <option value="TRANSCRIPT">TRANSCRIPT</option>
              <option value="IMAGE">IMAGE</option>
              <option value="LOG">LOG</option>
            </select>
          </div>
          <div>
            <label htmlFor="ev-source" className="block text-[11px] font-semibold uppercase text-ink-secondary mb-1">Source</label>
            <input id="ev-source" value={upSource} onChange={(e) => setUpSource(e.target.value)} className="w-full px-2.5 py-1.5 border border-canvas-border rounded-sm text-sm" />
          </div>
          <div>
            <label htmlFor="ev-file" className="block text-[11px] font-semibold uppercase text-ink-secondary mb-1">File</label>
            <input id="ev-file" type="file" required onChange={(e) => setUpFile(e.target.files?.[0] || null)} className="w-full text-xs" />
          </div>
          <div className="flex items-center justify-between gap-2">
            <label htmlFor="ev-legal-hold" className="inline-flex items-center gap-1.5 text-xs text-ink-secondary">
              <input id="ev-legal-hold" name="legal_hold" type="checkbox" checked={upLegalHold} onChange={(e) => setUpLegalHold(e.target.checked)} />
              Legal Hold
            </label>
            <button disabled={uploading} type="submit" className="px-3 py-1.5 bg-[#064E32] text-white text-xs font-semibold rounded-sm disabled:opacity-50">
              {uploading ? "Uploading…" : "Store"}
            </button>
          </div>
        </form>
      )}

      {/* Evidence Vault Inventory + Chain of Custody */}
      <div className="grid lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 bg-white border border-canvas-border rounded-sm overflow-x-auto">
          {loading ? (
            <div className="p-8 text-center text-sm text-ink-tertiary">Loading evidence vault…</div>
          ) : error ? (
            <div className="p-6 text-center text-sm text-critical-dark">{error}</div>
          ) : evidenceList.length === 0 ? (
            <EmptyState
              icon={FolderLock}
              title="No evidence items stored"
              description="Upload authorized documents, audio, transcripts, or logs to register SHA-256 checksums and chain-of-custody events."
            />
          ) : (
            <table className="w-full text-left text-[13px]">
              <thead className="bg-canvas text-[11px] uppercase tracking-wider text-ink-secondary border-b border-canvas-border">
                <tr>
                  <th className="px-4 py-3 font-medium">Evidence</th>
                  <th className="px-4 py-3 font-medium">Type</th>
                  <th className="px-4 py-3 font-medium">SHA-256</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-canvas-border">
                {evidenceList.map((ev) => (
                  <tr key={ev.id} onClick={() => selectItem(ev.id)} className="hover:bg-canvas/60 cursor-pointer">
                    <td className="px-4 py-3">
                      <div className="font-medium text-ink">{ev.title}</div>
                      <div className="text-[11px] font-mono text-ink-secondary">
                        {ev.evidence_code} · {formatBytes(ev.file_size_bytes)}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-[12px]">{ev.evidence_type}</td>
                    <td className="px-4 py-3 font-mono text-[11px] text-ink-secondary max-w-[140px] truncate" title={ev.sha256_checksum}>
                      {ev.sha256_checksum}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={ev.status} />
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap space-x-1.5" onClick={(e) => e.stopPropagation()}>
                      <button onClick={() => verifyEvidence(ev)} className="px-2 py-1 text-[11.5px] bg-canvas border border-canvas-border rounded-sm">
                        Verify
                      </button>
                      <button onClick={() => downloadEvidence(ev)} className="inline-flex items-center gap-1 px-2 py-1 text-[11.5px] bg-canvas border border-canvas-border rounded-sm">
                        <Download className="w-3 h-3" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="lg:col-span-5 bg-white border border-canvas-border rounded-sm p-5 space-y-4">
          {!selectedEv ? (
            <div className="p-8 text-center text-sm text-ink-secondary">
              Select an evidence item to inspect metadata and its append-only chain of custody.
            </div>
          ) : (
            <>
              <div className="flex items-start justify-between gap-3 border-b border-canvas-border pb-3">
                <div>
                  <div className="font-mono text-[11.5px] text-ink-secondary">{selectedEv.evidence_code}</div>
                  <h2 className="text-base font-semibold text-ink">{selectedEv.title}</h2>
                  <div className="text-[11.5px] text-ink-secondary mt-0.5">
                    {selectedEv.original_filename} · Retention: {selectedEv.retention_days} days
                  </div>
                </div>
                {!isAuditor && (
                  <button
                    type="button"
                    onClick={() => toggleLegalHold(selectedEv)}
                    className={`inline-flex items-center gap-1 px-2.5 py-1 text-[11.5px] font-medium rounded-sm border ${
                      selectedEv.legal_hold ? "bg-[#FFFBEB] border-[#FDE68A] text-[#92400E]" : "bg-canvas border-canvas-border text-ink"
                    }`}
                  >
                    <Lock className="w-3 h-3" /> {selectedEv.legal_hold ? "Release Hold" : "Legal Hold"}
                  </button>
                )}
              </div>
              <div className="text-[11.5px] font-mono bg-canvas-subtle p-2.5 rounded-sm break-all">
                SHA-256: {selectedEv.sha256_checksum}
                {verifyOutcome && (
                  <span className="ml-2 px-1.5 py-0.5 bg-white border border-canvas-border rounded-sm font-semibold">
                    {verifyOutcome}
                  </span>
                )}
              </div>
              {ledgerEvents.length > 0 && (
                <div>
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-secondary mb-2">
                    Cryptographic Ledger Timeline ({ledgerEvents.length})
                  </div>
                  <div className="space-y-1.5 max-h-[200px] overflow-y-auto">
                    {ledgerEvents.map((le) => (
                      <div key={le.id} className="p-2 bg-[#F7F9F7] border border-canvas-border rounded-sm text-[11px] font-mono">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[#064E32]">#{le.sequence_number} {le.event_type}</span>
                          <span className="text-ink-tertiary">{formatDateTime(le.created_at)}</span>
                        </div>
                        <div className="text-ink-tertiary truncate">hash: {le.current_event_hash}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-secondary mb-2">
                  Chain of Custody ({selectedEv.custody_events.length})
                </div>
                <div className="space-y-2 max-h-[340px] overflow-y-auto">
                  {selectedEv.custody_events.map((ce) => (
                    <div key={ce.id} className="p-2.5 border border-canvas-border rounded-sm text-[12px]">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-[#064E32]">{ce.action}</span>
                        <span className="text-[11px] text-ink-tertiary">{formatDateTime(ce.created_at)}</span>
                      </div>
                      <div className="text-ink-secondary mt-0.5">{ce.purpose}</div>
                      <div className="text-[11px] text-ink-tertiary mt-0.5">
                        Actor: {ce.actor_name} {ce.source_or_destination ? `· ${ce.source_or_destination}` : ""}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </div>

      {/* Protected Recordings Integrity Table */}
      <div className="bg-white border border-canvas-border rounded-sm overflow-x-auto">
        <div className="px-4 py-3 border-b border-canvas-border bg-canvas flex items-center justify-between">
          <span className="text-[12px] font-semibold uppercase tracking-wider text-ink-secondary">
            Protected Audio Recordings Integrity
          </span>
        </div>
        {recordings.length === 0 ? (
          <div className="p-6 text-center text-sm text-ink-tertiary">No recordings stored yet.</div>
        ) : (
          <table className="w-full text-left text-[13px]">
            <thead className="bg-canvas text-[11px] uppercase tracking-wider text-ink-secondary border-b border-canvas-border">
              <tr>
                <th className="px-4 py-3 font-medium">Reference</th>
                <th className="px-4 py-3 font-medium">Recording &amp; Zone</th>
                <th className="px-4 py-3 font-medium">SHA-256 Integrity Hash</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-canvas-border">
              {recordings.map((rec) => (
                <tr key={rec.id} className="hover:bg-canvas/50">
                  <td className="px-4 py-3 font-mono text-[12px] whitespace-nowrap">{rec.reference_code}</td>
                  <td className="px-4 py-3">
                    <div className="font-medium text-ink">{rec.title}</div>
                    <div className="text-[11px] text-ink-secondary">
                      {rec.facility_zone} · {formatDuration(rec.duration_seconds)} · {formatBytes(rec.file_size_bytes)}
                    </div>
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px] text-ink-secondary max-w-[200px] truncate" title={rec.integrity_hash_sha256}>
                    {rec.integrity_hash_sha256}
                  </td>
                  <td className="px-4 py-3">
                    {verifiedMap[rec.id] === "VERIFIED" ? (
                      <span className="inline-flex items-center gap-1 text-[11px] font-medium text-success-dark bg-success-soft px-2 py-0.5 border border-success/25 rounded-sm">
                        <CheckCircle2 className="w-3 h-3" /> Hash OK
                      </span>
                    ) : (
                      <StatusBadge status={rec.processing_status} />
                    )}
                  </td>
                  <td className="px-4 py-3 text-right whitespace-nowrap space-x-2">
                    <button
                      onClick={() => verifyRecording(rec)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 text-[12px] bg-canvas border border-canvas-border hover:border-obsidian rounded-sm"
                    >
                      <ShieldCheck className="w-3.5 h-3.5" /> Verify SHA-256
                    </button>
                    <Link
                      href={`/recordings?id=${rec.id}`}
                      className="inline-flex items-center px-2.5 py-1 text-[12px] bg-[#064E32] text-white rounded-sm hover:bg-[#138A50]"
                    >
                      Inspect
                    </Link>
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
