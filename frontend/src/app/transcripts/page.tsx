"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Edit3, Languages, Search } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, formatDuration } from "@/lib/format";
import { ContextBadge, PriorityBadge } from "@/components/Badges";

interface CorrectionRow {
  id: string;
  segment_id: string;
  version_number: number;
  original_text: string;
  corrected_text: string;
  reason: string;
  editor_name: string;
  created_at: string;
}

interface SearchRow {
  id: string;
  recording_id?: string | null;
  recording_ref?: string | null;
  recording_title?: string | null;
  processing_status?: string;
  start_time_sec: number;
  end_time_sec: number;
  speaker_label: string;
  speaker_uncertainty?: boolean;
  language_code: string;
  language_label: string;
  language_confidence?: number | null;
  is_code_mixed?: boolean;
  text_mode?: string;
  text: string;
  asr_confidence?: number | null;
  is_flagged: boolean;
  detection_category: string;
  detection_category_name: string;
  detection_priority: string;
  context_classification: string;
  correction_count?: number;
  latest_correction?: CorrectionRow | null;
}

function highlightText(text: string, query: string): React.ReactNode {
  const q = query.trim();
  if (!q) return text;
  const escaped = q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const parts = text.split(new RegExp(`(${escaped})`, "gi"));
  return parts.map((part, i) =>
    part.toLowerCase() === q.toLowerCase() ? (
      <mark key={i} className="bg-[#FEF08A] text-[#17231D] px-0.5 rounded-sm">
        {part}
      </mark>
    ) : (
      part
    )
  );
}

