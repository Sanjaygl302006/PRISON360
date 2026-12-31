"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Info, Languages, MessageSquare, RefreshCw, Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface NlpEmotion {
  label: string;
  confidence: number;
  explanation: string;
}

interface NlpAnalysis {
  id?: string;
  original_text: string;
  language: string;
  language_type: string;
  sentiment: string;
  sentiment_confidence: number;
  emotions: NlpEmotion[];
  intent: string;
  negation_detected: boolean;
  reported_speech: boolean;
  hypothetical_expression: boolean;
  normal_language: boolean;
  context_category: string;
  explanation: string;
  model_name: string;
  model_version: string;
  analysis_timestamp: string;
  uncertainty_reason: string;
  processing_ms: number;
  security_interpretation: string;
}

interface NlpAnalytics {
  total_analyzed_segments: number;
  sentiment_distribution: Record<string, number>;
  emotion_distribution: Record<string, number>;
  intent_distribution: Record<string, number>;
  language_distribution: Record<string, number>;
  code_mixed_segment_count: number;
  uncertain_classification_count: number;
  avg_processing_ms: number;
}

// Calm, non-alarming neutral/soft badges so ordinary negative sentiment never looks like a security threat
const SENTIMENT_STYLE: Record<string, string> = {
  POSITIVE: "bg-emerald-50 text-emerald-800 border-emerald-200",
  NEGATIVE: "bg-slate-100 text-slate-800 border-slate-300",
  NEUTRAL: "bg-sky-50 text-sky-800 border-sky-200",
  MIXED: "bg-indigo-50 text-indigo-800 border-indigo-200",
  UNCERTAIN: "bg-stone-100 text-stone-700 border-stone-300",
};

