"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw, Search, ShieldCheck, Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, formatDuration } from "@/lib/format";
import { ContextBadge, PriorityBadge } from "@/components/Badges";
import type { SemanticSearchResponse, SemanticSearchStatus } from "@/types";

interface EvalResponse {
  input_text: string;
  language: { code: string; label: string; confidence: number; script_breakdown: Record<string, number> };
  classification: {
    category_code: string;
    category_name: string;
    priority: string;
    context_classification: string;
    confidence: number | null;
    explanation: string;
    matched_signals: string[];
    should_alert: boolean;
    should_create_incident: boolean;
    model_name: string;
    config_version: number;
  };
}

export default function IntelligencePage() {
  const [status, setStatus] = useState<{
    asr: Record<string, unknown>;
    diarization?: { provider: string; neural_diarization_available: boolean; note: string };
    classifier: {
      provider: string;
      model_name: string;
      auxiliary_ml_model?: { model_id: string; available: boolean; scope: string; format: string };
      capabilities: string[];
      note: string;
    };
  } | null>(null);
  const { hasPermission } = useAuth();
  const canUpload = hasPermission("recordings:upload");
  const canManageRules = hasPermission("rules:manage");
  const [text, setText] = useState("");
  const [result, setResult] = useState<EvalResponse | null>(null);
  const [loading, setLoading] = useState(false);

  // Custom YAML Keywords & Gemini Status
  const [kwItems, setKwItems] = useState<Array<{ id: string; category: string; mapped_category_code: string; priority: string; enabled: boolean; keyword: string }>>([]);
  const [kwVersions, setKwVersions] = useState<Array<{ version_number: number; notes: string; created_at: string | null }>>([]);
  const [newKwCat, setNewKwCat] = useState("HIGH_PRIORITY");
  const [newKwText, setNewKwText] = useState("");
  const [kwMsg, setKwMsg] = useState("");
  const [geminiStatus, setGeminiStatus] = useState<{ enabled: boolean; configured: boolean; model: string; daily_used: number; daily_limit: number } | null>(null);

  // Semantic Search state
  const [searchStatus, setSearchStatus] = useState<SemanticSearchStatus | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchMode, setSearchMode] = useState<"hybrid" | "semantic" | "keyword">("hybrid");
  const [searchLang, setSearchLang] = useState("");
  const [searchCategory, setSearchCategory] = useState("");
  const [searchRecordingId, setSearchRecordingId] = useState("");
  const [searchDateFrom, setSearchDateFrom] = useState("");
  const [searchDateTo, setSearchDateTo] = useState("");
  const [searching, setSearching] = useState(false);
  const [reindexing, setReindexing] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [searchResponse, setSearchResponse] = useState<SemanticSearchResponse | null>(null);

  const loadSearchStatus = useCallback(() => {
    apiFetch<SemanticSearchStatus>("/search/status").then(setSearchStatus).catch(() => {});
  }, []);

  const loadKeywordsAndGemini = useCallback(() => {
    apiFetch<{ items: typeof kwItems; versions: typeof kwVersions }>("/intelligence/keywords")
      .then((d) => {
        setKwItems(d.items || []);
        setKwVersions(d.versions || []);
      })
      .catch(() => {});
    apiFetch<typeof geminiStatus>("/intelligence/gemini-status")
      .then(setGeminiStatus)
      .catch(() => {});
  }, []);

  useEffect(() => {
    apiFetch<typeof status>("/intelligence/status").then(setStatus).catch(() => {});
    loadSearchStatus();
    loadKeywordsAndGemini();
  }, [loadSearchStatus, loadKeywordsAndGemini]);

  async function runSearch(e?: React.FormEvent) {
    if (e) e.preventDefault();
    const q = searchQuery.trim();
    if (!q) return;
    setSearching(true);
    setSearchError("");
    try {
      const res = await apiFetch<SemanticSearchResponse>("/search/semantic", {
        method: "POST",
        body: JSON.stringify({
          query: q,
          mode: searchMode,
          language_filter: searchLang || null,
          detection_category: searchCategory || null,
          recording_id: searchRecordingId.trim() || null,
          date_from: searchDateFrom ? new Date(searchDateFrom).toISOString() : null,
          date_to: searchDateTo ? new Date(`${searchDateTo}T23:59:59`).toISOString() : null,
          limit: 25,
        }),
      });
      setSearchResponse(res);
    } catch (err) {
      setSearchResponse(null);
      setSearchError(err instanceof Error ? err.message : "Semantic search failed.");
    } finally {
      setSearching(false);
    }
  }

  async function triggerReindex() {
    setReindexing(true);
    setSearchError("");
    try {
      await apiFetch("/search/reindex", { method: "POST", body: JSON.stringify({ reindex: false }) });
      loadSearchStatus();
    } catch (err) {
      setSearchError(err instanceof Error ? err.message : "Indexing failed.");
    } finally {
      setReindexing(false);
    }
  }

  async function evaluate(inputText?: string) {
    const t = (inputText ?? text).trim();
    if (!t) return;
    setLoading(true);
    try {
      const res = await apiFetch<EvalResponse>("/intelligence/evaluate-text", {
        method: "POST",
        body: JSON.stringify({ text: t }),
      });
      setResult(res);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="border-b border-canvas-border pb-4">
        <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-secondary">
          Module 3 · Multilingual Speech &amp; Contextual Detection
        </div>
        <h1 className="text-2xl font-semibold tracking-tight text-ink mt-1">
          AI Conversation Intelligence
        </h1>
      </div>

      {/* Engine Status Cards */}
      <div className="grid md:grid-cols-3 gap-5">
        <div className="bg-white border border-canvas-border rounded-sm p-5">
          <div className="text-[11px] uppercase tracking-wider font-semibold text-ink-secondary">
            Speech Recognition Adapter (ASR)
          </div>
          <div className="text-lg font-semibold text-ink mt-1">
            {String(status?.asr?.provider || "Loading…")} ({String(status?.asr?.model_size || "auto")})
          </div>
          <p className="text-[12.5px] text-ink-secondary mt-2 leading-relaxed">
            {String(status?.asr?.note || "")}
          </p>
          {Boolean(status?.asr?.privacy_notice) && (
            <p className="text-[11px] text-[#7A5218] bg-[#FDF6E9] border border-[#D49A45]/35 rounded-sm p-2 mt-2">
              {String(status?.asr?.privacy_notice)}
            </p>
          )}
          {Boolean(status?.asr?.multilingual_strategy) && (
            <p className="text-[11.5px] text-[#36462E] bg-[#FAF6E6] border border-canvas-border rounded-sm p-2 mt-2">
              {String(status?.asr?.multilingual_strategy)}
            </p>
          )}
        </div>
        <div className="bg-white border border-canvas-border rounded-sm p-5">
          <div className="text-[11px] uppercase tracking-wider font-semibold text-ink-secondary">
            Contextual Classification Engine
          </div>
          <div className="text-lg font-semibold text-ink mt-1">
            {status?.classifier?.model_name || "contextual-rules-v1"}
          </div>
          <p className="text-[12.5px] text-ink-secondary mt-2 leading-relaxed">
            {status?.classifier?.note}
          </p>
          {status?.classifier?.auxiliary_ml_model && (
            <div className="text-[11.5px] text-[#36462E] bg-[#FAF6E6] border border-canvas-border rounded-sm p-2 mt-2">
              <strong>Aux ML:</strong> {status.classifier.auxiliary_ml_model.model_id} (
              {status.classifier.auxiliary_ml_model.available ? "Loaded" : "Unavailable"}) — {status.classifier.auxiliary_ml_model.scope}
            </div>
          )}
        </div>
        <div className="bg-white border border-canvas-border rounded-sm p-5">
          <div className="text-[11px] uppercase tracking-wider font-semibold text-ink-secondary">
            Speaker Handling / Diarization
          </div>
          <div className="text-lg font-semibold text-ink mt-1">
            {status?.diarization?.provider || "Loading…"}
          </div>
          <p className="text-[12.5px] text-ink-secondary mt-2 leading-relaxed">
            {status?.diarization?.note || "Neural diarization (pyannote.audio) is not installed."}
          </p>
        </div>
      </div>

      {/* Interactive Contextual Evaluation Sandbox */}
      <section className="bg-white border border-canvas-border rounded-sm p-6">
        <div className="flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-amberx" />
          <h2 className="text-[15px] font-semibold text-ink">
            Contextual Analysis Sandbox (Non-Persistent)
          </h2>
        </div>
        <p className="text-[12.5px] text-ink-secondary mt-1">
          Enter any text statement in English, ಕನ್ನಡ, हिन्दी, or mixed language to evaluate how the active contextual classifier responds. Results are not persisted.
        </p>

        <div className="mt-4 flex flex-col sm:flex-row gap-3">
          <textarea
            id="intelligence-sandbox-text"
            name="sandboxText"
            aria-label="Statement to evaluate"
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={2}
            className="flex-1 px-3.5 py-2.5 bg-canvas border border-canvas-border rounded-sm text-sm focus:outline-none focus:border-obsidian"
            placeholder="Enter a statement in English, ಕನ್ನಡ, हिन्दी, or mixed language…"
          />
          <button
            type="button"
            disabled={loading}
            onClick={() => evaluate()}
            className="px-5 py-2.5 bg-obsidian hover:bg-obsidian-soft text-white text-sm font-medium rounded-sm shrink-0"
          >
            {loading ? "Analysing…" : "Evaluate Context"}
          </button>
        </div>

        {result && (
          <div className="mt-5 p-4 bg-canvas border border-canvas-border rounded-sm grid md:grid-cols-12 gap-4">
            <div className="md:col-span-4 space-y-2 border-b md:border-b-0 md:border-r border-canvas-border pb-3 md:pb-0 md:pr-4">
              <div className="text-[11px] uppercase tracking-wider text-ink-secondary font-semibold">
                Detected Language
              </div>
              <div className="text-[15px] font-semibold text-ink">{result.language.label}</div>
              <div className="text-[11.5px] text-ink-secondary font-mono">
                code: {result.language.code} · confidence: {Math.round(result.language.confidence * 100)}%
              </div>
            </div>
            <div className="md:col-span-8 space-y-2">
              <div className="flex items-center gap-2 flex-wrap">
                <PriorityBadge priority={result.classification.priority} />
                <ContextBadge context={result.classification.context_classification} />
                <span className="text-[12px] font-mono text-ink-secondary">
                  v{result.classification.config_version} · {result.classification.model_name}
                </span>
              </div>
              <div className="text-[15px] font-semibold text-ink">
                {result.classification.category_name}
              </div>
              <p className="text-[13px] text-ink-secondary leading-relaxed">
                {result.classification.explanation}
              </p>
              <div className="pt-1 flex flex-wrap gap-3 text-[12px]">
                <span className={result.classification.should_alert ? "text-critical-dark font-semibold" : "text-success-dark font-medium"}>
                  Alert Trigger: {result.classification.should_alert ? "YES (Preliminary)" : "Suppressed"}
                </span>
                <span className="text-ink-secondary">
                  Auto-Incident: {result.classification.should_create_incident ? "YES (Pending Review)" : "NO"}
                </span>
                {result.classification.confidence != null && (
                  <span className="text-ink-secondary">
                    Model Score: {Math.round(result.classification.confidence * 100)}%
                  </span>
                )}
              </div>
            </div>
          </div>
        )}
      </section>

      {/* Semantic & Hybrid Intelligence Search */}
      <section className="bg-white border border-canvas-border rounded-sm p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-ink flex items-center gap-2">
              <Search className="w-4 h-4 text-[#064E32]" /> Semantic &amp; Multilingual Intelligence Search
            </h2>
            <p className="text-[12.5px] text-ink-secondary mt-0.5">
              Retrieve relevant transcript passages across Kannada, Hindi, Tamil, Telugu, Malayalam, and English. Relevance scores are investigative aids only, not threat probabilities.
            </p>
          </div>
          {searchStatus && (
            <div className="flex items-center gap-2 flex-wrap text-[11.5px]">
              <span className="px-2.5 py-1 bg-[#F7F9F7] border border-canvas-border rounded-sm font-mono text-[#064E32]">
                Indexed: {searchStatus.indexed_segments}/{searchStatus.total_segments} · {searchStatus.embedding_model}
              </span>
              {canUpload && (
                <button
                  type="button"
                  disabled={reindexing || !searchStatus.semantic_search_enabled}
                  onClick={triggerReindex}
                  className="inline-flex items-center gap-1.5 px-3 py-1 bg-[#064E32] hover:bg-[#138A50] text-white font-medium rounded-sm disabled:opacity-40"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${reindexing ? "animate-spin" : ""}`} />
                  {reindexing ? "Indexing…" : "Index Segments"}
                </button>
              )}
            </div>
          )}
        </div>

        {searchStatus && !searchStatus.semantic_search_enabled && (
          <div className="p-3 bg-[#FFFBEB] border border-[#FDE68A] rounded-sm text-[12.5px] text-[#92400E]">
            Semantic search is currently disabled by server configuration (`SEMANTIC_SEARCH_ENABLED=false`).
          </div>
        )}

        <form onSubmit={runSearch} className="space-y-3">
          <div className="flex flex-col sm:flex-row gap-2">
            <input
              id="semantic-search-query"
              name="semanticQuery"
              aria-label="Semantic search query"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search by meaning or phrase (e.g. escape plan, smuggle phone, ಜೈಲಿನಿಂದ ತಪ್ಪಿಸಿಕೊಳ್ಳಲು)…"
              className="flex-1 px-3 py-2 bg-canvas border border-canvas-border rounded-sm text-sm focus:outline-none focus:border-[#064E32]"
            />
            <select
              id="semantic-search-mode"
              name="searchMode"
              aria-label="Search mode"
              value={searchMode}
              onChange={(e) => setSearchMode(e.target.value as "hybrid" | "semantic" | "keyword")}
              className="px-3 py-2 bg-canvas border border-canvas-border rounded-sm text-sm"
            >
              <option value="hybrid">Hybrid (Semantic + Keyword)</option>
              <option value="semantic">Semantic Only</option>
              <option value="keyword">Keyword Only</option>
            </select>
            <button
              type="submit"
              disabled={searching || !searchQuery.trim()}
              className="px-4 py-2 bg-[#064E32] hover:bg-[#138A50] text-white text-sm font-medium rounded-sm disabled:opacity-40"
            >
              {searching ? "Searching…" : "Search"}
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5 text-[12.5px]">
            <select
              id="semantic-lang-filter"
              name="searchLang"
              aria-label="Filter by language"
              value={searchLang}
              onChange={(e) => setSearchLang(e.target.value)}
              className="px-2.5 py-1.5 bg-canvas border border-canvas-border rounded-sm"
            >
              <option value="">All Languages</option>
              <option value="en">English</option>
              <option value="kn">Kannada (ಕನ್ನಡ)</option>
              <option value="hi">Hindi (हिन्दी)</option>
              <option value="ta">Tamil (தமிழ்)</option>
              <option value="te">Telugu (తెలుగు)</option>
              <option value="ml">Malayalam (മലയാളം)</option>
            </select>
            <select
              id="semantic-category-filter"
              name="searchCategory"
              aria-label="Filter by detection category"
              value={searchCategory}
              onChange={(e) => setSearchCategory(e.target.value)}
              className="px-2.5 py-1.5 bg-canvas border border-canvas-border rounded-sm"
            >
              <option value="">All Categories</option>
              <option value="THREAT">Threat</option>
              <option value="ESCAPE">Escape</option>
              <option value="VIOLENCE">Violence</option>
              <option value="PROHIBITED_ACTIVITY">Prohibited Activity</option>
              <option value="BRIBERY">Bribery</option>
              <option value="EMERGENCY_DISTRESS">Emergency Distress</option>
            </select>
            <input
              id="semantic-recording-id"
              name="searchRecordingId"
              aria-label="Recording ID filter"
              value={searchRecordingId}
              onChange={(e) => setSearchRecordingId(e.target.value)}
              placeholder="Recording ID (optional)"
              className="px-2.5 py-1.5 bg-canvas border border-canvas-border rounded-sm"
            />
            <input
              id="semantic-date-from"
              name="searchDateFrom"
              aria-label="Date from"
              type="date"
              value={searchDateFrom}
              onChange={(e) => setSearchDateFrom(e.target.value)}
              className="px-2.5 py-1.5 bg-canvas border border-canvas-border rounded-sm"
            />
            <input
              id="semantic-date-to"
              name="searchDateTo"
              aria-label="Date to"
              type="date"
              value={searchDateTo}
              onChange={(e) => setSearchDateTo(e.target.value)}
              className="px-2.5 py-1.5 bg-canvas border border-canvas-border rounded-sm"
            />
          </div>
        </form>

        {searchError && (
          <div className="p-3 bg-critical-soft border border-critical/35 rounded-sm text-[12.5px] text-critical-dark">
            {searchError}
          </div>
        )}

        {searchResponse && (
          <div className="space-y-3 pt-2 border-t border-canvas-border">
            <div className="flex items-center justify-between flex-wrap gap-2 text-[12px] text-ink-secondary">
              <span>
                Showing <strong>{searchResponse.results.length}</strong> of <strong>{searchResponse.total}</strong> matches ({searchResponse.mode} · {searchResponse.model_name})
              </span>
              {searchResponse.indexed_count === 0 && searchMode !== "keyword" && (
                <span className="text-[#92400E]">No indexed embeddings yet — click &ldquo;Index Segments&rdquo; to index transcripts.</span>
              )}
            </div>

            {searchResponse.results.length === 0 ? (
              <div className="p-6 text-center text-[13px] text-ink-tertiary bg-canvas-subtle border border-canvas-border rounded-sm">
                No matching transcript passages found for the selected query and filters.
              </div>
            ) : (
              <div className="space-y-2.5">
                {searchResponse.results.map((item) => (
                  <div key={item.result_id} className="p-4 bg-[#F7F9F7] border border-canvas-border rounded-sm space-y-2">
                    <div className="flex items-center justify-between gap-2 flex-wrap text-[11.5px]">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="px-2 py-0.5 bg-white border border-[#138A50]/35 text-[#064E32] font-medium rounded-sm">
                          {item.language_label}
                        </span>
                        <span className="font-mono text-ink-secondary">
                          {item.speaker_label} · {formatDuration(item.start_time_sec)}–{formatDuration(item.end_time_sec)}
                        </span>
                        {item.detection_category_name && (
                          <span className="px-2 py-0.5 bg-[#FAF6E6] border border-[#E2DCC5] text-[#36462E] rounded-sm font-medium">
                            {item.detection_category_name}
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-3 font-mono text-[11px] text-ink-secondary">
                        <span>Semantic: {Math.round(item.similarity_score * 100)}%</span>
                        <span>Keyword: {Math.round(item.keyword_score * 100)}%</span>
                        <span className="font-semibold text-[#064E32]">Combined: {Math.round(item.combined_score * 100)}%</span>
                      </div>
                    </div>
                    <p className="text-[13.5px] text-ink leading-relaxed">“{item.excerpt}”</p>
                    <div className="flex items-center justify-between gap-2 flex-wrap text-[11.5px] text-ink-tertiary">
                      <span>
                        {item.recording_reference ? `Recording ${item.recording_reference}` : "Live Session"} · {formatDateTime(item.created_at)} · {item.search_model_version}
                      </span>
                      <div className="flex items-center gap-3 font-medium">
                        {item.recording_id && (
                          <Link href={`/recordings?id=${item.recording_id}`} className="text-[#064E32] hover:underline">
                            Open Recording →
                          </Link>
                        )}
                        <Link href="/transcripts" className="text-[#064E32] hover:underline">
                          Transcript Explorer →
                        </Link>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

      {/* Custom Detection Keywords & Gemini Status */}
      <section className="bg-canvas-surface border border-canvas-border rounded-sm p-5 shadow-panel space-y-4">
        <div className="flex items-start justify-between gap-4 flex-wrap">
          <div>
            <h2 className="text-sm font-semibold text-ink">Custom Detection Keywords (YAML) &amp; Second-Stage AI</h2>
            <p className="text-[12.5px] text-ink-secondary">
              Configurable multilingual keyword categories with rule version history. Gemini second-stage context analysis is optional and disabled by default.
            </p>
          </div>
          {geminiStatus && (
            <div className="px-3 py-1.5 rounded-sm border border-canvas-border bg-[#F7F9F7] text-[12px]">
              Gemini Analyzer:{" "}
              <span className={geminiStatus.enabled ? "font-semibold text-[#064E32]" : "font-semibold text-ink-secondary"}>
                {geminiStatus.enabled ? `Enabled (${geminiStatus.model})` : "Disabled (Local Rules Active)"}
              </span>
              {geminiStatus.enabled && (
                <span className="ml-2 text-ink-tertiary">
                  · {geminiStatus.daily_used}/{geminiStatus.daily_limit} today
                </span>
              )}
            </div>
          )}
        </div>

        {canManageRules && (
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (!newKwText.trim()) return;
              setKwMsg("");
              try {
                await apiFetch("/intelligence/keywords", {
                  method: "POST",
                  body: JSON.stringify({ category: newKwCat, keyword: newKwText.trim() }),
                });
                setNewKwText("");
                setKwMsg("Custom keyword added and version recorded.");
                loadKeywordsAndGemini();
              } catch (err) {
                setKwMsg(err instanceof Error ? err.message : "Could not add keyword.");
              }
            }}
            className="flex flex-col sm:flex-row gap-2.5"
          >
            <select
              id="custom-kw-category"
              name="newKwCat"
              aria-label="Keyword category"
              value={newKwCat}
              onChange={(e) => setNewKwCat(e.target.value)}
              className="px-3 py-2 bg-canvas border border-canvas-border rounded-sm text-sm"
            >
              <option value="HIGH_PRIORITY">HIGH_PRIORITY (Critical)</option>
              <option value="SUSPICIOUS_COMMUNICATION">SUSPICIOUS_COMMUNICATION (High)</option>
              <option value="CONTRABAND_REFERENCES">CONTRABAND_REFERENCES (High)</option>
              <option value="COORDINATION_REFERENCES">COORDINATION_REFERENCES (Medium)</option>
              <option value="GENERAL_REVIEW">GENERAL_REVIEW (Low)</option>
            </select>
            <input
              id="custom-kw-input"
              name="newKwText"
              aria-label="New custom keyword or phrase"
              value={newKwText}
              onChange={(e) => setNewKwText(e.target.value)}
              placeholder="Add custom phrase (English, Kannada, Hindi, Tamil, Telugu, Marathi)…"
              className="flex-1 px-3 py-2 bg-canvas border border-canvas-border rounded-sm text-sm"
            />
            <button
              type="submit"
              disabled={!newKwText.trim()}
              className="px-4 py-2 bg-[#064E32] hover:bg-[#138A50] text-white text-sm font-medium rounded-sm disabled:opacity-40"
            >
              Add Keyword
            </button>
          </form>
        )}

        {kwMsg && <div className="text-[12px] text-[#064E32] font-medium">{kwMsg}</div>}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="border border-canvas-border rounded-sm p-3 bg-[#F7F9F7] space-y-2 max-h-60 overflow-y-auto">
            <div className="text-[11px] font-semibold uppercase text-ink-secondary">
              Configured YAML Keywords ({kwItems.length})
            </div>
            {kwItems.map((k) => (
              <div key={k.id} className="flex items-center justify-between gap-2 text-[12px] bg-white px-2.5 py-1.5 rounded-sm border border-canvas-border">
                <div className="truncate">
                  <span className="font-semibold text-[#064E32]">{k.keyword}</span>
                  <span className="ml-2 text-ink-tertiary">[{k.category}]</span>
                </div>
                {canManageRules && (
                  <button
                    type="button"
                    onClick={async () => {
                      await apiFetch(`/intelligence/keywords/${k.id}`, { method: "DELETE" });
                      loadKeywordsAndGemini();
                    }}
                    className="text-[11px] text-critical-dark hover:underline shrink-0"
                  >
                    Remove
                  </button>
                )}
              </div>
            ))}
          </div>

          <div className="border border-canvas-border rounded-sm p-3 bg-[#F7F9F7] space-y-2 max-h-60 overflow-y-auto">
            <div className="text-[11px] font-semibold uppercase text-ink-secondary">
              Rule Version History ({kwVersions.length})
            </div>
            {kwVersions.map((v) => (
              <div key={v.version_number} className="text-[12px] bg-white px-2.5 py-1.5 rounded-sm border border-canvas-border">
                <span className="font-mono font-semibold text-[#064E32]">v{v.version_number}</span>
                <span className="ml-2 text-ink-secondary">{v.notes}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Ethical Guardrails */}
      <div className="bg-[#FAF6E6] text-[#1D2418] p-5 rounded-sm border border-[#E2DCC5] flex items-start gap-3">
        <ShieldCheck className="w-5 h-5 text-[#4A5D3F] shrink-0 mt-0.5" />
        <div className="text-[12.5px] leading-relaxed">
          <div className="font-semibold text-[#36462E]">Responsible AI Guardrails</div>
          PRISON360 never infers guilt, dangerousness, emotional state, or identity from voice acoustics. Voice characteristics are not treated as proof of identity. Every alert is a preliminary indicator that requires verification by an authorised officer.
        </div>
      </div>
    </div>
  );
}

