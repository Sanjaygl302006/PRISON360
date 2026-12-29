"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BarChart3,
  Bell,
  ChevronRight,
  FileAudio,
  FileText,
  FolderLock,
  LayoutDashboard,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Radio,
  ScrollText,
  Settings,
  Shield,
  ShieldAlert,
  Sparkles,
  Users,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { getStoredToken, WS_BASE } from "@/lib/api";
import { formatDuration } from "@/lib/format";
import { PriorityBadge } from "@/components/Badges";
import type { AlertItem } from "@/types";

interface NavItem {
  href: string;
  label: string;
  icon: React.ElementType;
  group: "Operations" | "Intelligence" | "Governance";
  permission?: string;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Overview", icon: LayoutDashboard, group: "Operations" },
  { href: "/live", label: "Live Monitoring", icon: Radio, group: "Operations", permission: "live:monitor" },
  { href: "/recordings", label: "Recorded Audio", icon: FileAudio, group: "Operations", permission: "recordings:view" },
  { href: "/intelligence", label: "AI Intelligence", icon: Sparkles, group: "Intelligence" },
  { href: "/alerts", label: "AI Alerts", icon: Bell, group: "Intelligence", permission: "alerts:view" },
  { href: "/incidents", label: "Case Management", icon: ShieldAlert, group: "Intelligence", permission: "incidents:view" },
  { href: "/transcripts", label: "Transcript Explorer", icon: FileText, group: "Intelligence", permission: "recordings:view" },
  { href: "/prisoners", label: "Prisoner Management", icon: Users, group: "Governance", permission: "prisoners:view" },
  { href: "/evidence", label: "Evidence Vault", icon: FolderLock, group: "Governance", permission: "evidence:view" },
  { href: "/reports", label: "Reports", icon: BarChart3, group: "Governance", permission: "reports:view" },
  { href: "/admin", label: "Administration", icon: Settings, group: "Governance", permission: "*" },
  { href: "/audit-logs", label: "Audit Logs", icon: ScrollText, group: "Governance", permission: "audit:view" },
];

const GROUP_ORDER: Array<NavItem["group"]> = ["Operations", "Intelligence", "Governance"];

const KN_NAV_LABELS: Record<string, string> = {
  Overview: "ಅವಲೋಕನ",
  "Live Monitoring": "ನೇರ ಮೇಲ್ವಿಚಾರಣೆ",
  "Recorded Audio": "ಧ್ವನಿಮುದ್ರಣಗಳು",
  "AI Intelligence": "AI ಬುದ್ಧಿಮತ್ತೆ",
  "AI Alerts": "AI ಎಚ್ಚರಿಕೆಗಳು",
  "Case Management": "ಪ್ರಕರಣ ನಿರ್ವಹಣೆ",
  "Transcript Explorer": "ಲಿಪಿ ಶೋಧಕ",
  "Prisoner Management": "ಕೈದಿ ನಿರ್ವಹಣೆ",
  "Evidence Vault": "ಸಾಕ್ಷ್ಯ ಸಂಗ್ರಹ",
  Reports: "ವರದಿಗಳು",
  Administration: "ಆಡಳಿತ",
  "Audit Logs": "ಲೆಕ್ಕಪರಿಶೋಧನೆ",
  Operations: "ಕಾರ್ಯಾಚರಣೆ",
  Intelligence: "ಗುಪ್ತಚರ",
  Governance: "ಆಡಳಿತ",
};

