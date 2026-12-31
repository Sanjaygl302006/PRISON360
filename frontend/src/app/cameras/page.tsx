"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { Camera, Grid, Plus, RefreshCw, ShieldCheck, Square, Video } from "lucide-react";
import { API_BASE, apiFetch, getStoredToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface CameraFeedItem {
  id: string;
  camera_code: string;
  name: string;
  location_area: string;
  stream_type: string;
  stream_uri_redacted: string;
  authorization_ref: string;
  status: string;
  resolution: string;
  fps: number | null;
  retention_days: number;
  is_enabled: boolean;
  last_seen_at: string | null;
}

export default function CamerasPage() {
  const { hasPermission } = useAuth();
  const canManage = hasPermission("prisons:manage");
  const [cameras, setCameras] = useState<CameraFeedItem[]>([]);
  const [gridCols, setGridCols] = useState<1 | 2 | 3>(2);
  const [name, setName] = useState("");
  const [locationArea, setLocationArea] = useState("");
  const [streamType, setStreamType] = useState("TEST_FEED");
  const [authRef, setAuthRef] = useState("");
  const [streamUri, setStreamUri] = useState("");
  const [msg, setMsg] = useState("");

  // Consented Live Video + Voice Recorder
  const videoPreviewRef = useRef<HTMLVideoElement | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const [isRecordingAV, setIsRecordingAV] = useState(false);
  const [avStatus, setAvStatus] = useState("");

  const load = useCallback(() => {
    apiFetch<CameraFeedItem[]>("/cameras").then(setCameras).catch(() => {});
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function registerCamera(e: React.FormEvent) {
    e.preventDefault();
    setMsg("");
    try {
      await apiFetch("/cameras", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          location_area: locationArea.trim(),
          stream_type: streamType,
          authorization_ref: authRef.trim(),
          stream_uri: streamUri.trim(),
        }),
      });
      setName("");
      setLocationArea("");
      setAuthRef("");
      setStreamUri("");
      setMsg("Authorized camera registered.");
      load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed to register camera.");
    }
  }

  async function startLiveVideoVoiceRecording() {
    setAvStatus("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
      mediaStreamRef.current = stream;
      if (videoPreviewRef.current) {
        videoPreviewRef.current.srcObject = stream;
      }
      chunksRef.current = [];
      const mimeType = MediaRecorder.isTypeSupported("video/webm;codecs=vp8,opus")
        ? "video/webm;codecs=vp8,opus"
        : "video/webm";
      const rec = new MediaRecorder(stream, { mimeType });
      rec.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      rec.onstop = async () => {
        const blob = new Blob(chunksRef.current, { type: "video/webm" });
        stream.getTracks().forEach((t) => t.stop());
        if (videoPreviewRef.current) videoPreviewRef.current.srcObject = null;
        setAvStatus("Uploading & analysing recorded video + voice for keywords and visual events…");
        try {
          const form = new FormData();
          form.append("file", new File([blob], `live_av_${Date.now()}.webm`, { type: "video/webm" }));
          form.append("title", `Live Video+Voice Capture ${new Date().toLocaleTimeString()}`);
          form.append("facility_zone", "Authorized Camera Capture");
          form.append("run_asr", "true");
          const token = getStoredToken() || "";
          const resp = await fetch(`${API_BASE}/recordings/upload`, {
            method: "POST",
            headers: token ? { Authorization: `Bearer ${token}` } : undefined,
            body: form,
          });
          if (!resp.ok) throw new Error("Upload failed.");
          const created = await resp.json();
          await apiFetch(`/video/recordings/${created.id}/analyze-video`, { method: "POST" }).catch(() => {});
          await apiFetch("/unified-intelligence/analyze", {
            method: "POST",
            body: JSON.stringify({ recording_id: created.id, window_sec: 5.0 }),
          }).catch(() => {});
          setAvStatus(`Saved & analysed (${created.reference_code}): ${created.detection_count || 0} audio/keyword detection(s). Check Recordings, Video Intelligence, or Unified A/V Intel.`);
        } catch (err) {
          setAvStatus(err instanceof Error ? err.message : "Failed to upload recorded video.");
        }
      };
      mediaRecorderRef.current = rec;
      rec.start(1000);
      setIsRecordingAV(true);
      setAvStatus("Recording live video + voice (consented browser camera & microphone)…");
    } catch (err) {
      setAvStatus(err instanceof Error ? err.message : "Camera/microphone permission denied or unavailable.");
    }
  }

  function stopLiveVideoVoiceRecording() {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    }
    setIsRecordingAV(false);
  }

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-xl font-bold text-ink flex items-center gap-2">
            <Camera className="w-5 h-5 text-[#064E32]" />
            Authorized Camera Management &amp; CCTV Grid
          </h1>
          <p className="text-[13px] text-ink-secondary">
            Manage legally authorized CCTV &amp; test video feeds. Stream credentials are encrypted and never exposed in frontend responses.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Grid className="w-4 h-4 text-ink-secondary" />
          {[1, 2, 3].map((cols) => (
            <button
              key={cols}
              type="button"
              onClick={() => setGridCols(cols as 1 | 2 | 3)}
              className={`px-2.5 py-1 text-xs rounded-sm border ${gridCols === cols ? "bg-[#064E32] text-white border-[#064E32]" : "border-canvas-border"}`}
            >
              {cols * cols} View
            </button>
          ))}
          <button type="button" onClick={load} className="px-2.5 py-1 text-xs border border-canvas-border rounded-sm inline-flex items-center gap-1">
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
      </div>

      {canManage && (
        <form onSubmit={registerCamera} className="bg-canvas-surface border border-canvas-border rounded-sm p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Camera Name" required className="px-3 py-1.5 bg-canvas border border-canvas-border rounded-sm text-xs" />
          <input value={locationArea} onChange={(e) => setLocationArea(e.target.value)} placeholder="Area / Wing" className="px-3 py-1.5 bg-canvas border border-canvas-border rounded-sm text-xs" />
          <select value={streamType} onChange={(e) => setStreamType(e.target.value)} className="px-3 py-1.5 bg-canvas border border-canvas-border rounded-sm text-xs">
            <option value="TEST_FEED">Test Video Feed</option>
            <option value="BROWSER_TEST">Browser Camera Test</option>
            <option value="RTSP">Authorized RTSP</option>
            <option value="WEBRTC">Authorized WebRTC</option>
          </select>
          <input value={authRef} onChange={(e) => setAuthRef(e.target.value)} placeholder="Authorization Ref" required className="px-3 py-1.5 bg-canvas border border-canvas-border rounded-sm text-xs" />
          <input value={streamUri} onChange={(e) => setStreamUri(e.target.value)} placeholder="Stream URI (optional)" className="px-3 py-1.5 bg-canvas border border-canvas-border rounded-sm text-xs" />
          <button type="submit" className="inline-flex items-center justify-center gap-1 px-3 py-1.5 bg-[#064E32] hover:bg-[#138A50] text-white text-xs font-medium rounded-sm">
            <Plus className="w-3.5 h-3.5" /> Register
          </button>
        </form>
      )}

      {msg && <div className="text-xs font-medium text-[#064E32]">{msg}</div>}

      <section className="bg-canvas-surface border border-canvas-border rounded-sm p-4 space-y-3">
        <div className="flex items-center justify-between gap-4 flex-wrap">
          <div>
            <h2 className="text-sm font-semibold text-ink flex items-center gap-2">
              <Video className="w-4 h-4 text-[#064E32]" />
              Consented Live Video + Voice Recording
            </h2>
            <p className="text-[12px] text-ink-secondary">
              Record live video with voice from an authorized camera &amp; microphone, then automatically transcribe speech, detect suspicious keywords, and scan video frames.
            </p>
          </div>
          <div className="flex items-center gap-2">
            {!isRecordingAV ? (
              <button
                type="button"
                onClick={startLiveVideoVoiceRecording}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 bg-[#064E32] hover:bg-[#138A50] text-white text-xs font-medium rounded-sm"
              >
                <Video className="w-3.5 h-3.5" /> Start Video + Voice Recording
              </button>
            ) : (
              <button
                type="button"
                onClick={stopLiveVideoVoiceRecording}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 bg-critical text-white text-xs font-medium rounded-sm"
              >
                <Square className="w-3.5 h-3.5" /> Stop &amp; Analyse
              </button>
            )}
          </div>
        </div>
        <video ref={videoPreviewRef} autoPlay muted playsInline className="w-full max-w-md h-48 bg-[#0B0F0E] rounded-sm object-cover" />
        {avStatus && <div className="text-xs font-medium text-[#064E32]">{avStatus}</div>}
      </section>

      <div className={`grid gap-4 ${gridCols === 1 ? "grid-cols-1" : gridCols === 2 ? "grid-cols-1 md:grid-cols-2" : "grid-cols-1 md:grid-cols-3"}`}>
        {cameras.map((cam) => (
          <div key={cam.id} className="bg-canvas-surface border border-canvas-border rounded-sm p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <div>
                <div className="text-xs font-mono text-[#064E32] font-semibold">{cam.camera_code}</div>
                <div className="text-sm font-semibold text-ink">{cam.name}</div>
              </div>
              <span className="px-2 py-0.5 text-[11px] font-semibold rounded-sm bg-[#F7F9F7] border border-[#138A50]/40 text-[#064E32]">
                {cam.status}
              </span>
            </div>
            <div className="h-32 bg-[#0B0F0E] rounded-sm flex flex-col items-center justify-center text-[11px] text-[#16C784] font-mono p-3 text-center">
              <div>{cam.stream_type} · {cam.resolution || "720p"}</div>
              <div className="text-white/60 mt-1">{cam.location_area || "Authorized Zone"} · Auth: {cam.authorization_ref}</div>
            </div>
            <div className="flex items-center justify-between text-[11px] text-ink-tertiary">
              <span>URI: {cam.stream_uri_redacted || "local-test"}</span>
              <button
                type="button"
                onClick={async () => {
                  await apiFetch(`/cameras/${cam.id}/test-connection`, { method: "POST" });
                  load();
                }}
                className="text-[#064E32] font-medium hover:underline"
              >
                Test Connection
              </button>
            </div>
          </div>
        ))}
      </div>

      <div className="bg-[#FAF6E6] text-[#1D2418] p-4 rounded-sm border border-[#E2DCC5] flex items-start gap-3 text-xs">
        <ShieldCheck className="w-4 h-4 text-[#4A5D3F] shrink-0 mt-0.5" />
        <span>Only explicitly authorized feeds with valid authorization references are displayed. No covert camera activation is permitted.</span>
      </div>
    </div>
  );
}
