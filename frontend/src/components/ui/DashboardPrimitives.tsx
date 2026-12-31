"use client";

import React, { useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BarChart3, CheckCircle2 } from "lucide-react";

export function KpiMetricCard({
  title,
  value,
  subtitle,
  icon: Icon,
  accentColor = "#16A34A",
  bgGradient = "from-[#ECFDF5] to-[#F5FFF9]",
  borderColor = "#BBF7D0",
  sparkType = "bar",
  sparkData,
}: {
  title: string;
  value: string | number;
  subtitle: string;
  icon: React.ComponentType<{ className?: string }>;
  accentColor?: string;
  bgGradient?: string;
  borderColor?: string;
  sparkType?: "area" | "bar";
  sparkData?: number[];
}) {
  const chartData = useMemo(
    () => (sparkData && sparkData.length > 1 ? sparkData : [1, 2, 1, 3, 2, 4]).map((v, i) => ({ idx: i, v })),
    [sparkData]
  );

  return (
    <div
      className={`bg-gradient-to-br ${bgGradient} dark:from-[#111C2D] dark:to-[#17253B] border rounded-2xl p-4 shadow-sm hover:shadow-md transition-shadow flex items-center justify-between gap-3`}
      style={{ borderColor }}
    >
      <div className="flex items-center gap-3 min-w-0">
        <div
          className="w-11 h-11 rounded-full flex items-center justify-center shrink-0 text-white shadow-sm"
          style={{ backgroundColor: accentColor }}
        >
          <Icon className="w-5 h-5" />
        </div>
        <div className="min-w-0">
          <div className="text-[12px] font-semibold text-ink-secondary truncate">{title}</div>
          <div className="text-[26px] font-bold tracking-tight text-ink tabular-nums leading-tight">{value}</div>
          <p className="text-[11.5px] text-ink-tertiary truncate">{subtitle}</p>
        </div>
      </div>

      <div className="w-20 h-11 shrink-0" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          {sparkType === "area" ? (
            <AreaChart data={chartData}>
              <Area
                type="monotone"
                dataKey="v"
                stroke={accentColor}
                strokeWidth={2}
                fill={accentColor}
                fillOpacity={0.22}
                isAnimationActive={false}
              />
            </AreaChart>
          ) : (
            <BarChart data={chartData}>
              <Bar dataKey="v" fill={accentColor} fillOpacity={0.75} radius={[3, 3, 0, 0]} isAnimationActive={false} />
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export function CircularHealthGauge({
  percentage,
  label = "Healthy",
}: {
  percentage: number;
  label?: string;
}) {
  const clamped = Math.max(0, Math.min(100, Math.round(percentage)));
  const radius = 44;
  const halfCirc = Math.PI * radius;
  const offset = halfCirc - (clamped / 100) * halfCirc;
  const strokeColor = clamped >= 85 ? "#16A34A" : clamped >= 60 ? "#D97706" : "#DC2626";

  return (
    <div className="flex flex-col items-center justify-center">
      <div className="relative w-32 h-20 flex items-end justify-center">
        <svg className="w-32 h-20" viewBox="0 0 110 62">
          <path
            d="M 11 55 A 44 44 0 0 1 99 55"
            fill="none"
            stroke="#E2E8F0"
            strokeWidth="10"
            strokeLinecap="round"
          />
          <path
            d="M 11 55 A 44 44 0 0 1 99 55"
            fill="none"
            stroke={strokeColor}
            strokeWidth="10"
            strokeDasharray={halfCirc}
            strokeDashoffset={offset}
            strokeLinecap="round"
          />
        </svg>
        <div className="absolute bottom-0 flex flex-col items-center">
          <span className="text-2xl font-bold text-ink tabular-nums leading-none">{clamped}%</span>
        </div>
      </div>
      <div className="inline-flex items-center gap-1 text-[12.5px] font-semibold text-[#16A34A] mt-1">
        <span>{label}</span>
        <CheckCircle2 className="w-3.5 h-3.5" />
      </div>
    </div>
  );
}

export type TimeframeFilter = "1h" | "24h" | "7d" | "30d";

export interface AnalyticsChartPoint {
  label: string;
  recordings: number;
  alerts: number;
  reviews: number;
  liveSessions: number;
}

export function SystemActivityOverviewCard({
  series,
}: {
  series: AnalyticsChartPoint[];
}) {
  const [timeframe, setTimeframe] = useState<TimeframeFilter>("1h");

  const filteredSeries = useMemo(() => {
    if (series.length === 0) return [];
    if (timeframe === "1h") return series.slice(-6);
    if (timeframe === "24h") return series.slice(-12);
    if (timeframe === "7d") return series.slice(-20);
    return series;
  }, [series, timeframe]);

  return (
    <section className="bg-white border border-canvas-border rounded-2xl shadow-sm overflow-hidden flex flex-col">
      <div className="px-4 py-3 bg-gradient-to-r from-[#0A1D3B] to-[#123363] text-white flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2 font-semibold text-[13.5px]">
          <BarChart3 className="w-4 h-4 text-[#60A5FA]" />
          <span>System Activity Overview</span>
        </div>
        <div className="inline-flex items-center gap-1 bg-white/10 p-0.5 rounded-lg">
          {(["1h", "24h", "7d", "30d"] as TimeframeFilter[]).map((tf) => (
            <button
              key={tf}
              type="button"
              onClick={() => setTimeframe(tf)}
              className={`px-2 py-0.5 text-[11px] font-medium rounded-md transition-colors ${
                timeframe === tf ? "bg-[#2563EB] text-white shadow-sm" : "text-slate-200 hover:text-white"
              }`}
            >
              {tf}
            </button>
          ))}
        </div>
      </div>

      <div className="p-4 flex-1 flex flex-col justify-between space-y-2">
        <div className="flex items-center gap-4 text-[11.5px] font-medium text-ink-secondary">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-[#2563EB]" /> Live Sessions
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-[#16A34A]" /> Reviews
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-[#9333EA]" /> Alerts
          </span>
        </div>

        <div className="h-52">
          {filteredSeries.length === 0 ? (
            <div className="h-full flex items-center justify-center bg-canvas-subtle/50 border border-dashed border-canvas-border rounded-xl text-[12px] text-ink-tertiary">
              No activity points recorded yet.
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={filteredSeries} margin={{ top: 8, right: 10, left: -22, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="label" tick={{ fontSize: 10.5, fill: "#64748B" }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 10.5, fill: "#64748B" }} />
                <Tooltip contentStyle={{ borderRadius: "10px", fontSize: "12px" }} />
                <Area type="monotone" dataKey="liveSessions" name="Live Sessions" stroke="#2563EB" fill="#2563EB" fillOpacity={0.14} strokeWidth={2.5} />
                <Area type="monotone" dataKey="reviews" name="Reviews" stroke="#16A34A" fill="#16A34A" fillOpacity={0.1} strokeWidth={2.2} />
                <Area type="monotone" dataKey="alerts" name="Alerts" stroke="#9333EA" fill="#9333EA" fillOpacity={0.1} strokeWidth={2.2} />
              </AreaChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>
    </section>
  );
}

export function DashboardSkeleton() {
  return (
    <div className="space-y-5 animate-pulse">
      <div className="h-24 bg-white border border-canvas-border rounded-2xl" />
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="h-24 bg-white border border-canvas-border rounded-2xl" />
        ))}
      </div>
      <div className="grid lg:grid-cols-12 gap-5">
        <div className="lg:col-span-5 h-72 bg-white border border-canvas-border rounded-2xl" />
        <div className="lg:col-span-4 h-72 bg-white border border-canvas-border rounded-2xl" />
        <div className="lg:col-span-3 h-72 bg-white border border-canvas-border rounded-2xl" />
      </div>
    </div>
  );
}
