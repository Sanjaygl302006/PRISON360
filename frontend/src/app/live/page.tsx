"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  Bell,
  CheckCircle2,
  ExternalLink,
  Mic,
  MicOff,
  Radio,
  Send,
  ShieldCheck,
} from "lucide-react";
import { apiFetch, getStoredToken, WS_BASE } from "@/lib/api";
import { formatDuration } from "@/lib/format";
import { ContextBadge, PriorityBadge, StatusBadge } from "@/components/Badges";
import { EmptyState } from "@/components/EmptyState";
import { PageHeader } from "@/components/ui/Primitives";
import type { AlertItem, AudioSource, Detection, LiveSession, RecordingDetail, TranscriptSegment } from "@/types";

type StreamState = "DISCONNECTED" | "CONNECTING" | "CONNECTED" | "PROCESSING" | "RECONNECTING" | "INTERRUPTED" | "STOPPED" | "WAITING" | "RECEIVING";

interface BrowserSpeechRecognitionEvent {
  resultIndex: number;
  results: {
    length: number;
    [index: number]: {
      isFinal: boolean;
      0: { transcript: string; confidence: number };
    };
  };
}

interface BrowserSpeechRecognition {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: BrowserSpeechRecognitionEvent) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

export default function LiveMonitoringPage() {
  const [sources, setSources] = useState<AudioSource[]>([]);
  const [selectedSourceId, setSelectedSourceId] = useState("");
  const [consentConfirmed, setConsentConfirmed] = useState(false);
  const [speechLang, setSpeechLang] = useState("en-IN");
  const [state, setState] = useState<StreamState>("DISCONNECTED");
  const [statusMessage, setStatusMessage] = useState("No live audio source connected. Confirm authorisation and click Connect Mic.");
  const [session, setSession] = useState<LiveSession | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [audioLevel, setAudioLevel] = useState(0);
  const [chunksSent, setChunksSent] = useState(0);
  const [error, setError] = useState("");
  const [savedRecording, setSavedRecording] = useState<RecordingDetail | null>(null);
  const [savingRecording, setSavingRecording] = useState(false);

  const [speechSupported, setSpeechSupported] = useState(true);
  const [interimText, setInterimText] = useState("");
  const [segments, setSegments] = useState<Array<{ seg: TranscriptSegment; det: Detection }>>([]);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [segmentInput, setSegmentInput] = useState("");

  const wsRef = useRef<WebSocket | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const recordedChunksRef = useRef<Blob[]>([]);
  const streamRef = useRef<MediaStream | null>(null);
  const recognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const isRunningRef = useRef(false);
  const elapsedRef = useRef(0);
  const transcriptLinesRef = useRef<string[]>([]);
  const sessionRef = useRef<LiveSession | null>(null);
  const rafRef = useRef<number | null>(null);
  const timerRef = useRef<NodeJS.Timeout | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);

  useEffect(() => {
    const win = window as unknown as {
      SpeechRecognition?: new () => BrowserSpeechRecognition;
      webkitSpeechRecognition?: new () => BrowserSpeechRecognition;
    };
    setSpeechSupported(Boolean(win.SpeechRecognition || win.webkitSpeechRecognition));

    apiFetch<AudioSource[]>("/admin/sources")
      .then((list) => {
        setSources(list);
        if (list.length > 0) setSelectedSourceId(list[0].id);
      })
      .catch(() => setSources([]));

    return () => {
      isRunningRef.current = false;
      cleanupStreams();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function drawWaveform() {
    const analyser = analyserRef.current;
    const canvas = canvasRef.current;
    if (!analyser || !canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const bufferLength = analyser.frequencyBinCount;
    const dataArray = new Uint8Array(bufferLength);

    const render = () => {
      analyser.getByteTimeDomainData(dataArray);
      let sum = 0;
      for (let i = 0; i < bufferLength; i++) {
        const v = (dataArray[i] - 128) / 128;
        sum += v * v;
      }
      setAudioLevel(Math.min(100, Math.round(Math.sqrt(sum / bufferLength) * 240)));

      ctx.fillStyle = "#FAF6E6";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.lineWidth = 2;
      ctx.strokeStyle = "#3B4A32";
      ctx.beginPath();
      const sliceWidth = canvas.width / bufferLength;
      let x = 0;
      for (let i = 0; i < bufferLength; i++) {
        const y = ((dataArray[i] / 128.0) * canvas.height) / 2;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
        x += sliceWidth;
      }
      ctx.lineTo(canvas.width, canvas.height / 2);
      ctx.stroke();
      rafRef.current = requestAnimationFrame(render);
    };
    rafRef.current = requestAnimationFrame(render);
  }

  function cleanupStreams() {
    if (rafRef.current) cancelAnimationFrame(rafRef.current);
    if (timerRef.current) clearInterval(timerRef.current);
    if (recognitionRef.current) {
      try {
        recognitionRef.current.onend = null;
        recognitionRef.current.stop();
      } catch {
        // ignore
      }
      recognitionRef.current = null;
    }
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      try {
        recorderRef.current.stop();
      } catch {
        // ignore
      }
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    if (wsRef.current) {
      if (wsRef.current.readyState === WebSocket.OPEN) wsRef.current.send("stop");
      wsRef.current.close();
      wsRef.current = null;
    }
    setAudioLevel(0);
    setInterimText("");
  }

  async function analyseAndPersistLine(text: string, liveSessionId: string) {
    const cleaned = text.trim();
    if (!cleaned) return;
    transcriptLinesRef.current.push(cleaned);
    try {
      const res = await apiFetch<{ segment: TranscriptSegment; detection: Detection; alert: AlertItem | null }>(
        `/live/sessions/${liveSessionId}/segment`,
        {
          method: "POST",
          body: JSON.stringify({
            text: cleaned,
            speaker_label: "Speaker 1",
            start_time_sec: Math.max(0, elapsedRef.current - 3),
            end_time_sec: elapsedRef.current,
          }),
        }
      );
      setSegments((prev) => [{ seg: res.segment, det: res.detection }, ...prev]);
      if (res.alert) {
        setAlerts((prev) => [res.alert!, ...prev]);
      }
    } catch {
      // keep session running even if one segment fails
    }
  }

  function startSpeechRecognition(liveSessionId: string) {
    const win = window as unknown as {
      SpeechRecognition?: new () => BrowserSpeechRecognition;
      webkitSpeechRecognition?: new () => BrowserSpeechRecognition;
    };
    const SpeechRec = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!SpeechRec) return;

    const rec = new SpeechRec();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = speechLang;

    rec.onresult = (event: BrowserSpeechRecognitionEvent) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const res = event.results[i];
        const txt = res[0]?.transcript || "";
        if (res.isFinal) {
          setInterimText("");
          analyseAndPersistLine(txt, liveSessionId);
        } else {
          interim += txt;
        }
      }
      if (interim) setInterimText(interim);
    };

    rec.onerror = (ev) => {
      if (ev.error === "no-speech" || ev.error === "aborted") return;
      setStatusMessage(`Speech recognition notice: ${ev.error}`);
    };

    rec.onend = () => {
      if (isRunningRef.current) {
        try {
          rec.start();
        } catch {
          // ignore rapid restart
        }
      }
    };

    try {
      rec.start();
      recognitionRef.current = rec;
    } catch {
      // ignore if already started
    }
  }

  async function startMonitoring() {
    setError("");
    setSavedRecording(null);
    if (!consentConfirmed) {
      setError("Confirm authorised/consented capture before connecting.");
      return;
    }
    setState("CONNECTING");
    setStatusMessage("Connecting to authorised session and requesting microphone access…");
    setSegments([]);
    setAlerts([]);
    setElapsed(0);
    elapsedRef.current = 0;
    transcriptLinesRef.current = [];
    recordedChunksRef.current = [];
    setChunksSent(0);

    try {
      const liveSession = await apiFetch<LiveSession>("/live/sessions", {
        method: "POST",
        body: JSON.stringify({
          source_id: selectedSourceId || null,
          consent_confirmed: true,
          notes: `Authorised browser microphone session (${speechLang}).`,
        }),
      });
      setSession(liveSession);
      sessionRef.current = liveSession;

      const mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = mediaStream;
      isRunningRef.current = true;

      const audioCtx = new AudioContext();
      audioCtxRef.current = audioCtx;
      const sourceNode = audioCtx.createMediaStreamSource(mediaStream);
      const analyser = audioCtx.createAnalyser();
      analyser.fftSize = 1024;
      sourceNode.connect(analyser);
      analyserRef.current = analyser;
      drawWaveform();

      // Start real-time browser Speech Recognition (EN / KN / HI)
      if (speechSupported) {
        startSpeechRecognition(liveSession.id);
      }

      const token = getStoredToken() || "";
      const ws = new WebSocket(`${WS_BASE}/ws/live/${liveSession.id}?token=${encodeURIComponent(token)}`);
      wsRef.current = ws;

      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus") ? "audio/webm;codecs=opus" : "audio/webm";
      const recorder = new MediaRecorder(mediaStream, { mimeType });
      recorderRef.current = recorder;
      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) {
          recordedChunksRef.current.push(ev.data);
          if (ws.readyState === WebSocket.OPEN) {
            ev.data.arrayBuffer().then((buf) => {
              ws.send(buf);
              setChunksSent((c) => c + 1);
            });
          }
        }
      };
      recorder.start(1500);

      timerRef.current = setInterval(() => {
        elapsedRef.current += 1;
        setElapsed(elapsedRef.current);
      }, 1000);

      ws.onopen = () => {
        setState("CONNECTED");
        setStatusMessage(
          speechSupported
            ? `Listening live (${speechLang}). Speech-to-text & contextual detection active.`
            : "Streaming audio. Use Chrome/Edge for built-in live speech-to-text."
        );
      };
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          if (msg.status === "RECEIVING") {
            setState("RECEIVING");
          }
        } catch {
          // ignore
        }
      };
      ws.onerror = () => {
        setState("INTERRUPTED");
        setStatusMessage("WebSocket interrupted — browser speech recognition continues if active.");
      };
    } catch (err) {
      isRunningRef.current = false;
      cleanupStreams();
      setState("DISCONNECTED");
      setError(err instanceof Error ? err.message : "Could not connect microphone.");
      setStatusMessage("Disconnected.");
    }
  }

  async function saveCapturedRecording(liveSession: LiveSession, blob: Blob, transcriptLines: string[]) {
    if (blob.size < 100) return;
    setSavingRecording(true);
    try {
      const form = new FormData();
      const file = new File([blob], `${liveSession.session_code}.webm`, { type: blob.type || "audio/webm" });
      form.append("file", file);
      form.append("title", `Live Session ${liveSession.session_code}`);
      form.append("facility_zone", "Live Monitoring");
      form.append("consent_status", "CONSENTED_LIVE_CAPTURE");
      form.append("run_asr", "false");
      if (transcriptLines.length > 0) {
        form.append("manual_transcript", transcriptLines.join("\n"));
      }
      const created = await apiFetch<RecordingDetail>("/recordings/upload", {
        method: "POST",
        body: form,
      });
      setSavedRecording(created);
    } catch {
      // ignore upload error on unmount
    } finally {
      setSavingRecording(false);
    }
  }

  async function stopMonitoring() {
    isRunningRef.current = false;
    const activeSession = sessionRef.current;
    const lines = [...transcriptLinesRef.current];

    // Capture recorder stop promise so we get the final audio chunk!
    const recorder = recorderRef.current;
    let finalBlob: Blob | null = null;
    if (recorder && recorder.state !== "inactive") {
      finalBlob = await new Promise<Blob>((resolve) => {
        recorder.onstop = () => {
          resolve(new Blob(recordedChunksRef.current, { type: recorder.mimeType || "audio/webm" }));
        };
        recorder.stop();
      });
    } else if (recordedChunksRef.current.length > 0) {
      finalBlob = new Blob(recordedChunksRef.current, { type: "audio/webm" });
    }

    cleanupStreams();
    setState("STOPPED");

    if (activeSession) {
      await apiFetch(`/live/sessions/${activeSession.id}/stop`, { method: "POST" }).catch(() => {});
      if (finalBlob) {
        setStatusMessage("Saving audio recording and transcript to Recorded Audio vault…");
        await saveCapturedRecording(activeSession, finalBlob, lines);
      }
    }
    setStatusMessage("Monitoring stopped. Your recording and transcript are saved in Recorded Audio.");
  }

  async function submitLiveSegment(e: React.FormEvent) {
    e.preventDefault();
    if (!segmentInput.trim() || !session) return;
    await analyseAndPersistLine(segmentInput.trim(), session.id);
    setSegmentInput("");
  }

  const isRunning = ["WAITING", "CONNECTING", "CONNECTED", "RECEIVING", "PROCESSING"].includes(state);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Live Monitoring"
        description="Speak into your microphone for live speech-to-text, contextual flagging, and automatic recording save."
        actions={
          <div className="flex items-center gap-2.5">
            <StatusBadge status={state} />
            <span className="font-mono text-[13px] px-2.5 py-1 bg-canvas-subtle border border-canvas-border rounded-sm text-amberx tabular-nums">
              {formatDuration(elapsed)}
            </span>
            {!isRunning ? (
              <button
                onClick={startMonitoring}
                className="inline-flex items-center gap-2 px-4 py-2 bg-[#3B4A32] hover:bg-[#2D3926] text-white text-[13px] font-semibold rounded-sm"
              >
                <Mic className="w-4 h-4" /> Connect Mic
              </button>
            ) : (
              <button
                onClick={stopMonitoring}
                className="inline-flex items-center gap-2 px-4 py-2 bg-critical hover:bg-[#b54242] text-white text-[13px] font-semibold rounded-sm"
              >
                <MicOff className="w-4 h-4" /> Stop &amp; Save
              </button>
            )}
          </div>
        }
      />

      {error && (
        <div className="p-3 bg-critical-soft border border-critical/35 rounded-sm text-sm text-critical-dark flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" /> {error}
        </div>
      )}

      {savingRecording && (
        <div className="p-3 bg-amberx-soft border border-amberx/40 rounded-sm text-sm text-amberx-dark">
          Saving recording and transcript to Recorded Audio…
        </div>
      )}

      {savedRecording && (
        <div className="p-3.5 bg-success-soft border border-success/40 rounded-sm text-[13px] text-success-dark flex items-center justify-between gap-3 flex-wrap">
          <span className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            Saved to Recorded Audio as <strong className="font-mono">{savedRecording.reference_code}</strong> ({savedRecording.detection_count} flag{savedRecording.detection_count !== 1 ? "s" : ""})
          </span>
          <Link
            href={`/recordings?id=${savedRecording.id}`}
            className="inline-flex items-center gap-1.5 font-semibold underline hover:text-white"
          >
            Open Recording <ExternalLink className="w-3.5 h-3.5" />
          </Link>
        </div>
      )}

      {/* Signature 3-Panel Monitoring Layout */}
      <div className="grid lg:grid-cols-12 gap-5 items-stretch">
        {/* LEFT PANEL */}
        <section className="lg:col-span-3 bg-canvas-surface border border-canvas-border rounded-sm flex flex-col">
          <div className="px-4 py-3 border-b border-canvas-border text-[12px] font-semibold uppercase tracking-wider text-ink-secondary">
            Audio Sources
          </div>
          <div className="p-4 space-y-4 flex-1">
            <div>
              <label className="block text-[11px] uppercase tracking-wider text-ink-tertiary mb-1.5">
                Recognition Language
              </label>
              <select
                value={speechLang}
                onChange={(e) => setSpeechLang(e.target.value)}
                disabled={isRunning}
                className="w-full px-2.5 py-2 bg-canvas-subtle border border-canvas-border rounded-sm text-[12.5px]"
              >
                <option value="en-IN">English (India)</option>
                <option value="kn-IN">Kannada (ಕನ್ನಡ)</option>
                <option value="hi-IN">Hindi (हिन्दी)</option>
              </select>
            </div>

            {sources.length > 0 && (
              <div className="space-y-1.5">
                {sources.map((s) => (
                  <button
                    key={s.id}
                    disabled={isRunning}
                    onClick={() => setSelectedSourceId(s.id)}
                    className={`w-full text-left p-2.5 rounded-sm border transition-colors ${
                      selectedSourceId === s.id
                        ? "border-amberx bg-amberx-soft/40"
                        : "border-canvas-border bg-canvas-subtle/50 hover:border-ink-tertiary"
                    }`}
                  >
                    <div className="text-[12.5px] font-medium text-ink truncate">{s.name}</div>
                    <div className="text-[11px] font-mono text-ink-secondary mt-0.5 truncate">{s.code}</div>
                  </button>
                ))}
              </div>
            )}

            <label className="flex items-start gap-2 pt-3 border-t border-canvas-border text-[12px] text-ink-secondary cursor-pointer">
              <input
                type="checkbox"
                checked={consentConfirmed}
                onChange={(e) => setConsentConfirmed(e.target.checked)}
                disabled={isRunning}
                className="mt-0.5"
              />
              <span>Confirm this stream is legally authorised or consented.</span>
            </label>

            {session && (
              <div className="pt-3 border-t border-canvas-border text-[11.5px] font-mono text-ink-secondary space-y-1">
                <div>Session: <span className="text-ink">{session.session_code}</span></div>
                <div>Chunks: <span className="text-ink tabular-nums">{chunksSent}</span></div>
              </div>
            )}
          </div>
        </section>

        {/* CENTRE PANEL: Waveform + Live Transcript */}
        <section className="lg:col-span-6 bg-canvas-surface border border-canvas-border rounded-sm flex flex-col">
          <div className="p-4 border-b border-canvas-border space-y-3">
            <canvas ref={canvasRef} width={540} height={80} className="w-full h-[80px] bg-[#FAF6E6] border border-canvas-border rounded-sm" />
            <div className="flex items-center justify-between gap-3 text-[11.5px] text-ink-secondary">
              <span className="flex items-center gap-1.5 truncate">
                <Radio className={`w-3.5 h-3.5 shrink-0 ${isRunning ? "text-success" : "text-ink-tertiary"}`} />
                <span className="truncate">{statusMessage}</span>
              </span>
              <span className="tabular-nums shrink-0 font-mono">LVL {audioLevel}%</span>
            </div>
          </div>

          {session && (
            <form onSubmit={submitLiveSegment} className="p-3 border-b border-canvas-border bg-canvas-subtle/60 flex gap-2">
              <input
                value={segmentInput}
                onChange={(e) => setSegmentInput(e.target.value)}
                placeholder="Or type a spoken line to test contextual detection…"
                className="flex-1 px-3 py-1.5 bg-canvas-surface border border-canvas-border rounded-sm text-[13px]"
              />
              <button type="submit" className="px-3 py-1.5 bg-amberx text-[#0F1115] text-[12px] font-semibold rounded-sm inline-flex items-center gap-1.5">
                <Send className="w-3.5 h-3.5" /> Analyse
              </button>
            </form>
          )}

          <div className="flex-1 divide-y divide-canvas-border min-h-[280px] max-h-[520px] overflow-y-auto">
            {interimText && (
              <div className="p-4 bg-amberx-soft/30 border-l-2 border-l-amberx text-[13.5px] italic text-ink-secondary">
                {interimText}…
              </div>
            )}
            {segments.length === 0 && !interimText ? (
              <EmptyState
                icon={ShieldCheck}
                title={isRunning ? "Listening — speak into your microphone" : "No live transcript active"}
                description={
                  speechSupported
                    ? "Check consent, click Connect Mic, and speak. Finalized sentences are analysed live and saved to Recorded Audio when you click Stop & Save."
                    : "Your browser does not support built-in Speech Recognition. Open in Chrome or Edge for live speech-to-text."
                }
              />
            ) : (
              segments.map(({ seg, det }) => (
                <div key={seg.id} className={`p-4 ${seg.is_flagged ? "bg-critical-soft/40 border-l-2 border-l-critical" : ""}`}>
                  <div className="flex items-center justify-between gap-2 text-[11.5px] text-ink-secondary">
                    <div className="flex items-center gap-2">
                      <span className="font-mono">{formatDuration(seg.start_time_sec)}</span>
                      <span className="font-medium text-ink">{seg.speaker_label}</span>
                      <span>{seg.language_label}</span>
                    </div>
                    <ContextBadge context={det.context_classification} />
                  </div>
                  <p className="mt-1.5 text-[13.5px] text-ink">{seg.text}</p>
                  {det.category_code !== "ROUTINE" && (
                    <p className="mt-1 text-[11.5px] text-ink-secondary">{det.explanation}</p>
                  )}
                </div>
              ))
            )}
          </div>
        </section>

        {/* RIGHT PANEL: AI Review Suggestions */}
        <section className="lg:col-span-3 bg-canvas-surface border border-canvas-border rounded-sm flex flex-col">
          <div className="px-4 py-3 border-b border-canvas-border text-[12px] font-semibold uppercase tracking-wider text-ink-secondary flex items-center gap-2">
            <Bell className="w-3.5 h-3.5 text-amberx" /> AI Review Flags ({alerts.length})
          </div>
          <div className="flex-1 divide-y divide-canvas-border min-h-[280px] max-h-[520px] overflow-y-auto">
            {alerts.length === 0 ? (
              <EmptyState
                icon={Bell}
                title="No suggestions"
                description="Preliminary review flags appear here immediately as flagged speech is detected."
              />
            ) : (
              alerts.map((a) => (
                <div key={a.id} className="p-4 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <PriorityBadge priority={a.priority} />
                    <span className="font-mono text-[10.5px] text-ink-tertiary">{formatDuration(a.timestamp_sec)}</span>
                  </div>
                  <div className="text-[12.5px] font-medium text-ink">{a.summary}</div>
                  <p className="text-[11.5px] text-ink-secondary line-clamp-2">“{a.excerpt}”</p>
                  <Link href="/alerts" className="inline-block text-[11.5px] text-amberx hover:underline pt-1">
                    Review in Alerts →
                  </Link>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
