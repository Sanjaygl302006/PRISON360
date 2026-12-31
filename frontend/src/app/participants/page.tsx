"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Info, Plus, ShieldCheck, UserCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime } from "@/lib/format";

interface ExternalParticipant {
  id: string;
  participant_code: string;
  speaker_label: string;
  participant_type: string;
  display_name: string;
  relationship_or_role: string;
  verification_status: string;
  verification_notes: string;
  verified_by_name: string;
  verified_at?: string | null;
  voice_identification_used: boolean;
  created_at: string;
}

export default function ExternalParticipantsPage() {
  const { user } = useAuth();
  const isAuditor = (user?.role?.code || "").toUpperCase() === "AUDITOR";

  const [rows, setRows] = useState<ExternalParticipant[]>([]);
  const [speakerLabel, setSpeakerLabel] = useState("Unknown Participant");
  const [ptype, setPtype] = useState("UNKNOWN_PARTICIPANT");
  const [displayName, setDisplayName] = useState("");
  const [relation, setRelation] = useState("");
  const [verifyNotes, setVerifyNotes] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const data = await apiFetch<ExternalParticipant[]>("/participants/external");
      setRows(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load participant records.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      const created = await apiFetch<ExternalParticipant>("/participants/external", {
        method: "POST",
        body: JSON.stringify({
          speaker_label: speakerLabel,
          participant_type: ptype,
          display_name: displayName || "Unverified Participant",
          relationship_or_role: relation,
        }),
      });
      setDisplayName("");
      setRelation("");
      setNotice(`Registered ${created.participant_code} (${created.speaker_label}, voice biometrics disabled).`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to register participant.");
    }
  }

  async function handleVerify(id: string, status: "VERIFIED" | "REJECTED") {
    setError("");
    setNotice("");
    try {
      const updated = await apiFetch<ExternalParticipant>(`/participants/external/${id}/verify`, {
        method: "POST",
        body: JSON.stringify({
          verification_status: status,
          verification_notes: verifyNotes.trim() || `Manually marked ${status} by reviewing officer.`,
        }),
      });
      setVerifyNotes("");
      setNotice(`Updated ${updated.participant_code} to ${updated.verification_status}.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification update failed.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="border-b border-canvas-border pb-4">
        <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-secondary">
          Neutral Speaker &amp; Participant Governance
        </div>
        <h1 className="text-2xl font-semibold tracking-tight text-ink mt-1">
          External &amp; Unknown Participants
        </h1>
        <p className="text-[12.5px] text-ink-secondary mt-1">
          Track unknown speakers and external participants separately from prisoner records, with manual officer verification only.
        </p>
      </div>

      <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-emerald-950 flex items-center gap-2">
        <Info className="w-4 h-4 shrink-0" />
        <span>
          No Voice Identification: PRISON360 never identifies individuals from voice biometrics, accent, language, or gender. Linking requires documented manual verification.
        </span>
      </div>

      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs text-emerald-900 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{notice}</span>
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs text-rose-900">
          {error}
        </div>
      )}

      {!isAuditor && (
        <form onSubmit={handleCreate} className="rounded-xl border border-canvas-border bg-white p-4 grid grid-cols-1 md:grid-cols-5 gap-3 text-xs items-end">
          <div>
            <label className="block font-medium text-ink-secondary mb-1">Participant Type</label>
            <select value={ptype} onChange={(e) => setPtype(e.target.value)} className="w-full rounded-lg border border-canvas-border px-2.5 py-2 bg-white">
              <option value="UNKNOWN_PARTICIPANT">Unknown Participant</option>
              <option value="EXTERNAL_PARTICIPANT">External Participant</option>
            </select>
          </div>
          <div>
            <label className="block font-medium text-ink-secondary mb-1">Neutral Speaker Label</label>
            <select value={speakerLabel} onChange={(e) => setSpeakerLabel(e.target.value)} className="w-full rounded-lg border border-canvas-border px-2.5 py-2 bg-white">
              <option value="Unknown Participant">Unknown Participant</option>
              <option value="External Participant">External Participant</option>
              <option value="Speaker 1">Speaker 1</option>
              <option value="Speaker 2">Speaker 2</option>
            </select>
          </div>
          <div>
            <label className="block font-medium text-ink-secondary mb-1">Display Reference (Optional)</label>
            <input value={displayName} onChange={(e) => setDisplayName(e.target.value)} placeholder="Unverified Participant" className="w-full rounded-lg border border-canvas-border px-2.5 py-2" />
          </div>
          <div>
            <label className="block font-medium text-ink-secondary mb-1">Role / Context</label>
            <input value={relation} onChange={(e) => setRelation(e.target.value)} placeholder="e.g., External Caller" className="w-full rounded-lg border border-canvas-border px-2.5 py-2" />
          </div>
          <button type="submit" className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#064E32] px-3 py-2 font-semibold text-white hover:bg-[#053e28]">
            <Plus className="w-3.5 h-3.5" />
            Register Record
          </button>
        </form>
      )}

      <div className="space-y-3">
        {!isAuditor && (
          <input
            value={verifyNotes}
            onChange={(e) => setVerifyNotes(e.target.value)}
            placeholder="Manual verification notes (required before clicking Verify / Reject below)..."
            className="w-full max-w-xl rounded-lg border border-canvas-border bg-white px-3 py-2 text-xs"
          />
        )}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {rows.map((r) => (
            <div key={r.id} className="rounded-xl border border-canvas-border bg-white p-4 text-xs space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="font-mono font-semibold text-ink flex items-center gap-1.5">
                  <UserCheck className="w-3.5 h-3.5 text-[#064E32]" />
                  {r.participant_code} · {r.speaker_label}
                </span>
                <span className="rounded-full border border-canvas-border bg-slate-50 px-2 py-0.5 text-[10.5px] font-semibold">
                  {r.verification_status}
                </span>
              </div>
              <div className="text-ink-secondary">
                {r.display_name} {r.relationship_or_role ? `(${r.relationship_or_role})` : ""} · Voice ID: Disabled
              </div>
              {r.verification_notes && (
                <div className="text-ink-tertiary">
                  Verified by {r.verified_by_name}: {r.verification_notes} ({r.verified_at ? formatDateTime(r.verified_at) : ""})
                </div>
              )}
              {!isAuditor && r.verification_status === "UNVERIFIED" && (
                <div className="flex gap-2 pt-1">
                  <button
                    onClick={() => void handleVerify(r.id, "VERIFIED")}
                    className="inline-flex items-center gap-1 rounded bg-[#064E32] px-2.5 py-1 text-white font-medium"
                  >
                    <ShieldCheck className="w-3 h-3" />
                    Manual Verify
                  </button>
                  <button
                    onClick={() => void handleVerify(r.id, "REJECTED")}
                    className="rounded border border-rose-300 bg-rose-50 px-2.5 py-1 text-rose-800 font-medium"
                  >
                    Reject
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
