"use client";

import React, { useEffect, useState } from "react";
import { CloudOff, RefreshCw, Send, Wifi } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface DraftItem {
  id: string;
  note: string;
  createdAt: string;
}

export default function OfflinePage() {
  const { user } = useAuth();
  const storageKey = `prison360_offline_drafts_${user?.id || "anon"}`;
  const [online, setOnline] = useState(true);
  const [draftNote, setDraftNote] = useState("");
  const [drafts, setDrafts] = useState<DraftItem[]>([]);
  const [syncMsg, setSyncMsg] = useState("");

  useEffect(() => {
    setOnline(typeof navigator !== "undefined" ? navigator.onLine : true);
    const onUp = () => setOnline(true);
    const onDown = () => setOnline(false);
    window.addEventListener("online", onUp);
    window.addEventListener("offline", onDown);
    try {
      const raw = localStorage.getItem(storageKey);
      if (raw) setDrafts(JSON.parse(raw));
    } catch {
      // ignore storage errors
    }
    return () => {
      window.removeEventListener("online", onUp);
      window.removeEventListener("offline", onDown);
    };
  }, [storageKey]);

  function saveDraft(e: React.FormEvent) {
    e.preventDefault();
    if (!draftNote.trim()) return;
    const next = [{ id: `draft-${Date.now()}`, note: draftNote.trim(), createdAt: new Date().toISOString() }, ...drafts];
    setDrafts(next);
    setDraftNote("");
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
    } catch {
      // ignore
    }
  }

  async function syncDrafts() {
    if (!online || drafts.length === 0) return;
    setSyncMsg("");
    try {
      await apiFetch("/enterprise/offline/sync", {
        method: "POST",
        body: JSON.stringify({
          client_device_id: "browser-offline-drafts",
          operations: drafts.map((d) => ({ idempotency_key: d.id, entity_type: "NOTE_DRAFT", payload: d })),
        }),
      });
      setDrafts([]);
      localStorage.removeItem(storageKey);
      setSyncMsg("Drafts synchronized with server.");
    } catch (err) {
      setSyncMsg(err instanceof Error ? err.message : "Synchronization failed; drafts preserved locally.");
    }
  }

  return (
    <div className="p-6 max-w-3xl mx-auto space-y-6">
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-xl font-bold text-ink flex items-center gap-2">
            {online ? <Wifi className="w-5 h-5 text-[#138A50]" /> : <CloudOff className="w-5 h-5 text-critical-dark" />}
            Offline-First Draft &amp; Sync Workspace
          </h1>
          <p className="text-[13px] text-ink-secondary">
            Save non-restricted operational draft notes during connectivity loss. Evidence files and restricted transcripts are never cached offline.
          </p>
        </div>
        <span className={`px-2.5 py-1 rounded-sm text-xs font-semibold border ${online ? "bg-[#F7F9F7] border-[#138A50]/40 text-[#064E32]" : "bg-critical-soft border-critical/40 text-critical-dark"}`}>
          {online ? "ONLINE" : "OFFLINE"}
        </span>
      </div>

      <form onSubmit={saveDraft} className="bg-canvas-surface border border-canvas-border rounded-sm p-4 space-y-3">
        <label htmlFor="offline-draft-note" className="block text-xs font-semibold uppercase text-ink-secondary">
          New Local Draft Note
        </label>
        <textarea
          id="offline-draft-note"
          rows={3}
          value={draftNote}
          onChange={(e) => setDraftNote(e.target.value)}
          placeholder="Record a shift observation or draft note while offline…"
          className="w-full px-3 py-2 bg-canvas border border-canvas-border rounded-sm text-sm"
        />
        <div className="flex items-center gap-3">
          <button type="submit" disabled={!draftNote.trim()} className="inline-flex items-center gap-1.5 px-3.5 py-1.5 bg-[#064E32] hover:bg-[#138A50] text-white text-xs font-medium rounded-sm disabled:opacity-40">
            <Send className="w-3.5 h-3.5" /> Save Draft Locally
          </button>
          <button type="button" onClick={syncDrafts} disabled={!online || drafts.length === 0} className="inline-flex items-center gap-1.5 px-3.5 py-1.5 border border-canvas-border text-xs font-medium rounded-sm disabled:opacity-40">
            <RefreshCw className="w-3.5 h-3.5" /> Sync Pending ({drafts.length})
          </button>
        </div>
        {syncMsg && <div className="text-xs font-medium text-[#064E32]">{syncMsg}</div>}
      </form>

      <div className="bg-canvas-surface border border-canvas-border rounded-sm p-4 space-y-2">
        <div className="text-xs font-semibold uppercase text-ink-secondary">Pending Local Drafts ({drafts.length})</div>
        {drafts.length === 0 ? (
          <div className="text-xs text-ink-tertiary">No pending offline drafts.</div>
        ) : (
          drafts.map((d) => (
            <div key={d.id} className="p-2.5 bg-[#F7F9F7] border border-canvas-border rounded-sm text-xs flex justify-between gap-2">
              <span>{d.note}</span>
              <span className="font-mono text-ink-tertiary shrink-0">{d.createdAt.slice(0, 19)}</span>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
