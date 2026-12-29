"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, FolderLock, ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatBytes, formatDateTime, formatDuration } from "@/lib/format";
import { StatusBadge } from "@/components/Badges";
import { EmptyState } from "@/components/EmptyState";
import type { Recording } from "@/types";

export default function EvidencePage() {
  const [recordings, setRecordings] = useState<Recording[]>([]);
  const [verifiedMap, setVerifiedMap] = useState<Record<string, string>>({});

  useEffect(() => {
    apiFetch<Recording[]>("/recordings").then(setRecordings).catch(() => {});
  }, []);

  async function verify(rec: Recording) {
    const res = await apiFetch<{ verified: boolean; reason?: string }>(
      `/recordings/${rec.id}/verify-integrity`,
      { method: "POST" }
    );
    setVerifiedMap((prev) => ({
      ...prev,
      [rec.id]: res.verified ? "VERIFIED" : res.reason || "UNVERIFIED",
    }));
  }

  return (
    <div className="space-y-6">
      <div className="border-b border-canvas-border pb-4">
        <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-secondary">
          Protected Storage &amp; Chain of Custody
        </div>
        <h1 className="text-2xl font-semibold tracking-tight text-ink mt-1">
          Evidence Management Vault
        </h1>
        <p className="text-[12.5px] text-ink-secondary mt-1">
          Sensitive recordings are never exposed via public URLs. Every playback request is authenticated and logged.
        </p>
      </div>

      <div className="bg-white border border-canvas-border rounded-sm overflow-x-auto">
        {recordings.length === 0 ? (
          <EmptyState
            icon={FolderLock}
            title="Evidence vault is empty"
            description="Upload an authorised audio recording or save a live monitoring session to store protected evidence with SHA-256 verification."
          />
        ) : (
        <table className="w-full text-left text-[13px]">
          <thead className="bg-canvas text-[11px] uppercase tracking-wider text-ink-secondary border-b border-canvas-border">
            <tr>
              <th className="px-4 py-3 font-medium">Reference</th>
              <th className="px-4 py-3 font-medium">Recording &amp; Zone</th>
              <th className="px-4 py-3 font-medium">SHA-256 Integrity Hash</th>
              <th className="px-4 py-3 font-medium">Retention</th>
              <th className="px-4 py-3 font-medium">Status</th>
              <th className="px-4 py-3 font-medium text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-canvas-border">
            {recordings.map((rec) => (
              <tr key={rec.id} className="hover:bg-canvas/50">
                <td className="px-4 py-3 font-mono text-[12px] whitespace-nowrap">
                  <div className="flex items-center gap-1.5">
                    <FolderLock className="w-3.5 h-3.5 text-amberx" />
                    {rec.reference_code}
                  </div>
                </td>
                <td className="px-4 py-3">
                  <div className="font-medium text-ink">
                    {rec.title}
                  </div>
                  <div className="text-[11px] text-ink-secondary">
                    {rec.facility_zone} · {formatDuration(rec.duration_seconds)} · {formatBytes(rec.file_size_bytes)} · {formatDateTime(rec.created_at)}
                  </div>
                </td>
                <td className="px-4 py-3 font-mono text-[11px] text-ink-secondary max-w-[200px] truncate" title={rec.integrity_hash_sha256}>
                  {rec.integrity_hash_sha256}
                </td>
                <td className="px-4 py-3 text-[12px] text-ink-secondary whitespace-nowrap">
                  {rec.retention_days} days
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
                    onClick={() => verify(rec)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 text-[12px] bg-canvas border border-canvas-border hover:border-obsidian rounded-sm"
                  >
                    <ShieldCheck className="w-3.5 h-3.5 text-success" /> Verify
                  </button>
                  <Link
                    href={`/recordings?id=${rec.id}`}
                    className="inline-flex items-center px-2.5 py-1 text-[12px] bg-obsidian text-white rounded-sm"
                  >
                    Open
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

