"use client";

import React, { useEffect, useState } from "react";
import { Layers, Search, Shield, Sparkles, CheckSquare, GraduationCap } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

type HubTab = "assistant" | "tasks" | "simulator" | "training" | "models" | "accessibility";

export default function EnterpriseHubPage() {
  const { user } = useAuth();
  const isAdmin = ["SUPER_ADMIN", "ADMIN"].includes((user?.role?.code || "").toUpperCase());

  const [tab, setTab] = useState<HubTab>("assistant");
  const [nlQuery, setNlQuery] = useState("Show evidence exports awaiting approval");
  const [nlResult, setNlResult] = useState<Record<string, unknown> | null>(null);

  const [tasks, setTasks] = useState<Array<Record<string, string>>>([]);
  const [taskTitle, setTaskTitle] = useState("");

  const [simRole, setSimRole] = useState("OFFICER");
  const [simResult, setSimResult] = useState<Record<string, unknown> | null>(null);

  const [scenarios, setScenarios] = useState<Array<Record<string, string>>>([]);
  const [modelRuns, setModelRuns] = useState<Array<Record<string, unknown>>>([]);
  const [textScale, setTextScale] = useState("100%");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    void apiFetch<Array<Record<string, string>>>("/tasks").then(setTasks).catch(() => {});
    void apiFetch<Array<Record<string, string>>>("/training/scenarios").then(setScenarios).catch(() => {});
    if (isAdmin) {
      void apiFetch<Array<Record<string, unknown>>>("/admin/models/performance").then(setModelRuns).catch(() => {});
    }
  }, [isAdmin]);

  async function runAssistant(e: React.FormEvent) {
    e.preventDefault();
    const res = await apiFetch<Record<string, unknown>>("/search/assistant", {
      method: "POST",
      body: JSON.stringify({ query: nlQuery }),
    });
    setNlResult(res);
  }

  async function createTask(e: React.FormEvent) {
    e.preventDefault();
    if (!taskTitle.trim()) return;
    await apiFetch("/tasks", {
      method: "POST",
      body: JSON.stringify({ title: taskTitle.trim(), category: "TRANSCRIPT_VERIFICATION", priority: "MEDIUM" }),
    });
    setTaskTitle("");
    const list = await apiFetch<Array<Record<string, string>>>("/tasks");
    setTasks(list);
    setNotice("Officer task created.");
  }

  async function runSimulator() {
    const res = await apiFetch<Record<string, unknown>>("/admin/permissions/simulate", {
      method: "POST",
      body: JSON.stringify({ role_code: simRole }),
    });
    setSimResult(res);
  }

  async function runModelEval() {
    await apiFetch("/admin/models/evaluate", { method: "POST" });
    const runs = await apiFetch<Array<Record<string, unknown>>>("/admin/models/performance");
    setModelRuns(runs);
    setNotice("Model evaluation completed.");
  }

  function applyTextScale(scale: string) {
    setTextScale(scale);
    if (typeof document !== "undefined") {
      document.documentElement.style.fontSize = scale;
    }
    setNotice(`Accessibility text scale set to ${scale}.`);
  }

  return (
    <div className="space-y-6">
      <div className="border-b border-canvas-border pb-4">
        <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-secondary">
          Phases 36–50 Enterprise Suite
        </div>
        <h1 className="text-2xl font-semibold tracking-tight text-ink mt-1">
          Enterprise Intelligence &amp; Governance Hub
        </h1>
        <p className="text-[12.5px] text-ink-secondary mt-1">
          Natural-language search assistant, officer task workflows, read-only permission simulator, model evaluation, accessibility controls, and isolated training.
        </p>
      </div>

      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs text-emerald-900">
          {notice}
        </div>
      )}

      <div className="flex flex-wrap gap-1.5 border-b border-canvas-border pb-2">
        {(
          [
            ["assistant", "NL Search Assistant", Search],
            ["tasks", "Officer Tasks", CheckSquare],
            ["simulator", "Permission Simulator", Shield],
            ["models", "AI Model Performance", Sparkles],
            ["training", "Training Centre", GraduationCap],
            ["accessibility", "Accessibility", Layers],
          ] as const
        ).map(([k, lbl, Icon]) => (
          <button
            key={k}
            onClick={() => setTab(k)}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
              tab === k ? "bg-[#064E32] text-white" : "bg-white border border-canvas-border text-ink-secondary"
            }`}
          >
            <Icon className="w-3.5 h-3.5" />
            {lbl}
          </button>
        ))}
      </div>

      {tab === "assistant" && (
        <div className="rounded-xl border border-canvas-border bg-white p-5 space-y-4">
          <form onSubmit={runAssistant} className="flex gap-2">
            <input
              value={nlQuery}
              onChange={(e) => setNlQuery(e.target.value)}
              placeholder="Ask in natural language (e.g., Show recordings from the previous week)..."
              className="flex-1 rounded-lg border border-canvas-border px-3 py-2 text-xs"
            />
            <button type="submit" className="rounded-lg bg-[#064E32] px-4 py-2 text-xs font-semibold text-white">
              Search
            </button>
          </form>
          {nlResult && (
            <pre className="text-[11px] font-mono bg-slate-50 p-3 rounded-lg overflow-x-auto max-h-80">
              {JSON.stringify(nlResult, null, 2)}
            </pre>
          )}
        </div>
      )}

      {tab === "tasks" && (
        <div className="rounded-xl border border-canvas-border bg-white p-5 space-y-4 text-xs">
          <form onSubmit={createTask} className="flex gap-2">
            <input
              value={taskTitle}
              onChange={(e) => setTaskTitle(e.target.value)}
              placeholder="New officer review task title..."
              className="flex-1 rounded-lg border border-canvas-border px-3 py-2"
            />
            <button type="submit" className="rounded-lg bg-[#064E32] px-4 py-2 font-semibold text-white">
              Create Task
            </button>
          </form>
          <div className="space-y-2">
            {tasks.map((t) => (
              <div key={t.id} className="rounded-lg border border-canvas-border px-3 py-2 flex justify-between">
                <div>
                  <span className="font-mono font-semibold mr-2">{t.task_code}</span>
                  <span>{t.title}</span>
                </div>
                <span className="font-semibold text-emerald-800">{t.status}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "simulator" && (
        <div className="rounded-xl border border-canvas-border bg-white p-5 space-y-4 text-xs">
          <div className="flex items-center gap-2">
            <select value={simRole} onChange={(e) => setSimRole(e.target.value)} className="rounded-lg border border-canvas-border px-3 py-2 bg-white">
              {["SUPER_ADMIN", "ADMIN", "PRISON_ADMIN", "SUPERVISOR", "CASE_OFFICER", "OFFICER", "AUDITOR"].map((r) => (
                <option key={r} value={r}>{r}</option>
              ))}
            </select>
            <button onClick={() => void runSimulator()} className="rounded-lg bg-[#064E32] px-4 py-2 font-semibold text-white">
              Simulate Read-Only Permissions
            </button>
          </div>
          {simResult && (
            <pre className="text-[11px] font-mono bg-slate-50 p-3 rounded-lg overflow-x-auto">
              {JSON.stringify(simResult, null, 2)}
            </pre>
          )}
        </div>
      )}

      {tab === "models" && (
        <div className="rounded-xl border border-canvas-border bg-white p-5 space-y-4 text-xs">
          {isAdmin && (
            <button onClick={() => void runModelEval()} className="rounded-lg bg-[#064E32] px-4 py-2 font-semibold text-white">
              Run NLP Validation Benchmark
            </button>
          )}
          <div className="space-y-2">
            {modelRuns.map((r) => (
              <div key={String(r.id)} className="rounded-lg border border-canvas-border px-3 py-2 flex justify-between">
                <span>{String(r.model_name)} v{String(r.model_version)}</span>
                <span className="font-semibold">Accuracy: {Math.round(Number(r.accuracy) * 100)}%</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "training" && (
        <div className="space-y-3 text-xs">
          {scenarios.map((s) => (
            <div key={s.id} className="rounded-xl border border-canvas-border bg-white p-4 space-y-1">
              <div className="flex justify-between">
                <span className="font-semibold text-sm">{s.title}</span>
                <span className="rounded-full bg-sky-50 text-sky-800 border border-sky-200 px-2 py-0.5 text-[10px] font-semibold">
                  {s.data_classification}
                </span>
              </div>
              <div className="text-ink-secondary italic">&ldquo;{s.synthetic_transcript}&rdquo;</div>
              <div className="text-emerald-800">Guidance: {s.expected_guidance}</div>
            </div>
          ))}
        </div>
      )}

      {tab === "accessibility" && (
        <div className="rounded-xl border border-canvas-border bg-white p-5 space-y-3 text-xs">
          <div className="font-semibold text-sm">Adjustable Interface Text Size (Current: {textScale})</div>
          <div className="flex gap-2">
            {["90%", "100%", "112%", "125%"].map((sz) => (
              <button
                key={sz}
                onClick={() => applyTextScale(sz)}
                className="rounded-lg border border-canvas-border px-3 py-1.5 font-medium hover:bg-slate-50"
              >
                {sz}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
