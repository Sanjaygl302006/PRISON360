"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Layers, RefreshCw, ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface UnifiedEventItem {
  id: string;
  event_code: string;
  recording_id: string;
  audio_timestamp_sec: number;
  video_timestamp_sec: number;
  window_sec: number;
  audio_category: string;
  visual_category: string;
  audio_confidence: number | null;
  visual_confidence: number | null;
  correlation_explanation: string;
  review_status: string;
}

export default function UnifiedIntelligencePage() {
  const [events, setEvents] = useState<UnifiedEventItem[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    apiFetch<UnifiedEventItem[]>("/unified-intelligence/events")
      .then(setEvents)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function review(id: string, status: "CONFIRMED" | "FALSE_POSITIVE" | "ESCALATED") {
    await apiFetch(`/unified-intelligence/events/${id}/review`, {
      method: "PATCH",
      body: JSON.stringify({ review_status: status, reviewer_remarks: `Unified review: ${status}` }),
    });
    load();
  }

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-ink flex items-center gap-2">
            <Layers className="w-5 h-5 text-[#064E32]" />
            Unified Audio-Video Intelligence
          </h1>
          <p className="text-[13px] text-ink-secondary">
            Temporally correlated audio and visual detections preserving independent modality scores and requiring human review.
          </p>
        </div>
        <button type="button" onClick={load} disabled={loading} className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-[#064E32] text-white text-xs rounded-sm">
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
        </button>
      </div>

      {events.length === 0 ? (
        <div className="p-6 bg-canvas-surface border border-canvas-border rounded-sm text-sm text-ink-secondary">
          No synchronized audio-video events yet. Run audio and video analysis on a recording, then correlate via unified intelligence.
        </div>
      ) : (
        <div className="space-y-3">
          {events.map((ev) => (
            <div key={ev.id} className="bg-canvas-surface border border-canvas-border rounded-sm p-4 space-y-2">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-[#064E32]">{ev.event_code}</span>
                  <span className="px-2 py-0.5 text-[11px] bg-[#F7F9F7] border border-canvas-border rounded-sm">
                    Audio: {ev.audio_category} @ {ev.audio_timestamp_sec}s
                  </span>
                  <span className="px-2 py-0.5 text-[11px] bg-[#FAF6E6] border border-[#E2DCC5] rounded-sm">
                    Visual: {ev.visual_category} @ {ev.video_timestamp_sec}s
                  </span>
                </div>
                <span className="text-xs font-mono text-ink-secondary">{ev.review_status}</span>
              </div>
              <p className="text-[13px] text-ink">{ev.correlation_explanation}</p>
              <div className="flex items-center gap-2 pt-1">
                <button type="button" onClick={() => review(ev.id, "CONFIRMED")} className="px-2.5 py-1 bg-[#064E32] text-white text-xs rounded-sm">Confirm</button>
                <button type="button" onClick={() => review(ev.id, "FALSE_POSITIVE")} className="px-2.5 py-1 border border-canvas-border text-xs rounded-sm">False Positive</button>
                <button type="button" onClick={() => review(ev.id, "ESCALATED")} className="px-2.5 py-1 bg-critical text-white text-xs rounded-sm">Escalate</button>
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="bg-[#FAF6E6] text-[#1D2418] p-4 rounded-sm border border-[#E2DCC5] flex items-start gap-3 text-xs">
        <ShieldCheck className="w-4 h-4 text-[#4A5D3F] shrink-0 mt-0.5" />
        <span>Temporal correlation never assigns speech to a visible person or infers identity/causation.</span>
      </div>
    </div>
  );
}
