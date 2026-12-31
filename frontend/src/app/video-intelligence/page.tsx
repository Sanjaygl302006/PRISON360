"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Eye, RefreshCw, ShieldAlert } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface VisualEventItem {
  id: string;
  event_code: string;
  event_category: string;
  severity: string;
  start_time_sec: number;
  end_time_sec: number;
  model_name: string;
  confidence: number | null;
  explanation: string;
  review_status: string;
  reviewer_remarks: string;
}

export default function VideoIntelligencePage() {
  const [events, setEvents] = useState<VisualEventItem[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    apiFetch<VisualEventItem[]>("/video/events")
      .then(setEvents)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function review(id: string, status: "CONFIRMED" | "FALSE_POSITIVE" | "ESCALATED") {
    await apiFetch(`/video/events/${id}/review`, {
      method: "PATCH",
      body: JSON.stringify({ review_status: status, reviewer_remarks: `Reviewed as ${status}` }),
    });
    load();
  }

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-ink flex items-center gap-2">
            <Eye className="w-5 h-5 text-[#064E32]" />
            Video Intelligence &amp; Visual Safety Events
          </h1>
          <p className="text-[13px] text-ink-secondary">
            Computer-vision safety indicators requiring mandatory human officer verification.
          </p>
        </div>
        <button type="button" onClick={load} disabled={loading} className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-[#064E32] text-white text-xs rounded-sm">
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
        </button>
      </div>

      {events.length === 0 ? (
        <div className="p-6 bg-canvas-surface border border-canvas-border rounded-sm text-sm text-ink-secondary">
          No visual safety events recorded yet. Upload a video on Recordings and run video analysis.
        </div>
      ) : (
        <div className="space-y-3">
          {events.map((ev) => (
            <div key={ev.id} className="bg-canvas-surface border border-canvas-border rounded-sm p-4 space-y-2">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-[#064E32]">{ev.event_code}</span>
                  <span className="px-2 py-0.5 text-[11px] font-semibold bg-[#F7F9F7] border border-canvas-border rounded-sm">{ev.event_category}</span>
                  <span className="px-2 py-0.5 text-[11px] font-semibold bg-[#FAF6E6] border border-[#E2DCC5] rounded-sm">{ev.severity}</span>
                </div>
                <span className="text-xs font-mono text-ink-secondary">
                  {ev.start_time_sec}s–{ev.end_time_sec}s · {ev.review_status}
                </span>
              </div>
              <p className="text-[13px] text-ink">{ev.explanation}</p>
              <div className="flex items-center gap-2 pt-1">
                <button type="button" onClick={() => review(ev.id, "CONFIRMED")} className="px-2.5 py-1 bg-[#064E32] text-white text-xs rounded-sm">Confirm</button>
                <button type="button" onClick={() => review(ev.id, "FALSE_POSITIVE")} className="px-2.5 py-1 border border-canvas-border text-xs rounded-sm">False Positive</button>
                <button type="button" onClick={() => review(ev.id, "ESCALATED")} className="px-2.5 py-1 bg-critical text-white text-xs rounded-sm">Escalate</button>
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="flex items-start gap-2 text-xs text-ink-tertiary">
        <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5 text-[#138A50]" />
        <span>Visual detections are preliminary safety cues and never establish wrongdoing without human review.</span>
      </div>
    </div>
  );
}