export default function NlpIntelligencePage() {
  const [sampleText, setSampleText] = useState("I am worried about my family, but I am not angry.");
  const [analysis, setAnalysis] = useState<NlpAnalysis | null>(null);
  const [analytics, setAnalytics] = useState<NlpAnalytics | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState("");

  const loadAnalytics = useCallback(async () => {
    try {
      const data = await apiFetch<NlpAnalytics>("/nlp/analytics");
      setAnalytics(data);
    } catch {
      // ignore initial load error if unauthenticated
    }
  }, []);

  useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics]);

  async function handleAnalyze(e: React.FormEvent) {
    e.preventDefault();
    setAnalyzing(true);
    setError("");
    try {
      const res = await apiFetch<NlpAnalysis>("/nlp/analyze", {
        method: "POST",
        body: JSON.stringify({ text: sampleText, persist: true }),
      });
      setAnalysis(res);
      await loadAnalytics();
    } catch (err) {
      setError(err instanceof Error ? err.message : "NLP analysis failed.");
    } finally {
      setAnalyzing(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="border-b border-canvas-border pb-4 flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-secondary">
            Human-Reviewed Contextual Language Intelligence
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink mt-1">
            Advanced NLP &amp; Sentiment Intelligence
          </h1>
          <p className="text-[12.5px] text-ink-secondary mt-1">
            Distinguishes ordinary emotional conversation, negation, reported speech, and multilingual code-mixing. Sentiment never generates security alerts.
          </p>
        </div>
        <button
          onClick={() => void loadAnalytics()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-canvas-border bg-white px-3 py-1.5 text-xs font-medium hover:bg-slate-50"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh Analytics
        </button>
      </div>

      <div className="rounded-lg border border-sky-200 bg-sky-50 px-3.5 py-2.5 text-xs text-sky-900 flex items-center gap-2">
        <Info className="w-4 h-4 shrink-0" />
        <span>
          Governance Safeguard: Ordinary emotional words (sad, angry, worried, tired, happy) are classified as normal human expression and never trigger alerts or risk scores.
        </span>
      </div>

      {/* Aggregate KPIs */}
      {analytics && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="rounded-xl border border-canvas-border bg-white p-4">
            <div className="text-[11px] font-semibold uppercase text-ink-secondary">Analyzed Segments</div>
            <div className="text-2xl font-semibold text-ink mt-1">{analytics.total_analyzed_segments}</div>
            <div className="text-xs text-ink-tertiary">Avg latency: {analytics.avg_processing_ms} ms</div>
          </div>
          <div className="rounded-xl border border-canvas-border bg-white p-4">
            <div className="text-[11px] font-semibold uppercase text-ink-secondary">Code-Mixed Segments</div>
            <div className="text-2xl font-semibold text-ink mt-1">{analytics.code_mixed_segment_count}</div>
            <div className="text-xs text-ink-tertiary">Multilingual boundary analysis</div>
          </div>
          <div className="rounded-xl border border-canvas-border bg-white p-4">
            <div className="text-[11px] font-semibold uppercase text-ink-secondary">Uncertain Predictions</div>
            <div className="text-2xl font-semibold text-ink mt-1">{analytics.uncertain_classification_count}</div>
            <div className="text-xs text-ink-tertiary">Confidence-floor protected</div>
          </div>
          <div className="rounded-xl border border-canvas-border bg-white p-4">
            <div className="text-[11px] font-semibold uppercase text-ink-secondary">Languages Seen</div>
            <div className="text-2xl font-semibold text-ink mt-1">{Object.keys(analytics.language_distribution).length}</div>
            <div className="text-xs text-ink-tertiary">EN, KN, HI, TA, TE, ML</div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Sentence-Level Inspector */}
        <form onSubmit={handleAnalyze} className="lg:col-span-5 rounded-xl border border-canvas-border bg-white p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-ink">
            <MessageSquare className="w-4 h-4 text-[#064E32]" />
            Sentence &amp; Context Inspector
          </div>
          <textarea
            rows={4}
            value={sampleText}
            onChange={(e) => setSampleText(e.target.value)}
            placeholder="Enter English, Kannada, Hindi, Tamil, Telugu, Malayalam, or code-mixed text..."
            className="w-full rounded-lg border border-canvas-border px-3 py-2 text-xs"
          />
          <div className="flex flex-wrap gap-1.5">
            {[
              "I am happy today.",
              "I am not angry.",
              "My brother said he was angry.",
              "What if someone became angry?",
              "ನನಗೆ today ತುಂಬಾ happy ಇದೆ.",
              "मैं आज बहुत खुश हूँ।",
            ].map((preset) => (
              <button
                type="button"
                key={preset}
                onClick={() => setSampleText(preset)}
                className="rounded border border-canvas-border bg-slate-50 px-2 py-1 text-[11px] hover:bg-slate-100"
              >
                {preset}
              </button>
            ))}
          </div>
          {error && <div className="text-xs text-rose-700">{error}</div>}
          <button
            type="submit"
            disabled={analyzing}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#064E32] px-4 py-2 text-xs font-semibold text-white hover:bg-[#053e28] disabled:opacity-50"
          >
            <Sparkles className="w-3.5 h-3.5" />
            {analyzing ? "Analyzing..." : "Analyze Context & Sentiment"}
          </button>
        </form>

        {/* Explainability Panel */}
        <div className="lg:col-span-7 rounded-xl border border-canvas-border bg-white p-5 space-y-4">
          <div className="flex items-center justify-between border-b border-canvas-border pb-3">
            <div className="text-sm font-semibold text-ink flex items-center gap-2">
              <Languages className="w-4 h-4 text-[#064E32]" />
              NLP Explainability Panel
            </div>
            {analysis && (
              <span className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full border ${SENTIMENT_STYLE[analysis.sentiment] || SENTIMENT_STYLE.NEUTRAL}`}>
                {analysis.sentiment} ({Math.round(analysis.sentiment_confidence * 100)}%)
              </span>
            )}
          </div>

          {!analysis ? (
            <div className="text-xs text-ink-secondary py-8 text-center">
              Submit a sentence or transcript excerpt to inspect sentiment, emotion, intent, negation, and language signals.
            </div>
          ) : (
            <div className="space-y-3 text-xs">
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                <div>
                  <div className="text-ink-tertiary">Language / Type</div>
                  <div className="font-semibold text-ink">{analysis.language} ({analysis.language_type})</div>
                </div>
                <div>
                  <div className="text-ink-tertiary">Conversational Intent</div>
                  <div className="font-semibold text-ink">{analysis.intent}</div>
                </div>
                <div>
                  <div className="text-ink-tertiary">Security Interpretation</div>
                  <div className="font-semibold text-emerald-700">{analysis.security_interpretation}</div>
                </div>
                <div>
                  <div className="text-ink-tertiary">Normal Language</div>
                  <div className="font-medium text-ink">{analysis.normal_language ? "Yes" : "No"} ({analysis.context_category})</div>
                </div>
                <div>
                  <div className="text-ink-tertiary">Negation / Reported / Hypothetical</div>
                  <div className="font-medium text-ink">
                    {analysis.negation_detected ? "Negated" : "Direct"} •{" "}
                    {analysis.reported_speech ? "Reported" : analysis.hypothetical_expression ? "Hypothetical" : "First-hand"}
                  </div>
                </div>
                <div>
                  <div className="text-ink-tertiary">Model Provenance</div>
                  <div className="font-mono text-[11px] text-ink">{analysis.model_name} v{analysis.model_version}</div>
                </div>
              </div>

              <div>
                <div className="font-semibold text-ink mb-1">Emotions</div>
                <div className="flex flex-wrap gap-1.5">
                  {analysis.emotions.map((em, i) => (
                    <span key={i} className="rounded-full border border-canvas-border bg-slate-50 px-2.5 py-0.5 text-[11px] text-ink">
                      {em.label} ({Math.round(em.confidence * 100)}%)
                    </span>
                  ))}
                </div>
              </div>

              <div className="rounded-lg bg-slate-50 border border-canvas-border p-3">
                <div className="font-semibold text-ink mb-1">Explanation</div>
                <p className="text-ink-secondary">{analysis.explanation}</p>
                {analysis.uncertainty_reason && (
                  <p className="text-ink-tertiary mt-1">Uncertainty Note: {analysis.uncertainty_reason}</p>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
