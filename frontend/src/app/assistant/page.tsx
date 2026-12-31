"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Bot, Copy, Send, ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface AssistantResponse {
  ai_generated: boolean;
  requires_human_review: boolean;
  answer: string;
  sources: Array<{ type: string; id: string; reference: string; route: string }>;
  navigation_links: Array<{ label: string; href: string }>;
}

interface ChatTurn {
  question: string;
  response: AssistantResponse;
}

const SUGGESTIONS = [
  "Show pending alerts in my scope",
  "Summarize open incidents",
  "Show pending two-person approvals",
  "Explain detection categories and evidence verification",
  "Show system health status",
];

export default function AssistantPage() {
  const [question, setQuestion] = useState("");
  const [history, setHistory] = useState<ChatTurn[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function ask(qText: string) {
    const q = qText.trim();
    if (!q) return;
    setLoading(true);
    setError("");
    try {
      const res = await apiFetch<AssistantResponse>("/assistant/query", {
        method: "POST",
        body: JSON.stringify({ question: q }),
      });
      setHistory((prev) => [{ question: q, response: res }, ...prev]);
      setQuestion("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Assistant query failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-6">
      <div>
        <h1 className="text-xl font-bold text-ink flex items-center gap-2">
          <Bot className="w-5 h-5 text-[#064E32]" />
          PRISON360 AI Assistant
        </h1>
        <p className="text-[13px] text-ink-secondary">
          Permission-filtered, prison-isolated read-only operational assistant. Responses are AI-assisted summaries and never replace officer review.
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        {SUGGESTIONS.map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => ask(s)}
            disabled={loading}
            className="px-2.5 py-1 bg-[#F7F9F7] hover:bg-canvas-subtle border border-canvas-border rounded-sm text-xs text-[#064E32] font-medium"
          >
            {s}
          </button>
        ))}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          ask(question);
        }}
        className="flex gap-2.5"
      >
        <input
          id="assistant-question"
          name="question"
          aria-label="Ask PRISON360 AI Assistant"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about pending alerts, incidents, approvals, detection rules, or system health…"
          className="flex-1 px-3 py-2 bg-canvas border border-canvas-border rounded-sm text-sm"
        />
        <button
          type="submit"
          disabled={loading || !question.trim()}
          className="inline-flex items-center gap-1.5 px-4 py-2 bg-[#064E32] hover:bg-[#138A50] text-white text-sm font-medium rounded-sm disabled:opacity-40"
        >
          <Send className="w-4 h-4" />
          {loading ? "Querying…" : "Ask"}
        </button>
      </form>

      {error && (
        <div className="p-3 bg-critical-soft border border-critical/35 rounded-sm text-[12.5px] text-critical-dark">
          {error}
        </div>
      )}

      <div className="space-y-4">
        {history.map((turn, idx) => (
          <div key={idx} className="bg-canvas-surface border border-canvas-border rounded-sm p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="text-xs font-semibold text-[#064E32]">Q: {turn.question}</div>
              <button
                type="button"
                onClick={() => navigator.clipboard?.writeText(turn.response.answer)}
                className="inline-flex items-center gap-1 text-[11px] text-ink-tertiary hover:text-ink"
              >
                <Copy className="w-3 h-3" /> Copy
              </button>
            </div>
            <div className="text-[13px] text-ink whitespace-pre-line leading-relaxed">{turn.response.answer}</div>
            {turn.response.sources.length > 0 && (
              <div className="flex flex-wrap gap-1.5 text-[11px]">
                {turn.response.sources.map((s) => (
                  <Link key={s.id} href={s.route} className="px-2 py-0.5 bg-[#F7F9F7] border border-canvas-border rounded-sm text-[#064E32] font-mono">
                    {s.type}: {s.reference}
                  </Link>
                ))}
              </div>
            )}
            {turn.response.navigation_links.length > 0 && (
              <div className="flex flex-wrap gap-3 text-xs font-medium">
                {turn.response.navigation_links.map((l) => (
                  <Link key={l.href} href={l.href} className="text-[#138A50] hover:underline">
                    {l.label} →
                  </Link>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>

      <div className="bg-[#FAF6E6] text-[#1D2418] p-4 rounded-sm border border-[#E2DCC5] flex items-start gap-3 text-xs">
        <ShieldCheck className="w-4 h-4 text-[#4A5D3F] shrink-0 mt-0.5" />
        <span>
          AI Assistant responses are strictly scoped to your authenticated RBAC permissions and prison facility, never modify records automatically, and never determine guilt.
        </span>
      </div>
    </div>
  );
}
