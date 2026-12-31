"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { API_BASE, apiFetch, getStoredToken, protectedAudioUrl } from "@/lib/api";
import { formatDateTime, formatDuration } from "@/lib/format";
import { ContextBadge, PriorityBadge, StatusBadge } from "@/components/Badges";
import type { Recording, RecordingDetail, SpeakerSegmentItem, SpeakerSummaryItem } from "@/types";

const ALLOWED_EXTS = [".wav", ".mp3", ".m4a", ".ogg", ".webm", ".flac", ".mp4", ".mov", ".mkv", ".avi"];

export default function RecordingsPage() {
  const [recordings, setRecordings] = useState<Recording[]>([]);
  const [selected, setSelected] = useState<RecordingDetail | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [listError, setListError] = useState("");

  // Search & optional filters
  const [search, setSearch] = useState("");
  const [showFilters, setShowFilters] = useState(false);
  const [statusFilter, setStatusFilter] = useState("");
  const [flaggedOnly, setFlaggedOnly] = useState(false);

  // Upload modal
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadError, setUploadError] = useState("");
  const [isDragging, setIsDragging] = useState(false);
  const [title, setTitle] = useState("");
  const [zone, setZone] = useState("Visitor Wing A");
  const [manualTranscript, setManualTranscript] = useState("");
  const [runAsr, setRunAsr] = useState(true);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Detail actions
  const [notice, setNotice] = useState("");
  const [reprocessing, setReprocessing] = useState(false);
  const [asrLang, setAsrLang] = useState("en");
  const [translateLang, setTranslateLang] = useState("en");
  const [translating, setTranslating] = useState(false);
  const [translations, setTranslations] = useState<Record<string, string>>({});
  const [showAddSeg, setShowAddSeg] = useState(false);
  const [segText, setSegText] = useState("");
  const [segStart, setSegStart] = useState("0");
  const [segEnd, setSegEnd] = useState("6");

  // Speaker diarization & manual correction state
  const [speakerSummary, setSpeakerSummary] = useState<SpeakerSummaryItem[]>([]);
  const [speakerSegments, setSpeakerSegments] = useState<SpeakerSegmentItem[]>([]);
  const [diarizing, setDiarizing] = useState(false);
  const [diarError, setDiarError] = useState("");
  const [activeSpkSeg, setActiveSpkSeg] = useState<SpeakerSegmentItem | null>(null);
  const [corrLabel, setCorrLabel] = useState("Speaker 1");
  const [corrReason, setCorrReason] = useState("");
  const [savingSpkCorr, setSavingSpkCorr] = useState(false);

  const loadSpeakerData = useCallback(async (recId: string) => {
    setDiarError("");
    try {
      const [sumRes, segRes] = await Promise.all([
        apiFetch<{ speakers: SpeakerSummaryItem[] }>(`/recordings/${recId}/speakers`),
        apiFetch<SpeakerSegmentItem[]>(`/recordings/${recId}/speaker-segments`),
      ]);
      setSpeakerSummary(Array.isArray(sumRes?.speakers) ? sumRes.speakers : []);
      setSpeakerSegments(Array.isArray(segRes) ? segRes : []);
    } catch {
      setSpeakerSummary([]);
      setSpeakerSegments([]);
    }
  }, []);

  useEffect(() => {
    if (selected?.id) {
      loadSpeakerData(selected.id);
      setActiveSpkSeg(null);
    } else {
      setSpeakerSummary([]);
      setSpeakerSegments([]);
    }
  }, [selected?.id, loadSpeakerData]);

  async function handleRunDiarization() {
    if (!selected) return;
    setDiarizing(true);
    setDiarError("");
    try {
      await apiFetch(`/recordings/${selected.id}/diarize`, { method: "POST" });
      await loadSpeakerData(selected.id);
      const updated = await apiFetch<RecordingDetail>(`/recordings/${selected.id}`);
      setSelected(updated);
      setNotice("Speaker diarization completed (anonymous Speaker 1..N labels).");
    } catch (err) {
      setDiarError(err instanceof Error ? err.message : "Diarization failed.");
    } finally {
      setDiarizing(false);
    }
  }

  async function submitSpeakerCorrection(actionType: "REASSIGN" | "MARK_UNKNOWN") {
    if (!selected || !activeSpkSeg || corrReason.trim().length < 2) return;
    setSavingSpkCorr(true);
    setDiarError("");
    try {
      await apiFetch(`/recordings/${selected.id}/speaker-corrections`, {
        method: "POST",
        body: JSON.stringify({
          speaker_segment_id: activeSpkSeg.id,
          transcript_segment_id: activeSpkSeg.transcript_segment_id,
          corrected_speaker_label: actionType === "MARK_UNKNOWN" ? "Speaker Unknown" : corrLabel.trim(),
          action_type: actionType,
          reason: corrReason.trim(),
        }),
      });
      setCorrReason("");
      setActiveSpkSeg(null);
      await loadSpeakerData(selected.id);
      const updated = await apiFetch<RecordingDetail>(`/recordings/${selected.id}`);
      setSelected(updated);
      setNotice("Speaker correction saved to audit trail.");
    } catch (err) {
      setDiarError(err instanceof Error ? err.message : "Could not save speaker correction.");
    } finally {
      setSavingSpkCorr(false);
    }
  }

  // Audio playback
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [mediaDuration, setMediaDuration] = useState(0);
  const stopAtRef = useRef<number | null>(null);

  const loadList = useCallback(async () => {
    setLoadingList(true);
    setListError("");
    try {
      const p = new URLSearchParams();
      if (search.trim()) p.set("search", search.trim());
      if (statusFilter) p.set("status", statusFilter);
      if (flaggedOnly) p.set("flagged_only", "true");
      const list = await apiFetch<Recording[]>(`/recordings?${p.toString()}`);
      setRecordings(list);
      return list;
    } catch (err) {
      setListError(err instanceof Error ? err.message : "Failed to load recordings.");
      return [];
    } finally {
      setLoadingList(false);
    }
  }, [search, statusFilter, flaggedOnly]);

  const loadDetail = useCallback(async (id: string) => {
    setNotice("");
    stopAtRef.current = null;
    try {
      const detail = await apiFetch<RecordingDetail>(`/recordings/${id}`);
      setSelected(detail);
      setPlaying(false);
      setCurrentTime(0);
      setShowAddSeg(false);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Failed to load recording details.");
    }
  }, []);

  useEffect(() => {
    loadList().then((list) => {
      if (list.length > 0 && !selected) {
        const params = new URLSearchParams(window.location.search);
        const paramId = params.get("id");
        const paramT = parseFloat(params.get("t") || "");
        const targetId = paramId && list.some((r) => r.id === paramId) ? paramId : list[0].id;
        loadDetail(targetId).then(() => {
          if (!Number.isNaN(paramT) && paramT > 0) {
            setTimeout(() => {
              if (audioRef.current) {
                audioRef.current.currentTime = paramT;
                setCurrentTime(paramT);
              }
            }, 350);
          }
        });
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadList]);

  async function handleUpload(file: File) {
    setUploadError("");
    const lower = file.name.toLowerCase();
    if (!ALLOWED_EXTS.some((ext) => lower.endsWith(ext))) {
      setUploadError(`Unsupported format. Use: ${ALLOWED_EXTS.join(", ")}`);
      return;
    }
    setUploading(true);
    setUploadProgress(0);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("title", title);
      form.append("facility_zone", zone);
      form.append("manual_transcript", manualTranscript);
      form.append("run_asr", String(runAsr));

      const token = getStoredToken() || "";
      const created = await new Promise<RecordingDetail>((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open("POST", `${API_BASE}/recordings/upload`);
        if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
        xhr.upload.onprogress = (ev) => {
          if (ev.lengthComputable) setUploadProgress(Math.round((ev.loaded / ev.total) * 100));
        };
        xhr.onload = () => {
          if (xhr.status >= 200 && xhr.status < 300) {
            resolve(JSON.parse(xhr.responseText));
          } else {
            try {
              reject(new Error(JSON.parse(xhr.responseText).detail || "Upload failed."));
            } catch {
              reject(new Error("Upload failed."));
            }
          }
        };
        xhr.onerror = () => reject(new Error("Network error during upload."));
        xhr.send(form);
      });

      const isVideo = [".mp4", ".mov", ".mkv", ".avi", ".webm"].some((ext) => lower.endsWith(ext));
      if (isVideo) {
        await apiFetch(`/video/recordings/${created.id}/analyze-video`, { method: "POST" }).catch(() => {});
        await apiFetch("/unified-intelligence/analyze", {
          method: "POST",
          body: JSON.stringify({ recording_id: created.id, window_sec: 5.0 }),
        }).catch(() => {});
      }

      setTitle("");
      setManualTranscript("");
      setUploadOpen(false);
      await loadList();
      setSelected(created);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function handleReprocess() {
    if (!selected?.has_audio_file) return;
    setReprocessing(true);
    setNotice("");
    try {
      const updated = await apiFetch<RecordingDetail>(
        `/recordings/${selected.id}/reprocess?language=${encodeURIComponent(asrLang)}`,
        { method: "POST" }
      );
      setSelected(updated);
      await loadList();
      setNotice(updated.processing_note || "Transcription updated.");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not run transcription.");
    } finally {
      setReprocessing(false);
    }
  }

  async function handleTranslateTranscript() {
    if (!selected || selected.segments.length === 0) return;
    setTranslating(true);
    setNotice("");
    try {
      const next: Record<string, string> = {};
      for (const seg of selected.segments) {
        const res = await apiFetch<{ translated_text: string }>("/translate", {
          method: "POST",
          body: JSON.stringify({ text: seg.text, target_lang: translateLang }),
        });
        next[seg.id] = res.translated_text;
      }
      setTranslations(next);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Translation failed.");
    } finally {
      setTranslating(false);
    }
  }

  async function handleVerify() {
    if (!selected) return;
    try {
      const res = await apiFetch<{ verified: boolean; reason?: string; checked_at?: string; note?: string }>(
        `/recordings/${selected.id}/verify`
      );
      if (res.verified) {
        setNotice(`SHA-256 verified (${formatDateTime(res.checked_at)}). ${res.note || ""}`.trim());
      } else {
        setNotice(res.reason || "Verification failed: file checksum does not match stored SHA-256.");
      }
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not verify file integrity.");
    }
  }

  async function handleDelete() {
    if (!selected || !window.confirm(`Delete ${selected.reference_code}?`)) return;
    await apiFetch(`/recordings/${selected.id}`, { method: "DELETE" });
    setSelected(null);
    const list = await loadList();
    if (list.length > 0) loadDetail(list[0].id);
  }

  async function handleAddSegment(e: React.FormEvent) {
    e.preventDefault();
    if (!selected || !segText.trim()) return;
    await apiFetch(`/recordings/${selected.id}/analyze-text`, {
      method: "POST",
      body: JSON.stringify({
        text: segText.trim(),
        speaker_label: "Speaker",
        start_time_sec: Number(segStart) || 0,
        end_time_sec: Number(segEnd) || 6,
      }),
    });
    setSegText("");
    setShowAddSeg(false);
    await loadDetail(selected.id);
    await loadList();
  }

  function seekTo(sec: number, autoStopAt?: number) {
    stopAtRef.current = autoStopAt ?? null;
    if (audioRef.current && selected?.has_audio_file) {
      audioRef.current.currentTime = sec;
      audioRef.current.play().catch(() => { });
      setPlaying(true);
    }
    setCurrentTime(sec);
  }

  const flaggedDetections = useMemo(
    () => (selected?.detections || []).filter((d) => d.category_code !== "ROUTINE"),
    [selected]
  );

  return (
    <div className="space-y-6">
      {/* Simple, calm header */}
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">Recordings</h1>
          <p className="text-[13.5px] text-ink-secondary mt-0.5">
            Upload audio, review transcripts, and jump to flagged moments.
          </p>
        </div>
        <button
          onClick={() => {
            setUploadError("");
            setUploadOpen(true);
          }}
          className="inline-flex items-center gap-2 px-4 py-2 bg-obsidian hover:bg-obsidian-soft text-white text-[13px] font-medium rounded-sm transition-colors shrink-0"
        >
          <Upload className="w-4 h-4 text-white" /> Upload Audio
        </button>
      </div>

      {/* Upload Modal (keeps main workspace clean!) */}
      {uploadOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setIsDragging(false);
              const f = e.dataTransfer.files?.[0];
              if (f) handleUpload(f);
            }}
            className={`w-full max-w-lg bg-white border ${isDragging ? "border-amberx" : "border-canvas-border"} rounded-sm shadow-xl p-6 space-y-4`}
          >
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-ink">Upload Audio Recording</h2>
              <button onClick={() => setUploadOpen(false)} className="text-ink-secondary hover:text-ink">
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-3">
              <input
                id="upload-title"
                name="title"
                aria-label="Recording title"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Title (optional)"
                className="w-full px-3 py-2 bg-canvas border border-canvas-border rounded-sm text-sm focus:outline-none focus:border-obsidian"
              />
              <input
                id="upload-zone"
                name="zone"
                aria-label="Facility zone"
                type="text"
                value={zone}
                onChange={(e) => setZone(e.target.value)}
                placeholder="Facility zone"
                className="w-full px-3 py-2 bg-canvas border border-canvas-border rounded-sm text-sm focus:outline-none focus:border-obsidian"
              />
              <textarea
                id="upload-manual-transcript"
                name="manualTranscript"
                aria-label="Optional transcript lines"
                value={manualTranscript}
                onChange={(e) => setManualTranscript(e.target.value)}
                rows={3}
                placeholder="Optional transcript lines (one per segment) for instant threat screening."
                className="w-full px-3 py-2 bg-canvas border border-canvas-border rounded-sm text-[13px] focus:outline-none focus:border-obsidian"
              />
              <label htmlFor="upload-run-asr" className="flex items-center gap-2 text-[12.5px] text-ink-secondary cursor-pointer">
                <input id="upload-run-asr" name="runAsr" type="checkbox" checked={runAsr} onChange={(e) => setRunAsr(e.target.checked)} />
                Run automatic speech-to-text (Whisper)
              </label>
            </div>

            <input
              id="upload-audio-file"
              name="audioFile"
              aria-label="Audio file"
              ref={fileInputRef}
              type="file"
              accept=".wav,.mp3,.m4a,.ogg,.webm,.flac,.mp4,.mov,.mkv,.avi,audio/*,video/*"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleUpload(f);
              }}
            />

            {uploading && (
              <div className="space-y-2">
                <div className="flex items-center justify-between text-[11px] font-medium text-ink-secondary">
                  <span className={uploadProgress < 100 ? "text-[#064E32] font-semibold" : "text-[#138A50]"}>1. Uploading</span>
                  <span className={uploadProgress === 100 ? "text-[#064E32] font-semibold" : ""}>2. Transcribing</span>
                  <span className={uploadProgress === 100 ? "text-[#064E32] font-semibold" : ""}>3. Analysing</span>
                  <span>4. Done</span>
                </div>
                <div className="h-1.5 bg-canvas-subtle rounded-sm overflow-hidden">
                  <div className="h-full bg-[#138A50] transition-all" style={{ width: `${uploadProgress}%` }} />
                </div>
                <div className="text-[11.5px] text-ink-secondary text-right font-mono">{uploadProgress}%</div>
              </div>
            )}

            {uploadError && (
              <div className="p-2.5 bg-critical-soft border border-critical/30 text-[12px] text-critical-dark rounded-sm flex items-center gap-2">
                <AlertCircle className="w-3.5 h-3.5 shrink-0" /> {uploadError}
              </div>
            )}

            <button
              type="button"
              disabled={uploading}
              onClick={() => fileInputRef.current?.click()}
              className="w-full py-3 border border-dashed border-obsidian/40 hover:border-amberx bg-canvas rounded-sm text-[13px] font-medium text-ink transition-colors disabled:opacity-50"
            >
              {uploading ? "Uploading & Analysing…" : "Choose or Drop Audio File (WAV, MP3, M4A)"}
            </button>
          </div>
        </div>
      )}

      {/* Main 2-column workspace */}
      <div className="grid lg:grid-cols-12 gap-6 items-start">
        {/* Left column: search + list */}
        <div className="lg:col-span-4 space-y-3">
          <div className="flex items-center gap-2">
            <div className="relative flex-1">
              <Search className="w-3.5 h-3.5 absolute left-3 top-2.5 text-ink-tertiary" />
              <input
                id="recordings-search"
                name="search"
                aria-label="Search recordings or text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search recordings or text…"
                className="w-full pl-8 pr-3 py-2 bg-white border border-canvas-border rounded-sm text-[13px] focus:outline-none focus:border-obsidian"
              />
            </div>
            <button
              type="button"
              onClick={() => setShowFilters((v) => !v)}
              className={`p-2 border rounded-sm transition-colors ${showFilters || statusFilter || flaggedOnly
                  ? "bg-obsidian text-white border-obsidian"
                  : "bg-white text-ink-secondary border-canvas-border hover:text-ink"
                }`}
              title="Filters"
            >
              <SlidersHorizontal className="w-4 h-4" />
            </button>
          </div>

          {showFilters && (
            <div className="bg-white border border-canvas-border rounded-sm p-3 space-y-2.5 text-[12.5px]">
              <select
                id="recordings-status-filter"
                name="statusFilter"
                aria-label="Filter recordings by status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="w-full px-2.5 py-1.5 bg-canvas border border-canvas-border rounded-sm"
              >
                <option value="">All Statuses</option>
                <option value="COMPLETED">Completed</option>
                <option value="TRANSCRIPTION_PENDING">Pending Transcription</option>
              </select>
              <label htmlFor="recordings-flagged-only" className="flex items-center gap-2 text-ink-secondary cursor-pointer">
                <input id="recordings-flagged-only" name="flaggedOnly" type="checkbox" checked={flaggedOnly} onChange={(e) => setFlaggedOnly(e.target.checked)} />
                Flagged recordings only
              </label>
            </div>
          )}

          <div className="bg-white border border-canvas-border rounded-sm divide-y divide-canvas-border max-h-[640px] overflow-y-auto">
            {loadingList ? (
              <div className="p-8 text-center text-sm text-ink-tertiary">Loading recordings…</div>
            ) : listError ? (
              <div className="p-6 text-center text-sm text-critical-dark">{listError}</div>
            ) : recordings.length === 0 ? (
              <div className="p-8 text-center text-sm text-ink-tertiary">No recordings found.</div>
            ) : (
              recordings.map((rec) => {
                const active = selected?.id === rec.id;
                return (
                  <button
                    key={rec.id}
                    onClick={() => loadDetail(rec.id)}
                    className={`w-full text-left px-4 py-3.5 transition-colors ${active ? "bg-[#FAF6E6] border-l-2 border-l-[#4A5D3F]" : "hover:bg-[#FAF6E6]/40"
                      }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className={`text-[13px] font-medium line-clamp-1 ${active ? "text-[#36462E] font-semibold" : "text-ink"}`}>
                        {rec.title}
                      </span>
                      {rec.detection_count > 0 && (
                        <span className="w-2 h-2 rounded-full shrink-0 bg-critical" />
                      )}
                    </div>
                    <div className={`text-[11.5px] mt-1 flex items-center justify-between ${active ? "text-[#525E49]" : "text-ink-tertiary"}`}>
                      <span className="font-mono">{rec.reference_code}</span>
                      <span className="tabular-nums">{formatDuration(rec.duration_seconds)}</span>
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </div>

        {/* Right column: calm focused inspector */}
        <div className="lg:col-span-8 space-y-5">
          {!selected ? (
            <div className="bg-white border border-canvas-border rounded-sm p-14 text-center text-sm text-ink-secondary">
              Select a recording to inspect its audio and transcript.
            </div>
          ) : (
            <>
              <div className="bg-white border border-canvas-border rounded-sm p-6 space-y-5">
                {/* Title + compact action buttons */}
                <div className="flex items-start justify-between gap-4">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-mono text-[11.5px] text-ink-secondary">{selected.reference_code}</span>
                      <StatusBadge status={selected.processing_status} />
                    </div>
                    <h2 className="text-lg font-semibold text-ink mt-1.5">
                      {selected.title}
                    </h2>
                    <div className="text-[12px] text-ink-secondary mt-1">
                      {selected.facility_zone} · {formatDuration(selected.duration_seconds)} · {flaggedDetections.length} flag{flaggedDetections.length !== 1 ? "s" : ""}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {selected.has_audio_file && (
                      <>
                        <select
                          id="recording-asr-lang"
                          name="asrLang"
                          aria-label="Language for Re-run Speech-to-Text"
                          value={asrLang}
                          onChange={(e) => setAsrLang(e.target.value)}
                          className="px-2 py-1.5 text-[12px] bg-canvas border border-canvas-border rounded-sm"
                          title="Language for Re-run Speech-to-Text"
                        >
                          <option value="auto">Auto</option>
                          <option value="kn">KN</option>
                          <option value="hi">HI</option>
                          <option value="ta">TA</option>
                          <option value="te">TE</option>
                          <option value="auto">Auto</option>
                        </select>
                        <button
                          onClick={handleReprocess}
                          disabled={reprocessing}
                          title="Re-run Speech-to-Text"
                          className="p-2 bg-canvas border border-canvas-border hover:border-obsidian rounded-sm text-ink disabled:opacity-40"
                        >
                          <RefreshCw className={`w-3.5 h-3.5 ${reprocessing ? "animate-spin" : ""}`} />
                        </button>
                      </>
                    )}
                    <button
                      onClick={handleVerify}
                      title="Verify SHA-256 Integrity"
                      className="p-2 bg-canvas border border-canvas-border hover:border-obsidian rounded-sm text-success"
                    >
                      <ShieldCheck className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={handleDelete}
                      title="Delete recording"
                      className="p-2 bg-canvas border border-canvas-border hover:border-critical rounded-sm text-critical-dark"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                {notice && (
                  <div className="px-3 py-2 bg-success-soft border border-success/25 rounded-sm text-[12px] text-success-dark flex items-center gap-2">
                    <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                    {notice}
                  </div>
                )}

                {/* Clean Light Audio Player */}
                <div className="bg-[#FAF6E6] border border-[#E2DCC5] rounded-sm p-4 text-ink">
                  {selected.has_audio_file && (
                    <audio
                      ref={audioRef}
                      src={protectedAudioUrl(selected.id)}
                      onLoadedMetadata={(e) => {
                        const d = e.currentTarget.duration;
                        if (Number.isFinite(d) && d > 0) setMediaDuration(d);
                      }}
                      onDurationChange={(e) => {
                        const d = e.currentTarget.duration;
                        if (Number.isFinite(d) && d > 0) setMediaDuration(d);
                      }}
                      onTimeUpdate={(e) => {
                        const t = (e.target as HTMLAudioElement).currentTime;
                        setCurrentTime(t);
                        if (stopAtRef.current !== null && t >= stopAtRef.current) {
                          e.currentTarget.pause();
                          stopAtRef.current = null;
                          setPlaying(false);
                        }
                      }}
                      onEnded={() => setPlaying(false)}
                      preload="metadata"
                    />
                  )}
                  <div className="flex items-center gap-4">
                    <button
                      type="button"
                      disabled={!selected.has_audio_file}
                      onClick={() => {
                        if (!audioRef.current) return;
                        stopAtRef.current = null;
                        if (playing) {
                          audioRef.current.pause();
                          setPlaying(false);
                        } else {
                          audioRef.current.play().catch(() => { });
                          setPlaying(true);
                        }
                      }}
                      className="w-9 h-9 rounded-sm bg-amberx text-obsidian flex items-center justify-center shrink-0 disabled:opacity-35"
                    >
                      {playing ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4 ml-0.5" />}
                    </button>

                    <div className="flex-1 flex items-center gap-[3px] h-10 overflow-hidden">
                      {(selected.waveform_peaks?.length ? selected.waveform_peaks : Array(40).fill(0.2)).map((peak, i, arr) => {
                        const pct = (i / arr.length) * (selected.duration_seconds || 1);
                        const active = pct <= currentTime;
                        const flagged = flaggedDetections.some((d) => pct >= d.start_time_sec && pct <= d.end_time_sec);
                        return (
                          <button
                            key={i}
                            type="button"
                            onClick={() => seekTo(pct)}
                            style={{ height: `${Math.max(16, Math.min(100, peak * 100))}%` }}
                            className={`flex-1 rounded-[1px] transition-colors ${flagged ? "bg-critical" : active ? "bg-[#4A5D3F]" : "bg-[#D9D2B6]"
                              }`}
                            title={formatDuration(pct)}
                          />
                        );
                      })}
                    </div>

                    <span className="font-mono text-[12px] text-[#525E49] tabular-nums shrink-0">
                      {formatDuration(currentTime)} / {formatDuration(selected.duration_seconds > 0 ? selected.duration_seconds : mediaDuration)}
                    </span>
                  </div>

                  {flaggedDetections.length > 0 && (
                    <div className="mt-3 pt-3 border-t border-[#E2DCC5] flex flex-wrap gap-1.5">
                      {flaggedDetections.map((d) => (
                        <button
                          key={d.id}
                          onClick={() => seekTo(d.start_time_sec, d.end_time_sec)}
                          className="text-[11px] font-mono px-2 py-0.5 rounded-sm bg-[#FCECEC] border border-critical/35 text-critical-dark hover:bg-critical/15"
                        >
                          ▶ {formatDuration(d.start_time_sec)} · {d.category_code}
                          {d.matched_signals && d.matched_signals.length > 0 ? ` (${d.matched_signals.join(", ")})` : ""}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {/* Speaker Timeline & Anonymous Attribution */}
              <div className="bg-white border border-canvas-border rounded-sm p-5 space-y-3">
                <div className="flex items-center justify-between gap-3 flex-wrap">
                  <div>
                    <h3 className="text-[13.5px] font-semibold text-ink">Speaker Timeline (Anonymous Labels)</h3>
                    <p className="text-[11.5px] text-ink-tertiary">
                      Recording-scoped Speaker 1 / Speaker 2 / Speaker Unknown labels only — never mapped to real-world identity.
                    </p>
                  </div>
                  {selected.has_audio_file && (
                    <button
                      type="button"
                      disabled={diarizing}
                      onClick={handleRunDiarization}
                      className="px-3 py-1.5 text-[12px] font-medium bg-[#064E32] hover:bg-[#138A50] text-white rounded-sm disabled:opacity-40"
                    >
                      {diarizing ? "Diarizing…" : "Run Diarization"}
                    </button>
                  )}
                </div>

                {diarError && (
                  <div className="p-2.5 bg-critical-soft border border-critical/35 rounded-sm text-[12px] text-critical-dark">
                    {diarError}
                  </div>
                )}

                {speakerSummary.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {speakerSummary.map((sp) => {
                      const colorCls =
                        sp.speaker_label === "Speaker 1"
                          ? "bg-[#E8F5EE] border-[#138A50]/40 text-[#064E32]"
                          : sp.speaker_label === "Speaker 2"
                            ? "bg-[#EFF6FF] border-[#3B82F6]/40 text-[#1E3A8A]"
                            : sp.speaker_label === "Speaker Unknown"
                              ? "bg-[#F3F4F6] border-[#9CA3AF]/50 text-[#374151]"
                              : "bg-[#F5F3FF] border-[#8B5CF6]/40 text-[#5B21B6]";
                      return (
                        <span key={sp.speaker_label} className={`px-2.5 py-1 text-[11.5px] border rounded-sm font-medium ${colorCls}`}>
                          {sp.speaker_label} · {sp.segment_count} seg ({sp.total_duration_sec}s)
                          {sp.uncertain_count > 0 ? ` · ${sp.uncertain_count} uncertain` : ""}
                          {sp.overlap_count > 0 ? ` · ${sp.overlap_count} overlap` : ""}
                        </span>
                      );
                    })}
                  </div>
                )}

                {speakerSegments.length === 0 ? (
                  <div className="text-[12px] text-ink-tertiary">
                    No diarization timeline generated yet. Click &ldquo;Run Diarization&rdquo; to align anonymous speaker intervals.
                  </div>
                ) : (
                  <div className="space-y-2">
                    <div className="flex items-center gap-1 h-7 bg-canvas border border-canvas-border rounded-sm p-1 overflow-x-auto">
                      {speakerSegments.map((ss) => {
                        const trackColor =
                          ss.speaker_label === "Speaker 1"
                            ? "bg-[#138A50]"
                            : ss.speaker_label === "Speaker 2"
                              ? "bg-[#2563EB]"
                              : ss.speaker_label === "Speaker Unknown"
                                ? "bg-[#9CA3AF]"
                                : "bg-[#7C3AED]";
                        const isSelectedSeg = activeSpkSeg?.id === ss.id;
                        return (
                          <button
                            key={ss.id}
                            type="button"
                            onClick={() => {
                              setActiveSpkSeg(ss);
                              setCorrLabel(ss.speaker_label === "Speaker Unknown" ? "Speaker 1" : ss.speaker_label);
                              seekTo(ss.start_time_sec, ss.end_time_sec);
                            }}
                            title={`${ss.speaker_label} (${formatDuration(ss.start_time_sec)}–${formatDuration(ss.end_time_sec)})`}
                            className={`h-full min-w-[28px] flex-1 rounded-[2px] text-[10px] text-white font-mono truncate px-1 ${trackColor} ${
                              isSelectedSeg ? "ring-2 ring-obsidian" : "opacity-85 hover:opacity-100"
                            }`}
                          >
                            {ss.speaker_label.replace("Speaker ", "S")}
                            {ss.is_uncertain ? "?" : ""}
                          </button>
                        );
                      })}
                    </div>

                    {activeSpkSeg && (
                      <div className="p-3 bg-[#F7F9F7] border border-canvas-border rounded-sm space-y-2 text-[12px]">
                        <div className="flex items-center justify-between gap-2 flex-wrap">
                          <span className="font-semibold text-ink">
                            Selected Interval: {activeSpkSeg.speaker_label} ({formatDuration(activeSpkSeg.start_time_sec)}–{formatDuration(activeSpkSeg.end_time_sec)})
                          </span>
                          <span className="font-mono text-[11px] text-ink-tertiary">
                            {activeSpkSeg.is_uncertain ? "Uncertain attribution" : "Attributed"}
                            {activeSpkSeg.is_overlap ? " · Overlap detected" : ""}
                            {activeSpkSeg.diarization_confidence != null ? ` · Conf ${Math.round(activeSpkSeg.diarization_confidence * 100)}%` : ""}
                          </span>
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          <input
                            id="spk-corr-label"
                            name="correctedSpeakerLabel"
                            aria-label="Corrected speaker label"
                            value={corrLabel}
                            onChange={(e) => setCorrLabel(e.target.value)}
                            placeholder="Speaker 1"
                            className="w-32 px-2 py-1 bg-white border border-canvas-border rounded-sm text-[12px]"
                          />
                          <input
                            id="spk-corr-reason"
                            name="speakerCorrectionReason"
                            aria-label="Speaker correction reason"
                            value={corrReason}
                            onChange={(e) => setCorrReason(e.target.value)}
                            placeholder="Reason for speaker correction (required)…"
                            className="flex-1 min-w-[180px] px-2 py-1 bg-white border border-canvas-border rounded-sm text-[12px]"
                          />
                          <button
                            type="button"
                            disabled={savingSpkCorr || corrReason.trim().length < 2}
                            onClick={() => submitSpeakerCorrection("REASSIGN")}
                            className="px-2.5 py-1 bg-[#064E32] text-white rounded-sm font-medium disabled:opacity-40"
                          >
                            Save Speaker
                          </button>
                          <button
                            type="button"
                            disabled={savingSpkCorr || corrReason.trim().length < 2}
                            onClick={() => submitSpeakerCorrection("MARK_UNKNOWN")}
                            className="px-2.5 py-1 bg-white border border-canvas-border text-ink rounded-sm font-medium disabled:opacity-40"
                          >
                            Mark Unknown
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Clean Transcript + Translator */}
              <div className="bg-white border border-canvas-border rounded-sm">
                <div className="px-6 py-3.5 border-b border-canvas-border flex items-center justify-between gap-3 flex-wrap">
                  <h3 className="text-[13.5px] font-semibold text-ink">Transcript</h3>
                  <div className="flex items-center gap-2">
                    <select
                      id="recording-translate-lang"
                      name="translateLang"
                      aria-label="Translate transcript language"
                      value={translateLang}
                      onChange={(e) => setTranslateLang(e.target.value)}
                      className="px-2 py-1 text-[12px] bg-canvas border border-canvas-border rounded-sm"
                    >
                      <option value="en">English</option>
                      <option value="kn">Kannada (ಕನ್ನಡ)</option>
                      <option value="hi">Hindi (हिन्दी)</option>
                      <option value="ta">Tamil (தமிழ்)</option>
                      <option value="te">Telugu (తెలుగు)</option>
                    </select>
                    <button
                      type="button"
                      onClick={handleTranslateTranscript}
                      disabled={translating || selected.segments.length === 0}
                      className="px-2.5 py-1 text-[12px] font-medium bg-[#064E32] hover:bg-[#138A50] text-white rounded-sm disabled:opacity-40"
                    >
                      {translating ? "Translating…" : "Translate"}
                    </button>
                    <button
                      onClick={() => setShowAddSeg((v) => !v)}
                      className="inline-flex items-center gap-1 text-[12px] font-medium text-ink-secondary hover:text-ink ml-1"
                    >
                      <Plus className="w-3.5 h-3.5" /> Add line
                    </button>
                  </div>
                </div>

                {showAddSeg && (
                  <form onSubmit={handleAddSegment} className="p-4 bg-canvas border-b border-canvas-border space-y-2.5">
                    <textarea
                      id="recording-seg-text"
                      name="segText"
                      aria-label="Spoken line text"
                      required
                      rows={2}
                      value={segText}
                      onChange={(e) => setSegText(e.target.value)}
                      placeholder="Paste or type spoken line (English, ಕನ್ನಡ, हिन्दी, தமிழ், or mixed)…"
                      className="w-full px-3 py-2 bg-white border border-canvas-border rounded-sm text-[13px]"
                    />
                    <div className="flex items-center gap-2">
                      <input id="recording-seg-start" name="segStart" aria-label="Start seconds" type="number" step="0.5" min="0" value={segStart} onChange={(e) => setSegStart(e.target.value)} placeholder="Start (s)" className="w-24 px-2.5 py-1.5 bg-white border border-canvas-border rounded-sm text-[12px]" />
                      <input id="recording-seg-end" name="segEnd" aria-label="End seconds" type="number" step="0.5" min="0" value={segEnd} onChange={(e) => setSegEnd(e.target.value)} placeholder="End (s)" className="w-24 px-2.5 py-1.5 bg-white border border-canvas-border rounded-sm text-[12px]" />
                      <button type="submit" className="ml-auto px-3.5 py-1.5 bg-obsidian text-white text-[12px] font-medium rounded-sm">
                        Analyse Line
                      </button>
                    </div>
                  </form>
                )}

                <div className="divide-y divide-canvas-border">
                  {selected.segments.length === 0 ? (
                    <div className="p-8 text-sm text-ink-tertiary text-center">
                      No transcript yet. Use <strong>Re-run Speech-to-Text</strong> or <strong>+ Add line</strong>.
                    </div>
                  ) : (
                    selected.segments.map((seg) => {
                      const det = selected.detections.find((d) => d.segment_id === seg.id);
                      const isPlayingNow = selected.has_audio_file && playing && currentTime >= seg.start_time_sec && currentTime <= seg.end_time_sec;
                      return (
                        <div
                          key={seg.id}
                          className={`px-6 py-4 transition-colors ${isPlayingNow
                              ? "bg-amberx-soft/60 border-l-2 border-l-amberx"
                              : seg.is_flagged
                                ? "bg-critical-soft/30 border-l-2 border-l-critical"
                                : ""
                            }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <div className="flex items-center gap-2.5 text-[12px] text-ink-secondary">
                              <button
                                onClick={() => seekTo(seg.start_time_sec, seg.end_time_sec)}
                                className="font-mono hover:text-amberx-dark"
                              >
                                {formatDuration(seg.start_time_sec)}
                              </button>
                              <span className="font-medium text-ink" title={seg.speaker_uncertainty ? "Anonymous acoustic heuristic label — unverified, not proof of identity." : undefined}>
                                {seg.speaker_label}
                                {seg.speaker_uncertainty && (
                                  <span className="ml-1 text-[10px] font-normal text-ink-tertiary">(unverified)</span>
                                )}
                              </span>
                              <span className="text-[11px] text-ink-tertiary">Source: {seg.language_label}</span>
                              {seg.text_mode === "ENGLISH_TRANSLATION" && (
                                <span className="text-[10px] font-medium px-1.5 py-0.5 bg-amberx-soft border border-canvas-border rounded-sm text-[#36462E]">
                                  Machine Translation
                                </span>
                              )}
                            </div>
                            {det && det.category_code !== "ROUTINE" && (
                              <div className="flex items-center gap-1.5">
                                <ContextBadge context={det.context_classification} />
                                <PriorityBadge priority={det.priority} />
                              </div>
                            )}
                          </div>
                          <p className="mt-1.5 text-[14px] leading-relaxed text-ink">{seg.text}</p>
                          {seg.translated_text && !translations[seg.id] && (
                            <div className="mt-1 text-[13px] text-[#064E32] bg-[#F7F9F7] border border-[#E2E8E3] rounded-sm px-2.5 py-1.5">
                              <span className="text-[10px] uppercase font-semibold block text-[#68756D]">
                                Machine Translation (Source: {seg.language_label})
                              </span>
                              {seg.translated_text}
                            </div>
                          )}
                          {translations[seg.id] && (
                            <div className="mt-1 text-[13px] text-[#064E32] bg-[#F7F9F7] border border-[#E2E8E3] rounded-sm px-2.5 py-1.5">
                              <span className="text-[10px] uppercase font-semibold block text-[#68756D]">
                                Machine Translation ({translateLang.toUpperCase()} · Source: {seg.language_label})
                              </span>
                              {translations[seg.id]}
                            </div>
                          )}
                          {det && det.matched_signals && det.matched_signals.length > 0 && (
                            <div className="mt-2 flex flex-wrap items-center gap-1.5">
                              {det.matched_signals.map((kw, idx) => (
                                <span
                                  key={`${kw}-${idx}`}
                                  className={`px-2 py-0.5 text-[11px] font-medium rounded-sm border ${
                                    seg.is_flagged
                                      ? "bg-white border-critical/40 text-critical"
                                      : "bg-[#FFFBEB] border-[#FDE68A] text-[#92400E]"
                                  }`}
                                >
                                  {kw}
                                </span>
                              ))}
                              {!seg.is_flagged && (
                                <span className="text-[11px] text-[#92400E]">Keyword highlight only (no alert)</span>
                              )}
                            </div>
                          )}
                          {det && seg.is_flagged && (
                            <p className="mt-1 text-[12px] text-ink-secondary">{det.explanation}</p>
                          )}
                        </div>
                      );
                    })
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
