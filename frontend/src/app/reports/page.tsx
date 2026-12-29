"use client";

import React, { useEffect, useState } from "react";
import { Download, Info } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { API_BASE, apiFetch, getStoredToken } from "@/lib/api";

interface AnalyticsData {
  data_disclaimer: string;
  summary: {
    total_recordings: number;
    total_alerts: number;
    pending_alerts: number;
    resolved_alerts: number;
    false_positives: number;
    measured_false_positive_rate_pct: number | null;
    avg_acknowledgement_time_sec: number | null;
  };
  category_distribution: { category: string; count: number }[];
  language_breakdown: { language: string; segments: number }[];
  review_outcomes: { status: string; count: number }[];
  model_evaluation: {
    benchmark_status: string;
    label?: string;
    precision: number | null;
    recall: number | null;
    f1_score: number | null;
    note: string;
  };
  accuracy_report?: {
    label: string;
    total_items: number;
    correct_alerts: number;
    false_alarms: number;
    misses: number;
    correct_non_alerts: number;
    precision: number | null;
    precision_support: number;
    recall: number | null;
    recall_support: number;
    f1_score: number | null;
    wrong_results: Array<{
      id: string;
      language: string;
      label_type: string;
      text: string;
      expected_alert: boolean;
      expected_category: string;
      predicted_alert: boolean;
      predicted_category: string;
      context_classification: string;
      matched_signals: string[];
      explanation: string;
      error_type: string;
    }>;
  };
}