export default function TranscriptsPage() {
  const { user, hasPermission } = useAuth();
  const isAuditor = (user?.role?.code || "").toUpperCase() === "AUDITOR";
  const canCorrect = !isAuditor && hasPermission("transcripts:correct");

  const [rows, setRows] = useState<SearchRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [q, setQ] = useState("");
  const [language, setLanguage] = useState("");
  const [category, setCategory] = useState("");
  const [flaggedOnly, setFlaggedOnly] = useState(false);

  // Translation state
  const [targetLang, setTargetLang] = useState("en");
  const [translatedMap, setTranslatedMap] = useState<Record<string, { text: string; lang: string }>>({});
  const [translatingId, setTranslatingId] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState("");

  // Correction state
  const [editingId, setEditingId] = useState<string | null>(null);
  const [corrText, setCorrText] = useState("");
  const [corrReason, setCorrReason] = useState("");
  const [savingCorr, setSavingCorr] = useState(false);
  const [historyMap, setHistoryMap] = useState<Record<string, CorrectionRow[]>>({});

  const loadRows = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const p = new URLSearchParams();
      if (q.trim()) p.set("q", q.trim());
      if (language) p.set("language", language);
      if (category) p.set("category", category);
      if (flaggedOnly) p.set("flagged_only", "true");
      const list = await apiFetch<SearchRow[]>(`/transcripts/search?${p.toString()}`);
      setRows(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load transcripts.");
    } finally {
      setLoading(false);
    }
  }, [q, language, category, flaggedOnly]);

  useEffect(() => {
    loadRows();
  }, [loadRows]);

  async function translateSegment(r: SearchRow) {
    setTranslatingId(r.id);
    setActionNotice("");
    try {
      const res = await apiFetch<{ translated_text: string; target_lang: string }>("/translate", {
        method: "POST",
        body: JSON.stringify({ text: r.latest_correction?.corrected_text || r.text, target_lang: targetLang }),
      });
      setTranslatedMap((prev) => ({ ...prev, [r.id]: { text: res.translated_text, lang: res.target_lang } }));
    } catch (err) {
      setActionNotice(err instanceof Error ? err.message : "Translation service unavailable.");
    } finally {
      setTranslatingId(null);
    }
  }

  async function submitCorrection(segmentId: string) {
    if (!corrText.trim() || !corrReason.trim()) return;
    setSavingCorr(true);
    setActionNotice("");
    try {
      await apiFetch<CorrectionRow>(`/transcripts/segments/${segmentId}/corrections`, {
        method: "POST",
        body: JSON.stringify({ corrected_text: corrText.trim(), reason: corrReason.trim() }),
      });
      setEditingId(null);
      setCorrText("");
      setCorrReason("");
      await loadRows();
    } catch (err) {
      setActionNotice(err instanceof Error ? err.message : "Failed to save correction.");
    } finally {
      setSavingCorr(false);
    }
  }

  async function toggleHistory(segmentId: string) {
    if (historyMap[segmentId]) {
      setHistoryMap((prev) => {
        const next = { ...prev };
        delete next[segmentId];
        return next;
      });
      return;
    }
    try {
      const versions = await apiFetch<CorrectionRow[]>(`/transcripts/segments/${segmentId}/corrections`);
      setHistoryMap((prev) => ({ ...prev, [segmentId]: versions }));
    } catch {
      setActionNotice("Unable to load correction history.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="border-b border-canvas-border pb-4 flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-secondary">
            Searchable Multilingual Conversation Archive
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink mt-1">
            Transcript Explorer
          </h1>
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="transcript-target-lang" className="text-[12px] text-ink-secondary">Translate to:</label>
          <select
            id="transcript-target-lang"
            value={targetLang}
            onChange={(e) => setTargetLang(e.target.value)}
            className="px-2.5 py-1.5 bg-white border border-canvas-border rounded-sm text-[12.5px]"
          >
            <option value="en">English (en)</option>
            <option value="kn">Kannada (kn)</option>
            <option value="hi">Hindi (hi)</option>
            <option value="ta">Tamil (ta)</option>
            <option value="te">Telugu (te)</option>
          </select>
        </div>
      </div>

      <div className="bg-white border border-canvas-border rounded-sm p-4 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-4 h-4 absolute left-3 top-2.5 text-ink-tertiary" />
          <input
            id="transcripts-search"
            name="q"
            aria-label="Search transcripts"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search across Kannada, Tamil, Hindi, Telugu, Malayalam, and English transcripts…"
            className="w-full pl-9 pr-3 py-2 bg-canvas border border-canvas-border rounded-sm text-sm focus:outline-none focus:border-obsidian"
          />
        </div>
        <select id="transcripts-language" name="language" aria-label="Filter by language" value={language} onChange={(e) => setLanguage(e.target.value)} className="px-3 py-2 bg-canvas border border-canvas-border rounded-sm text-[13px]">
          <option value="">All Languages</option>
          <option value="en">English</option>
          <option value="kn">Kannada</option>
          <option value="hi">Hindi</option>
          <option value="ta">Tamil</option>
          <option value="te">Telugu</option>
          <option value="ml">Malayalam</option>
          <option value="kn-en">Mixed KN–EN</option>
          <option value="hi-en">Mixed HI–EN</option>
          <option value="ta-en">Mixed TA–EN</option>
          <option value="te-en">Mixed TE–EN</option>
          <option value="ml-en">Mixed ML–EN</option>
          <option value="kn-en">Mixed Kannada–English</option>
          <option value="hi-en">Mixed Hindi–English</option>
        </select>
        <select id="transcripts-category" name="category" aria-label="Filter by category" value={category} onChange={(e) => setCategory(e.target.value)} className="px-3 py-2 bg-canvas border border-canvas-border rounded-sm text-[13px]">
          <option value="">All Categories</option>
          <option value="THREAT">Threatening</option>
          <option value="VIOLENCE">Violence</option>
          <option value="ESCAPE">Escape</option>
          <option value="EMERGENCY_DISTRESS">Emergency / Distress</option>
          <option value="INTIMIDATION">Intimidation</option>
          <option value="PROHIBITED_ACTIVITY">Prohibited Activity</option>
          <option value="ABUSE">Abusive</option>
        </select>
        <label htmlFor="transcripts-flagged-only" className="inline-flex items-center gap-1.5 text-[13px] text-ink-secondary cursor-pointer">
          <input id="transcripts-flagged-only" name="flaggedOnly" type="checkbox" checked={flaggedOnly} onChange={(e) => setFlaggedOnly(e.target.checked)} />
          Flagged only
        </label>
      </div>

      {actionNotice && (
        <div className="p-3 bg-[#FFFBEB] border border-[#FDE68A] text-[#92400E] text-[12.5px] rounded-sm">
          {actionNotice}
        </div>
      )}

      {rows.length > 0 && (
        <div className="bg-[#F7F9F7] border border-canvas-border rounded-sm p-3 flex flex-wrap items-center gap-2 text-[11.5px]">
          <span className="font-semibold text-[#064E32]">Language Distribution:</span>
          {Object.entries(
            rows.reduce<Record<string, number>>((acc, r) => {
              const k = r.language_label || r.language_code || "Undetermined";
              acc[k] = (acc[k] || 0) + 1;
              return acc;
            }, {})
          ).map(([lbl, cnt]) => (
            <span key={lbl} className="px-2 py-0.5 bg-white border border-canvas-border rounded-sm text-ink-secondary">
              {lbl}: <strong className="text-ink">{cnt}</strong>
            </span>
          ))}
        </div>
      )}

      <div className="bg-white border border-canvas-border rounded-sm divide-y divide-canvas-border">
        {loading ? (
          <div className="p-10 text-center text-sm text-ink-tertiary">Loading transcripts…</div>
        ) : error ? (
          <div className="p-8 text-center text-sm text-critical-dark">{error}</div>
        ) : rows.length === 0 ? (
          <div className="p-10 text-center text-sm text-ink-tertiary">No transcript segments match your filters.</div>
        ) : (
          rows.map((r) => (
            <div key={r.id} className={`p-4 space-y-2.5 ${r.is_flagged ? "bg-critical-soft/30 border-l-2 border-l-critical" : ""}`}>
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-mono text-[11.5px] px-1.5 py-0.5 bg-canvas border border-canvas-border rounded-sm">
                    {formatDuration(r.start_time_sec)}–{formatDuration(r.end_time_sec)}
                  </span>
                  <span className="text-[11.5px] px-1.5 py-0.5 bg-canvas-subtle rounded-sm text-ink-secondary">
                    {r.speaker_label}
                  </span>
                  <span className="text-[11.5px] px-1.5 py-0.5 bg-canvas-subtle rounded-sm text-ink-secondary">{r.language_label}</span>
                  {(r.is_code_mixed || (r.language_code && r.language_code.includes("-"))) && (
                    <span className="text-[10.5px] px-1.5 py-0.5 bg-[#FAF6E6] border border-[#E2DCC5] text-[#36462E] font-semibold rounded-sm">
                      Code-Mixed
                    </span>
                  )}
                  {r.language_confidence != null && (
                    <span className="text-[11px] font-mono text-ink-tertiary">
                      LID: {Math.round(r.language_confidence * 100)}%
                    </span>
                  )}
                  {r.asr_confidence != null && (
                    <span className="text-[11px] font-mono text-ink-tertiary">ASR: {Math.round(r.asr_confidence * 100)}%</span>
                  )}
                  {r.recording_ref && <span className="font-mono text-[11px] text-ink-secondary">{r.recording_ref}</span>}
                </div>
                <div className="flex items-center gap-2 flex-wrap">
                  <ContextBadge context={r.context_classification} />
                  {r.detection_category !== "ROUTINE" && <PriorityBadge priority={r.detection_priority} />}
                  <button
                    type="button"
                    disabled={translatingId === r.id}
                    onClick={() => translateSegment(r)}
                    className="inline-flex items-center gap-1 px-2 py-1 text-[11.5px] bg-[#064E32] hover:bg-[#138A50] text-white rounded-sm disabled:opacity-40"
                  >
                    <Languages className="w-3 h-3" /> {translatingId === r.id ? "Translating…" : "Translate"}
                  </button>
                  {canCorrect && (
                    <button
                      type="button"
                      onClick={() => {
                        setEditingId(editingId === r.id ? null : r.id);
                        setCorrText(r.latest_correction?.corrected_text || r.text);
                        setCorrReason("");
                      }}
                      className="inline-flex items-center gap-1 px-2 py-1 text-[11.5px] bg-canvas border border-canvas-border rounded-sm"
                    >
                      <Edit3 className="w-3 h-3" /> Correct
                    </button>
                  )}
                  {r.recording_id && (
                    <Link href={`/recordings?id=${r.recording_id}&t=${r.start_time_sec}`} className="text-[12px] text-[#064E32] font-medium hover:underline">
                      Open Audio
                    </Link>
                  )}
                </div>
              </div>

              <div>
                <div className="text-[10.5px] uppercase tracking-wider text-ink-tertiary font-semibold">Original AI Transcript</div>
                <p className="mt-0.5 text-[13.5px] text-ink leading-relaxed">{highlightText(r.text, q)}</p>
              </div>

              {r.latest_correction && (
                <div className="p-2.5 bg-[#ECFDF3] border border-[#CBEAD7] rounded-sm">
                  <div className="flex items-center justify-between text-[11px] text-[#064E32] font-semibold">
                    <span>Manual Correction (v{r.latest_correction.version_number} by {r.latest_correction.editor_name})</span>
                    <button type="button" onClick={() => toggleHistory(r.id)} className="underline">
                      History ({r.correction_count || 1})
                    </button>
                  </div>
                  <p className="text-[13px] text-[#17231D] mt-1">{r.latest_correction.corrected_text}</p>
                  <div className="text-[11px] text-[#68756D] mt-0.5">Reason: {r.latest_correction.reason}</div>
                </div>
              )}

              {historyMap[r.id] && (
                <div className="p-2.5 bg-canvas-subtle border border-canvas-border rounded-sm space-y-1.5 text-[11.5px]">
                  {historyMap[r.id].map((h) => (
                    <div key={h.id} className="border-b border-canvas-border/60 pb-1 last:border-0">
                      <span className="font-mono font-semibold">v{h.version_number}</span> · {h.editor_name} · {formatDateTime(h.created_at)}: {h.corrected_text} ({h.reason})
                    </div>
                  ))}
                </div>
              )}

              {translatedMap[r.id] && (
                <div className="p-2.5 bg-[#F7F9F7] border border-[#E2E8E3] rounded-sm text-[13px] text-[#064E32]">
                  <span className="text-[10.5px] uppercase font-semibold block text-[#68756D]">
                    Machine Translation ({translatedMap[r.id].lang.toUpperCase()} · Source: {r.language_label || r.language_code})
                  </span>
                  {translatedMap[r.id].text}
                </div>
              )}

              {editingId === r.id && canCorrect && (
                <div className="p-3 bg-canvas border border-canvas-border rounded-sm space-y-2">
                  <textarea
                    id={`corr-text-${r.id}`}
                    name="correctedText"
                    aria-label="Corrected transcript text"
                    value={corrText}
                    onChange={(e) => setCorrText(e.target.value)}
                    rows={2}
                    className="w-full px-2.5 py-1.5 bg-white border border-canvas-border rounded-sm text-sm"
                    placeholder="Corrected transcript text (original AI text remains preserved)"
                  />
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      id={`corr-reason-${r.id}`}
                      name="correctionReason"
                      aria-label="Reason for correction"
                      value={corrReason}
                      onChange={(e) => setCorrReason(e.target.value)}
                      className="flex-1 min-w-[180px] px-2.5 py-1.5 bg-white border border-canvas-border rounded-sm text-sm"
                      placeholder="Reason for correction (required)"
                    />
                    <button
                      type="button"
                      disabled={savingCorr || !corrText.trim() || !corrReason.trim()}
                      onClick={() => submitCorrection(r.id)}
                      className="px-3 py-1.5 bg-[#064E32] text-white text-xs font-semibold rounded-sm disabled:opacity-40"
                    >
                      {savingCorr ? "Saving…" : "Save Correction"}
                    </button>
                  </div>
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