function routeBreadcrumb(pathname: string): string[] {
  if (pathname === "/") return ["Overview"];
  const parts = pathname.split("/").filter(Boolean);
  return parts.map((seg) => {
    const found = NAV_ITEMS.find((n) => n.href === `/${seg}`);
    if (found) return found.label;
    return seg.length > 20 ? "Record Detail" : seg.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
  });
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout, loading, hasPermission } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [popupAlert, setPopupAlert] = useState<AlertItem | null>(null);
  const [soundMuted, setSoundMuted] = useState(false);
  const [uiLang, setUiLang] = useState<"en" | "kn">(() => {
    if (typeof window === "undefined") return "en";
    return window.localStorage.getItem("prison360_ui_lang") === "kn" ? "kn" : "en";
  });

  const toggleUiLang = () => {
    setUiLang((prev) => {
      const next = prev === "en" ? "kn" : "en";
      if (typeof window !== "undefined") window.localStorage.setItem("prison360_ui_lang", next);
      return next;
    });
  };
  const mutedRef = useRef(false);
  const seenAlertsRef = useRef<Set<string>>(new Set());
  const audioCtxRef = useRef<AudioContext | null>(null);

  useEffect(() => {
    mutedRef.current = soundMuted;
  }, [soundMuted]);

  const canViewAlerts = Boolean(user && hasPermission("alerts:view"));

  // Unlock Web Audio on first user gesture so browser autoplay doesn't block alert sounds
  useEffect(() => {
    const unlock = () => {
      try {
        const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
        if (AudioCtx && !audioCtxRef.current) {
          audioCtxRef.current = new AudioCtx();
        }
        if (audioCtxRef.current && audioCtxRef.current.state === "suspended") {
          audioCtxRef.current.resume().catch(() => {});
        }
      } catch {
        // Ignore
      }
    };
    window.addEventListener("pointerdown", unlock, { once: true });
    window.addEventListener("keydown", unlock, { once: true });
    return () => {
      window.removeEventListener("pointerdown", unlock);
      window.removeEventListener("keydown", unlock);
    };
  }, []);

  useEffect(() => {
    if (!canViewAlerts) return;
    const token = getStoredToken();
    if (!token) return;

    const playAlertSound = (priority: string) => {
      if (mutedRef.current) return;
      if (priority !== "CRITICAL" && priority !== "HIGH") return;
      try {
        const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
        if (!AudioCtx) return;
        const ctx = audioCtxRef.current || new AudioCtx();
        audioCtxRef.current = ctx;
        if (ctx.state === "suspended") {
          ctx.resume().catch(() => {});
        }
        const beeps = priority === "CRITICAL" ? [0, 0.22] : [0];
        beeps.forEach((offset) => {
          const osc = ctx.createOscillator();
          const gain = ctx.createGain();
          osc.type = priority === "CRITICAL" ? "sawtooth" : "sine";
          osc.frequency.value = priority === "CRITICAL" ? 880 : 660;
          gain.gain.setValueAtTime(0.08, ctx.currentTime + offset);
          gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + offset + 0.18);
          osc.connect(gain);
          gain.connect(ctx.destination);
          osc.start(ctx.currentTime + offset);
          osc.stop(ctx.currentTime + offset + 0.19);
        });
      } catch {
        // Ignore browser autoplay restrictions
      }
    };

    let ws: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let retryDelay = 2000;
    let stopped = false;

    const connect = () => {
      if (stopped) return;
      try {
        ws = new WebSocket(`${WS_BASE}/ws/alerts?token=${encodeURIComponent(token)}`);
        ws.onopen = () => {
          retryDelay = 2000;
        };
        ws.onmessage = (ev) => {
          try {
            const msg = JSON.parse(ev.data);
            if (msg?.event === "alert.created" && msg?.data) {
              const alert = msg.data as AlertItem;
              if (seenAlertsRef.current.has(alert.id)) return;
              seenAlertsRef.current.add(alert.id);
              setPopupAlert(alert);
              playAlertSound(alert.priority);
              window.dispatchEvent(new CustomEvent("prison360:alert", { detail: alert }));
            }
          } catch {
            // Ignore malformed message
          }
        };
        ws.onclose = () => {
          if (!stopped) {
            reconnectTimer = setTimeout(connect, retryDelay);
            retryDelay = Math.min(15000, retryDelay * 2);
          }
        };
      } catch {
        if (!stopped) {
          reconnectTimer = setTimeout(connect, retryDelay);
          retryDelay = Math.min(15000, retryDelay * 2);
        }
      }
    };

    connect();
    return () => {
      stopped = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (ws) ws.close();
    };
  }, [canViewAlerts]);

  const visibleItems = useMemo(
    () => NAV_ITEMS.filter((item) => !item.permission || hasPermission(item.permission)),
    [hasPermission]
  );

  const crumbs = useMemo(() => routeBreadcrumb(pathname), [pathname]);

  const userInitials = useMemo(() => {
    if (!user?.full_name) return "OP";
    return user.full_name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((p) => p[0].toUpperCase())
      .join("");
  }, [user]);

  if (pathname === "/login") {
    return <>{children}</>;
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-canvas flex items-center justify-center">
        <div className="flex items-center gap-3 text-sm text-ink-secondary">
          <Activity className="w-4 h-4 animate-pulse text-amberx" />
          Initialising PRISON360 console…
        </div>
      </div>
    );
  }

  if (!user) {
    if (typeof window !== "undefined") {
      router.replace("/login");
    }
    return null;
  }

  const sidebarContent = (isMobile = false) => {
    const isNarrow = !isMobile && collapsed;
    return (
      <div className="flex flex-col h-full bg-[#0B2E1E] text-white border-r border-[#14432D]">
        {/* Brand */}
        <div className={`h-16 bg-[#072115] border-b border-[#14432D] flex items-center ${isNarrow ? "justify-center px-2" : "justify-between px-4"}`}>
          <Link href="/" className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 bg-[#12422B] border border-[#D4A037]/50 flex items-center justify-center rounded-lg shrink-0">
              <Shield className="w-4 h-4 text-[#D4A037]" />
            </div>
            {!isNarrow && (
              <div className="min-w-0">
                <div className="font-display text-[15px] font-bold tracking-tight text-white leading-none">
                  PRISON<span className="text-[#D4A037]">360</span>
                </div>
                <div className="text-[9px] uppercase tracking-[0.14em] text-white/65 mt-1 truncate">
                  Voice Intelligence
                </div>
              </div>
            )}
          </Link>
          {!isMobile && !isNarrow && (
            <button
              onClick={() => setCollapsed(true)}
              className="p-1 text-white/70 hover:text-white rounded-md"
              title="Collapse sidebar"
              aria-label="Collapse sidebar"
            >
              <PanelLeftClose className="w-4 h-4" />
            </button>
          )}
        </div>

        {/* Navigation Groups */}
        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5" aria-label="Primary navigation">
          {GROUP_ORDER.map((group) => {
            const items = visibleItems.filter((i) => i.group === group);
            if (items.length === 0) return null;
            return (
              <div key={group}>
                {!isNarrow && (
                  <div className="px-2.5 pb-1.5 text-[10px] font-bold uppercase tracking-[0.14em] text-white/50">
                    {uiLang === "kn" ? (KN_NAV_LABELS[group] || group) : group}
                  </div>
                )}
                <div className="space-y-1">
                  {items.map((item) => {
                    const isActive = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
                    const Icon = item.icon;
                    const displayLabel = uiLang === "kn" ? (KN_NAV_LABELS[item.label] || item.label) : item.label;
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        onClick={() => setMobileOpen(false)}
                        title={isNarrow ? displayLabel : undefined}
                        className={`flex items-center ${isNarrow ? "justify-center px-2" : "gap-2.5 px-3"} py-2 text-[13px] rounded-lg transition-colors ${
                          isActive
                            ? "bg-[#138A50] text-white font-semibold shadow-sm border-l-2 border-[#D4A037]"
                            : "text-white/80 hover:bg-[#12422B] hover:text-white"
                        }`}
                      >
                        <Icon className={`w-4 h-4 shrink-0 ${isActive ? "text-[#D4A037]" : "text-white/65"}`} />
                        {!isNarrow && <span className="truncate">{displayLabel}</span>}
                      </Link>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </nav>

        {/* Expand button when collapsed */}
        {isNarrow && (
          <div className="px-2 pb-2 flex justify-center">
            <button
              onClick={() => setCollapsed(false)}
              className="p-2 text-white/70 hover:text-white rounded-md"
              title="Expand sidebar"
              aria-label="Expand sidebar"
            >
              <PanelLeftOpen className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Session Footer */}
        <div className="border-t border-[#14432D]">
          {!isNarrow && (
            <div className="px-4 py-2 text-[10.5px] text-center font-medium text-[#D4A037] tracking-wide bg-[#072115] border-b border-[#14432D]">
              Secure • Monitor • Ensure
            </div>
          )}
          <div className={`p-3 flex items-center ${isNarrow ? "justify-center" : "justify-between gap-2"}`}>
            {!isNarrow && (
              <div className="min-w-0">
                <div className="text-[12.5px] font-medium text-white truncate">{user.full_name}</div>
                <div className="text-[10.5px] text-white/65 font-mono truncate">
                  {user.role.code}
                </div>
              </div>
            )}
            <button
              onClick={() => {
                logout();
                router.push("/login");
              }}
              title="Sign out"
              aria-label="Sign out"
              className="p-1.5 text-white/70 hover:text-[#FCA5A5] hover:bg-[#12422B] rounded-md transition-colors shrink-0"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="min-h-screen flex bg-canvas text-ink">
      {/* Desktop persistent collapsible sidebar */}
      <aside className={`hidden lg:block fixed inset-y-0 left-0 z-30 transition-all duration-200 ${collapsed ? "w-[64px]" : "w-[238px]"}`}>
        {sidebarContent(false)}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-[248px] h-full shadow-2xl relative z-10">{sidebarContent(true)}</div>
          <div className="flex-1 bg-black/70" onClick={() => setMobileOpen(false)} />
          <button
            onClick={() => setMobileOpen(false)}
            className="fixed top-3 right-3 z-20 p-2 bg-canvas-surface border border-canvas-border text-ink rounded-sm"
            aria-label="Close navigation"
          >
            <X className="w-5 h-5" />
          </button>
        </div>
      )}

      {/* Main Content */}
      <div className={`flex-1 flex flex-col min-w-0 transition-all duration-200 ${collapsed ? "lg:pl-[64px]" : "lg:pl-[238px]"}`}>
        {/* Top institutional header bar */}
        <header className="h-16 bg-[#064E32] text-white border-b border-[#14432D] sticky top-0 z-20 px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-1.5 text-white/80 hover:text-white border border-white/20 rounded-md"
              aria-label="Open navigation"
            >
              <Menu className="w-4 h-4" />
            </button>
            <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-[12.5px] min-w-0 truncate">
              <span className="text-[#D4A037] font-semibold hidden sm:inline">PRISON360</span>
              {crumbs.map((c, idx) => (
                <React.Fragment key={`${c}-${idx}`}>
                  <ChevronRight className="w-3.5 h-3.5 text-white/50 shrink-0 hidden sm:inline" />
                  <span className={idx === crumbs.length - 1 ? "font-semibold text-white truncate" : "text-white/75 truncate"}>
                    {c}
                  </span>
                </React.Fragment>
              ))}
            </nav>
          </div>
          <div className="flex items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={toggleUiLang}
              title="Switch interface language (English / ಕನ್ನಡ)"
              className="px-2.5 py-1 text-[11.5px] font-medium rounded-md border border-white/25 bg-[#0B2E1E] text-white hover:border-[#D4A037]"
            >
              {uiLang === "kn" ? "ಕನ್ನಡ | EN" : "EN | ಕನ್ನಡ"}
            </button>
            {canViewAlerts && (
              <button
                type="button"
                onClick={() => setSoundMuted((m) => !m)}
                title={soundMuted ? "Unmute alert sound" : "Mute alert sound"}
                aria-label={soundMuted ? "Unmute alert sound" : "Mute alert sound"}
                className="inline-flex items-center gap-1 px-2.5 py-1 text-[11.5px] rounded-md border border-white/25 bg-[#0B2E1E] text-white hover:border-[#D4A037]"
              >
                {soundMuted ? <VolumeX className="w-3.5 h-3.5 text-[#FCA5A5]" /> : <Volume2 className="w-3.5 h-3.5 text-[#86EFAC]" />}
                <span className="hidden md:inline">{soundMuted ? "Muted" : "Sound On"}</span>
              </button>
            )}
            <span
              title={user.full_name}
              className="inline-flex items-center justify-center w-7 h-7 rounded-full bg-[#138A50] border border-[#D4A037]/60 text-[11px] font-bold text-white"
            >
              {userInitials}
            </span>
            <span className="hidden sm:inline-flex items-center gap-1.5 text-[11.5px] px-2.5 py-1 rounded-md bg-[#7F1D1D]/90 border border-[#FCA5A5]/40 text-white font-medium">
              <ShieldAlert className="w-3.5 h-3.5 text-[#FDE68A]" />
              Human Verification Required
            </span>
          </div>
        </header>

        <main className="flex-1 px-4 sm:px-6 lg:px-8 py-7 max-w-[1440px] w-full mx-auto">
          {children}
        </main>

        {popupAlert && (
          <div
            role="alert"
            className="fixed bottom-5 right-5 z-50 w-96 max-w-[calc(100vw-2.5rem)] bg-white border-2 border-critical rounded-xl shadow-xl p-4 space-y-2.5"
          >
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <PriorityBadge priority={popupAlert.priority} />
                <span className="text-[11.5px] font-semibold text-[#17231D]">{popupAlert.category_name}</span>
              </div>
              <button
                type="button"
                onClick={() => setPopupAlert(null)}
                aria-label="Dismiss alert pop-up"
                className="text-ink-tertiary hover:text-ink"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="text-[11.5px] font-mono text-[#68756D]">
              Ref: {popupAlert.recording_id || popupAlert.live_session_id || popupAlert.alert_code} · @ {formatDuration(popupAlert.timestamp_sec)}
            </div>
            <div className="text-[13px] font-semibold text-ink">{popupAlert.summary}</div>
            <p className="text-[12px] text-ink-secondary line-clamp-2">“{popupAlert.excerpt}”</p>
            <div className="flex items-center justify-between gap-2 pt-1">
              <button
                type="button"
                onClick={() => setSoundMuted((m) => !m)}
                className="inline-flex items-center gap-1 text-[11.5px] text-[#68756D] hover:text-[#17231D]"
              >
                {soundMuted ? <VolumeX className="w-3.5 h-3.5" /> : <Volume2 className="w-3.5 h-3.5" />}
                {soundMuted ? "Unmute" : "Mute"}
              </button>
              <Link
                href={`/alerts?id=${encodeURIComponent(popupAlert.id)}`}
                onClick={() => setPopupAlert(null)}
                className="px-3.5 py-1.5 text-[12px] font-semibold bg-[#064E32] hover:bg-[#138A50] text-white rounded-md"
              >
                Review
              </Link>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