export default function ReportsPage() {
  const [data, setData] = useState<AnalyticsData | null>(null);

  useEffect(() => {
    apiFetch<AnalyticsData>("/reports/analytics").then(setData).catch(() => {});
  }, []);

  async function downloadCsv() {
    const token = getStoredToken() || "";
    const res = await fetch(`${API_BASE}/reports/export.csv`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "prison360_incidents_report.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  if (!data) {
    return <div className="py-10 text-sm text-ink-secondary">Loading operational analytics…</div>;
  }

  const s = data.summary;

  return (
    <div className="space-y-6">
      <div className="border-b border-canvas-border pb-4 flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-secondary">
            Module 5 · Operational Reporting &amp; Evaluation
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink mt-1">
            Reports &amp; Analytics
          </h1>
        </div>
        <button
          onClick={downloadCsv}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-obsidian text-white text-[13px] font-medium rounded-sm"
        >
          <Download className="w-4 h-4 text-amberx" /> Export Incidents CSV
        </button>
      </div>

      <div className="px-4 py-2.5 bg-amberx-soft/70 border border-amberx/35 rounded-sm flex items-start gap-2.5 text-[12.5px] text-amberx-dark">
        <Info className="w-4 h-4 shrink-0 mt-0.5" />
        <span>{data.data_disclaimer}</span>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 bg-white border border-canvas-border divide-y lg:divide-y-0 lg:divide-x divide-canvas-border rounded-sm">
        {[
          { label: "Total Recordings", value: s.total_recordings, sub: "Persisted database records" },
          { label: "Pending Alerts", value: s.pending_alerts, sub: `${s.total_alerts} total alerts` },
          { label: "False Positive Rate", value: s.measured_false_positive_rate_pct != null ? `${s.measured_false_positive_rate_pct}%` : "N/A", sub: `${s.false_positives} FP / ${s.resolved_alerts + s.false_positives} reviewed` },
          { label: "Avg Ack Time", value: s.avg_acknowledgement_time_sec != null ? `${s.avg_acknowledgement_time_sec}s` : "N/A", sub: "Measured from acknowledged alerts" },
        ].map((item) => (
          <div key={item.label} className="p-5">
            <div className="text-[11px] uppercase tracking-wider text-ink-secondary">{item.label}</div>
            <div className="text-2xl font-semibold tabular-nums mt-1 text-ink">{item.value}</div>
            <div className="text-[11px] text-ink-tertiary mt-1">{item.sub}</div>
          </div>
        ))}
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <section className="bg-white border border-canvas-border rounded-sm p-5">
          <h2 className="text-[14px] font-semibold text-ink mb-4">Language-Wise Transcript Segments</h2>
          {data.language_breakdown.length === 0 ? (
            <div className="h-[240px] flex items-center justify-center text-sm text-ink-tertiary border border-dashed border-canvas-border rounded-sm">
              Insufficient data — no transcript segments recorded yet.
            </div>
          ) : (
            <div className="h-[240px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.language_breakdown}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2DCC5" />
                  <XAxis dataKey="language" tick={{ fontSize: 11, fill: "#525E49" }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#525E49" }} />
                  <Tooltip contentStyle={{ background: "#FFFFFF", border: "1px solid #E2DCC5", color: "#1D2418", fontSize: "12px" }} />
                  <Bar dataKey="segments" fill="#4A5D3F" radius={[2, 2, 0, 0]} barSize={32} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>

        <section className="bg-white border border-canvas-border rounded-sm p-5">
          <h2 className="text-[14px] font-semibold text-ink mb-4">Alert Review Outcomes</h2>
          {data.review_outcomes.length === 0 ? (
            <div className="h-[240px] flex items-center justify-center text-sm text-ink-tertiary border border-dashed border-canvas-border rounded-sm">
              Insufficient data — no alerts reviewed yet.
            </div>
          ) : (
            <div className="h-[240px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.review_outcomes}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2DCC5" />
                  <XAxis dataKey="status" tick={{ fontSize: 11, fill: "#525E49" }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#525E49" }} />
                  <Tooltip contentStyle={{ background: "#FFFFFF", border: "1px solid #E2DCC5", color: "#1D2418", fontSize: "12px" }} />
                  <Bar dataKey="count" fill="#7C8D5B" radius={[2, 2, 0, 0]} barSize={32} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>
      </div>

      <section className="bg-white border border-canvas-border rounded-sm p-5 space-y-4">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div>
            <h2 className="text-[14px] font-semibold text-ink">Accuracy Report (Labelled EN &amp; KN Test Set)</h2>
            <p className="text-[12px] text-[#92400E] font-medium mt-0.5">
              {data.accuracy_report?.label || "Small test set, not real-world accuracy"}
            </p>
          </div>
          <span className="font-mono text-[11px] px-2 py-0.5 bg-canvas-subtle border border-canvas-border rounded-sm">
            {data.accuracy_report?.total_items ?? 0} test items
          </span>
        </div>

        {data.accuracy_report && (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
              {[
                { label: "Correct Alerts (TP)", value: data.accuracy_report.correct_alerts, sub: `of ${data.accuracy_report.total_items} items` },
                { label: "False Alarms (FP)", value: data.accuracy_report.false_alarms, sub: `of ${data.accuracy_report.total_items} items` },
                { label: "Misses (FN)", value: data.accuracy_report.misses, sub: `of ${data.accuracy_report.total_items} items` },
                { label: "Correct Non-Alerts (TN)", value: data.accuracy_report.correct_non_alerts, sub: `of ${data.accuracy_report.total_items} items` },
                {
                  label: "Precision",
                  value: data.accuracy_report.precision != null ? `${Math.round(data.accuracy_report.precision * 100)}%` : "N/A",
                  sub: `${data.accuracy_report.correct_alerts} / ${data.accuracy_report.precision_support} flagged`,
                },
                {
                  label: "Recall",
                  value: data.accuracy_report.recall != null ? `${Math.round(data.accuracy_report.recall * 100)}%` : "N/A",
                  sub: `${data.accuracy_report.correct_alerts} / ${data.accuracy_report.recall_support} positives`,
                },
              ].map((m) => (
                <div key={m.label} className="p-3 bg-canvas-subtle border border-canvas-border rounded-sm">
                  <div className="text-[10.5px] uppercase tracking-wider text-ink-secondary">{m.label}</div>
                  <div className="text-xl font-semibold tabular-nums text-ink mt-1">{m.value}</div>
                  <div className="text-[11px] text-ink-tertiary mt-0.5">{m.sub}</div>
                </div>
              ))}
            </div>

            <div>
              <h3 className="text-[12.5px] font-semibold text-ink mb-2">
                Wrong Results ({data.accuracy_report.wrong_results.length})
              </h3>
              {data.accuracy_report.wrong_results.length === 0 ? (
                <div className="p-3 text-[12.5px] text-success bg-success-soft/40 border border-success/30 rounded-sm">
                  No misclassified items on this small test set.
                </div>
              ) : (
                <div className="divide-y divide-canvas-border border border-canvas-border rounded-sm">
                  {data.accuracy_report.wrong_results.map((w) => (
                    <div key={w.id} className="p-3 text-[12px] space-y-1">
                      <div className="flex items-center justify-between gap-2 flex-wrap">
                        <span className="font-mono font-semibold text-critical">
                          {w.error_type} · {w.id} ({w.language})
                        </span>
                        <span className="text-ink-secondary">
                          Expected: {w.expected_alert ? `ALERT (${w.expected_category})` : "NO ALERT"} · Got: {w.predicted_alert ? `ALERT (${w.predicted_category})` : `NO ALERT (${w.context_classification})`}
                        </span>
                      </div>
                      <p className="text-ink">“{w.text}”</p>
                      <p className="text-ink-secondary">{w.explanation}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </section>
    </div>
  );
}

