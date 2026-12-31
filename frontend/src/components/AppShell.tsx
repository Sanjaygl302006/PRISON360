"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BarChart3,
  Bell,
  Bot,
  Building2,
  CalendarCheck,
  Camera,
  CheckCheck,
  ChevronRight,
  ClipboardCheck,
  ClipboardList,
  CloudOff,
  Database,
  Eye,
  FileAudio,
  FileText,
  FolderLock,
  LayoutDashboard,
  Layers,
  LogOut,
  Menu,
  Moon,
  Radio,
  Scale,
  ScrollText,
  Settings,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Sun,
  User,
  UserCheck,
  Users,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import { apiFetch, getStoredToken, WS_BASE } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDuration } from "@/lib/format";
import { PriorityBadge } from "@/components/Badges";
import type { AlertItem } from "@/types";

type NavGroup = "Visits & Duty" | "Operations" | "Intelligence" | "Governance";

interface NavItem {
  href: string;
  label: string;

  icon: React.ElementType;
  group: NavGroup;
  roles?: string[];
  permission?: string;
}

interface NotificationItem {
  id: string;
  user_id: string;
  assignment_id?: string | null;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

const GROUP_ORDER: NavGroup[] = ["Operations", "Visits & Duty", "Intelligence", "Governance"];

const NAV_ITEMS: NavItem[] = [
  // Operations
  { href: "/", label: "Overview", icon: LayoutDashboard, group: "Operations", roles: ["SUPER_ADMIN", "ADMIN", "PRISON_ADMIN", "RECORDS_OFFICER", "MONITORING_OFFICER", "CASE_OFFICER", "SUPERVISOR", "OFFICER", "AUDITOR", "ANNOTATOR"] },
  { href: "/live", label: "Live Monitoring", icon: Radio, group: "Operations", permission: "live:monitor" },
  { href: "/cameras", label: "CCTV & Cameras", icon: Camera, group: "Operations", permission: "live:monitor" },
  { href: "/recordings", label: "Recorded Audio", icon: FileAudio, group: "Operations", permission: "recordings:view" },
  { href: "/offline", label: "Offline Drafts", icon: CloudOff, group: "Operations", permission: "recordings:view" },

  // Visits & Duty Allotment (PR #1)
  { href: "/visits", label: "Visit Dashboard", icon: CalendarCheck, group: "Visits & Duty", roles: ["SUPER_ADMIN", "ADMIN"] },
  { href: "/visits/allot", label: "Book Visit (Allotment)", icon: ClipboardList, group: "Visits & Duty", roles: ["SUPER_ADMIN", "ADMIN"] },
  { href: "/visits/records", label: "Records & Shifts", icon: Database, group: "Visits & Duty", roles: ["SUPER_ADMIN", "ADMIN"] },
  { href: "/constable", label: "My Visit Assignments", icon: UserCheck, group: "Visits & Duty", roles: ["CONSTABLE"] },

  // Intelligence
  { href: "/intelligence", label: "AI Intelligence", icon: Sparkles, group: "Intelligence", roles: ["SUPER_ADMIN", "ADMIN", "PRISON_ADMIN", "MONITORING_OFFICER", "CASE_OFFICER", "SUPERVISOR", "OFFICER", "AUDITOR"] },
  { href: "/intelligence/nlp", label: "NLP & Sentiment", icon: Sparkles, group: "Intelligence", permission: "recordings:view" },
  { href: "/video-intelligence", label: "Video Intelligence", icon: Eye, group: "Intelligence", permission: "alerts:view" },
  { href: "/unified-intelligence", label: "Unified A/V Intel", icon: Layers, group: "Intelligence", permission: "alerts:view" },
  { href: "/assistant", label: "AI Assistant", icon: Bot, group: "Intelligence", permission: "alerts:view" },
  { href: "/enterprise", label: "Enterprise Hub", icon: Layers, group: "Intelligence", permission: "recordings:view" },
  { href: "/alerts", label: "AI Alerts", icon: Bell, group: "Intelligence", permission: "alerts:view" },
  { href: "/incidents", label: "Case Management", icon: ShieldAlert, group: "Intelligence", permission: "incidents:view" },
  { href: "/transcripts", label: "Transcript Explorer", icon: FileText, group: "Intelligence", permission: "recordings:view" },
  { href: "/annotations", label: "Annotation Studio", icon: ClipboardCheck, group: "Intelligence", permission: "annotations:view" },

  // Governance
  { href: "/prisoners", label: "Prisoner Management", icon: Users, group: "Governance", permission: "prisoners:view" },
  { href: "/participants", label: "External Participants", icon: UserCheck, group: "Governance", permission: "recordings:view" },
  { href: "/evidence", label: "Evidence Vault", icon: FolderLock, group: "Governance", permission: "evidence:view" },
  { href: "/evidence/approvals", label: "Dual-Auth Approvals", icon: ShieldCheck, group: "Governance", permission: "evidence:view" },
  { href: "/reports", label: "Reports", icon: BarChart3, group: "Governance", permission: "reports:view" },
  { href: "/state-command", label: "State Command", icon: Building2, group: "Governance", permission: "reports:view" },
  { href: "/system-health", label: "System Health", icon: Activity, group: "Governance", permission: "prisons:manage" },
  { href: "/admin", label: "Administration", icon: Settings, group: "Governance", permission: "*" },
  { href: "/admin/recovery", label: "Disaster Recovery", icon: Database, group: "Governance", permission: "*" },
  { href: "/audit-logs", label: "Audit Logs", icon: ScrollText, group: "Governance", permission: "audit:view" },
];

const KN_NAV_LABELS: Record<string, string> = {
  Overview: "ಅವಲೋಕನ",
  "Live Monitoring": "ನೇರ ಮೇಲ್ವಿಚಾರಣೆ",
  "Recorded Audio": "ಧ್ವನಿಮುದ್ರಣಗಳು",
  "AI Intelligence": "AI ಬುದ್ಧಿಮತ್ತೆ",
  "AI Alerts": "AI ಎಚ್ಚರಿಕೆಗಳು",
  "Case Management": "ಪ್ರಕರಣ ನಿರ್ವಹಣೆ",
  "Transcript Explorer": "ಲಿಪಿ ಶೋಧಕ",
  "Prisoner Management": "ಕೈದಿ ನಿರ್ವಹಣೆ",
  "External Participants": "ಬಾಹ್ಯ ಭಾಗವಹಿಸುವವರು",
  "Evidence Vault": "ಸಾಕ್ಷ್ಯ ಸಂಗ್ರಹ",
  "Dual-Auth Approvals": "ದ್ವಿ-ಅಧಿಕಾರ ಅನುಮೋದನೆ",
  Reports: "ವರದಿಗಳು",
  Administration: "ಆಡಳಿತ",
  "Disaster Recovery": "ವಿಪತ್ತು ಪುನಃಸ್ಥಾಪನೆ",
  "NLP & Sentiment": "NLP ಮತ್ತು ಭಾವನೆ",
  "Enterprise Hub": "ಎಂಟರ್‌ಪ್ರೈಸ್ ಕೇಂದ್ರ",
  "Audit Logs": "ಲೆಕ್ಕಪರಿಶೋಧನೆ",
  Operations: "ಕಾರ್ಯಾಚರಣೆ",
  "Visits & Duty": "ಭೇಟಿ ಮತ್ತು ಕರ್ತವ್ಯ",
  "Visit Dashboard": "ಭೇಟಿ ಅವಲೋಕನ",
  "Book Visit (Allotment)": "ಭೇಟಿ ಬುಕಿಂಗ್",
  "Records & Shifts": "ದಾಖಲೆಗಳು ಮತ್ತು ಪಾಳಿ",
  "My Visit Assignments": "ನನ್ನ ಭೇಟಿ ಕರ್ತವ್ಯ",
  "Annotation Studio": "ಟಿಪ್ಪಣಿ ಸ್ಟುಡಿಯೋ",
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
  const { user, token, loading, logout, hasPermission } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [popupAlert, setPopupAlert] = useState<AlertItem | null>(null);
  const [wsStatus, setWsStatus] = useState<"CONNECTED" | "RECONNECTING" | "DISCONNECTED">("DISCONNECTED");
  const [unreadAlertCount, setUnreadAlertCount] = useState(0);
  const [soundMuted, setSoundMuted] = useState(() => {
    if (typeof window === "undefined") return false;
    return window.localStorage.getItem("prison360_alert_muted") === "true";
  });
  const toggleSoundMute = () => {
    setSoundMuted((prev) => {
      const next = !prev;
      if (typeof window !== "undefined") window.localStorage.setItem("prison360_alert_muted", String(next));
      return next;
    });
  };
  const [uiLang, setUiLang] = useState<"en" | "kn">(() => {
    if (typeof window === "undefined") return "en";
    return window.localStorage.getItem("prison360_ui_lang") === "kn" ? "kn" : "en";
  });
  const [darkMode, setDarkMode] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const saved = window.localStorage.getItem("prison360_theme") === "dark";
    setDarkMode(saved);
    document.documentElement.classList.toggle("dark", saved);
  }, []);

  const toggleDarkMode = () => {
    setDarkMode((prev) => {
      const next = !prev;
      if (typeof window !== "undefined") {
        window.localStorage.setItem("prison360_theme", next ? "dark" : "light");
        document.documentElement.classList.toggle("dark", next);
      }
      return next;
    });
  };

  const toggleUiLang = () => {
    setUiLang((prev) => {
      const next = prev === "en" ? "kn" : "en";
      if (typeof window !== "undefined") window.localStorage.setItem("prison360_ui_lang", next);
      return next;
    });
  };
  const mutedRef = useRef(false);
  const seenAlertsRef = useRef<Set<string>>(new Set());
  const seenEventIdsRef = useRef<Set<string>>(new Set());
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
          audioCtxRef.current.resume().catch(() => { });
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
          ctx.resume().catch(() => { });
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
    let heartbeatTimer: ReturnType<typeof setInterval> | null = null;
    let retryDelay = 2000;
    let stopped = false;

    const recoverUnreadAlerts = async () => {
      try {
        const list = await apiFetch<AlertItem[]>("/alerts?status=NEW&limit=20");
        if (!stopped && Array.isArray(list)) {
          setUnreadAlertCount(list.length);
          list.forEach((a) => seenAlertsRef.current.add(a.id));
        }
      } catch {
        // Ignore transient recovery failure
      }
    };

    const connect = () => {
      if (stopped) return;
      try {
        ws = new WebSocket(`${WS_BASE}/ws/alerts?token=${encodeURIComponent(token)}`);
        ws.onopen = () => {
          retryDelay = 2000;
          setWsStatus("CONNECTED");
          recoverUnreadAlerts();
          if (heartbeatTimer) clearInterval(heartbeatTimer);
          heartbeatTimer = setInterval(() => {
            if (ws && ws.readyState === WebSocket.OPEN) {
              ws.send(JSON.stringify({ type: "ping" }));
            }
          }, 25000);
        };
        ws.onmessage = (ev) => {
          try {
            const msg = JSON.parse(ev.data);
            if (msg?.type === "pong") return;
            if (msg?.event_id) {
              if (seenEventIdsRef.current.has(msg.event_id)) return;
              seenEventIdsRef.current.add(msg.event_id);
            }
            if ((msg?.event === "alert.created" || msg?.event_type === "ALERT_CREATED") && msg?.data) {
              const alert = msg.data as AlertItem;
              if (seenAlertsRef.current.has(alert.id)) return;
              seenAlertsRef.current.add(alert.id);
              setUnreadAlertCount((c) => c + 1);
              setPopupAlert(alert);
              playAlertSound(alert.priority);
              window.dispatchEvent(new CustomEvent("prison360:alert", { detail: alert }));
            } else if (msg?.event?.startsWith("alert.") && msg?.data) {
              recoverUnreadAlerts();
              window.dispatchEvent(new CustomEvent("prison360:alert_updated", { detail: msg.data }));
            }
          } catch {
            // Ignore malformed message
          }
        };
        ws.onclose = () => {
          if (heartbeatTimer) clearInterval(heartbeatTimer);
          if (!stopped) {
            setWsStatus("RECONNECTING");
            reconnectTimer = setTimeout(connect, retryDelay);
            retryDelay = Math.min(15000, retryDelay * 2);
          }
        };
      } catch {
        if (!stopped) {
          setWsStatus("RECONNECTING");
          reconnectTimer = setTimeout(connect, retryDelay);
          retryDelay = Math.min(15000, retryDelay * 2);
        }
      }
    };

    connect();
    return () => {
      stopped = true;
      setWsStatus("DISCONNECTED");
      if (heartbeatTimer) clearInterval(heartbeatTimer);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (ws) ws.close();
    };
  }, [canViewAlerts]);

  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [notifOpen, setNotifOpen] = useState(false);
  const [toast, setToast] = useState<NotificationItem | null>(null);
  const [pushPerm, setPushPerm] = useState<string>("unsupported");
  const swRegRef = useRef<ServiceWorkerRegistration | null>(null);
  const reconnectAttemptRef = useRef(0);
  const wsNotifConnectedRef = useRef(false);
  const seenIdsRef = useRef<Set<string>>(new Set());
  const initialLoadedRef = useRef(false);
  const soundMutedRef = useRef(soundMuted);
  useEffect(() => {
    soundMutedRef.current = soundMuted;
  }, [soundMuted]);

  const triggerPopup = useCallback((incoming: NotificationItem) => {
    setToast(incoming);
    if (soundMutedRef.current) return;
    if (typeof navigator !== "undefined" && "vibrate" in navigator) {
      try {
        navigator.vibrate([200, 100, 200]);
      } catch {
        // ignore
      }
    }
    if (typeof window !== "undefined" && "Notification" in window && Notification.permission === "granted") {
      if (swRegRef.current) {
        swRegRef.current
          .showNotification(incoming.title, {
            body: incoming.message,
            icon: "/images/karnataka-emblem.png",
            badge: "/images/karnataka-emblem.png",
          })
          .catch(() => { });
      } else {
        new Notification(incoming.title, { body: incoming.message, icon: "/images/karnataka-emblem.png" });
      }
    }
    setTimeout(() => {
      setToast((curr) => (curr?.id === incoming.id ? null : curr));
    }, 7000);
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    if ("Notification" in window) {
      setPushPerm(Notification.permission);
    }
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker
        .register("/sw.js")
        .then((reg) => {
          swRegRef.current = reg;
        })
        .catch(() => { });
    }
  }, []);

  async function enableBrowserPush() {
    if (typeof window === "undefined" || !("Notification" in window)) return;
    const perm = await Notification.requestPermission();
    setPushPerm(perm);
  }

  const loadNotifications = useCallback(() => {
    if (!token) return;
    apiFetch<NotificationItem[]>("/notifications")
      .then((list) => {
        const items = Array.isArray(list) ? list : [];
        setNotifications(items);
        if (!initialLoadedRef.current) {
          initialLoadedRef.current = true;
          items.forEach((n) => seenIdsRef.current.add(n.id));
        } else {
          const newlyArrived = items.filter((n) => !n.is_read && !seenIdsRef.current.has(n.id));
          items.forEach((n) => seenIdsRef.current.add(n.id));
          if (newlyArrived.length > 0) triggerPopup(newlyArrived[0]);
        }
      })
      .catch(() => { });
  }, [token, triggerPopup]);

  useEffect(() => {
    if (!loading && !user && pathname !== "/login") {
      router.replace("/login");
    } else if (!loading && user && pathname === "/") {
      const role = (user.role?.code || "").toUpperCase();
      if (role === "CONSTABLE") router.replace("/constable");
    }
  }, [loading, user, pathname, router]);

  // Initial fetch + auto-reconnecting WebSocket for live notifications
  useEffect(() => {
    if (!token || !user) return;
    loadNotifications();

    let ws: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let closedByCleanup = false;

    const connect = () => {
      if (closedByCleanup) return;
      ws = new WebSocket(`${WS_BASE}/ws/notifications?token=${encodeURIComponent(token)}`);
      ws.onopen = () => {
        wsNotifConnectedRef.current = true;
        reconnectAttemptRef.current = 0;
        loadNotifications();
      };
      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data?.type === "notification" && data.notification) {
            const incoming: NotificationItem = data.notification;
            const alreadySeen = seenIdsRef.current.has(incoming.id);
            seenIdsRef.current.add(incoming.id);
            setNotifications((prev) => {
              if (prev.some((n) => n.id === incoming.id)) return prev;
              return [incoming, ...prev];
            });
            if (!alreadySeen) triggerPopup(incoming);
          }
        } catch {
          // ignore malformed messages
        }
      };
      ws.onclose = () => {
        wsNotifConnectedRef.current = false;
        if (closedByCleanup) return;
        const delay = Math.min(1000 * Math.pow(2, reconnectAttemptRef.current), 10000);
        reconnectAttemptRef.current += 1;
        reconnectTimer = setTimeout(connect, delay);
      };
    };

    connect();
    // Fallback poll every 60s only when WebSocket is disconnected and tab is visible
    const pollTimer = setInterval(() => {
      if (!wsNotifConnectedRef.current && (typeof document === "undefined" || !document.hidden)) {
        loadNotifications();
      }
    }, 60000);
    return () => {
      closedByCleanup = true;
      wsNotifConnectedRef.current = false;
      clearInterval(pollTimer);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (ws) ws.close();
    };
  }, [token, user?.id, loadNotifications]);

  const userInitials = useMemo(() => {
    if (!user?.full_name) return "OP";
    return user.full_name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((p) => p[0].toUpperCase())
      .join("");
  }, [user]);

  const crumbs = useMemo(() => {
    const item = NAV_ITEMS.find((n) => (n.href === "/" ? pathname === "/" : pathname.startsWith(n.href)));
    if (item) return [item.group, item.label];
    const parts = pathname.split("/").filter(Boolean);
    return parts.length > 0 ? parts.map((p) => p.charAt(0).toUpperCase() + p.slice(1)) : ["Overview"];
  }, [pathname]);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mobileOpen]);

  if (pathname === "/login") {
    return <>{children}</>;
  }

  if (loading || !user) {
    return (
      <div className="min-h-screen bg-[#F6F5EF] flex items-center justify-center">
        <div className="flex items-center gap-2.5 text-sm text-[#153523] font-medium">
          <Activity className="w-4 h-4 animate-pulse" />
          Loading Prison Voice Intelligence…
        </div>
      </div>
    );
  }

  const roleCode = (user.role?.code || "").toUpperCase();
  const visibleItems = NAV_ITEMS.filter((item) => {
    if (item.roles && !item.roles.includes(roleCode)) return false;
    if (item.permission && !hasPermission(item.permission)) return false;
    return true;
  });
  const unreadCount = notifications.filter((n) => !n.is_read).length;

  async function markRead(id: string) {
    try {
      await apiFetch(`/notifications/${id}/read`, { method: "POST" });
      setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
    } catch {
      // ignore
    }
  }

  const sidebarContent = (isMobile = false) => {
    const isNarrow = !isMobile && collapsed;
    return (
      <div className="flex flex-col h-full bg-gradient-to-b from-[#0A1931] via-[#0B2244] to-[#08152B] text-white border-r border-[#173056]">
        {/* Brand */}
        <div className={`h-16 border-b border-white/10 flex items-center ${isNarrow ? "justify-center px-2" : "justify-between px-4"}`}>
          <Link href="/" className="flex items-center gap-2.5 min-w-0">
            <div className="w-9 h-9 bg-[#1D4ED8]/25 border border-[#60A5FA]/40 flex items-center justify-center rounded-xl shrink-0">
              <Scale className="w-4 h-4 text-[#60A5FA]" />
            </div>
            {!isNarrow && (
              <div className="min-w-0">
                <div className="font-display text-[14px] font-bold tracking-tight text-white leading-none">
                  Prison Voice <span className="text-[#60A5FA]">AI</span>
                </div>
                <div className="text-[10px] text-slate-300 mt-1 truncate">
                  Video &amp; Threat Detection
                </div>
              </div>
            )}
          </Link>
          {!isMobile && (
            <button
              onClick={() => setCollapsed((c) => !c)}
              className="p-1 text-white/70 hover:text-white rounded-md"
              title={isNarrow ? "Expand sidebar" : "Collapse sidebar"}
              aria-label={isNarrow ? "Expand sidebar" : "Collapse sidebar"}
            >
              {isNarrow ? <ChevronRight className="w-4 h-4" /> : <X className="w-4 h-4" />}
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
                        aria-current={isActive ? "page" : undefined}
                        onClick={() => setMobileOpen(false)}
                        title={isNarrow ? displayLabel : undefined}
                        className={`flex items-center ${isNarrow ? "justify-center px-2" : "gap-2.5 px-3"} py-2 text-[13px] rounded-lg transition-colors ${isActive
                            ? "bg-gradient-to-r from-[#1D4ED8] to-[#2563EB] text-white font-semibold shadow-md"
                            : "text-slate-300 hover:bg-white/10 hover:text-white"
                          }`}
                      >
                        <Icon className={`w-4 h-4 shrink-0 ${isActive ? "text-white" : "text-slate-400"}`} />
                        {!isNarrow && <span className="truncate">{displayLabel}</span>}
                      </Link>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </nav>

        {/* Session Footer */}
        <div className="border-t border-white/10">
          {!isNarrow && (
            <div className="mx-3 mt-3 mb-2 px-3 py-1.5 rounded-lg text-[10.5px] text-center font-medium text-[#86EFAC] tracking-wide bg-[#064E32]/70 border border-[#34D399]/30">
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
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:px-3 focus:py-2 focus:bg-[#064E32] focus:text-white focus:rounded-md focus:text-xs focus:font-semibold"
      >
        Skip to main content
      </a>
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
        <header className="h-14 bg-white text-ink border-b border-canvas-border sticky top-0 z-20 px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-1.5 text-ink-secondary hover:text-ink border border-canvas-border rounded-md"
              aria-label="Open navigation"
            >
              <Menu className="w-4 h-4" />
            </button>
            <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-[12.5px] min-w-0 truncate">
              <span className="text-[#1D4ED8] font-semibold hidden sm:inline">Prison Voice AI</span>
              {crumbs.map((c, idx) => (
                <React.Fragment key={`${c}-${idx}`}>
                  <ChevronRight className="w-3.5 h-3.5 text-ink-tertiary shrink-0 hidden sm:inline" />
                  <span className={idx === crumbs.length - 1 ? "font-semibold text-ink truncate" : "text-ink-secondary truncate"}>
                    {c}
                  </span>
                </React.Fragment>
              ))}
            </nav>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={toggleDarkMode}
              title={darkMode ? "Switch to light mode" : "Switch to dark mode"}
              aria-label={darkMode ? "Switch to light mode" : "Switch to dark mode"}
              className="p-1.5 rounded-full border border-canvas-border bg-canvas-subtle text-ink-secondary hover:text-ink"
            >
              {darkMode ? <Sun className="w-3.5 h-3.5 text-[#D97706]" /> : <Moon className="w-3.5 h-3.5" />}
            </button>
            <button
              type="button"
              onClick={toggleUiLang}
              title="Switch interface language (English / ಕನ್ನಡ)"
              className="px-3 py-1 text-[11.5px] font-medium rounded-full border border-canvas-border bg-canvas-subtle text-ink hover:border-[#1D4ED8]"
            >
              {uiLang === "kn" ? "ಕನ್ನಡ | EN" : "EN | ಕನ್ನಡ"}
            </button>
            {canViewAlerts && (
              <>
                <Link
                  href="/alerts"
                  title={`Alerts stream: ${wsStatus}`}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 text-[11.5px] rounded-full border border-canvas-border bg-canvas-subtle text-ink hover:border-[#1D4ED8]"
                >
                  <span
                    className={`w-2 h-2 rounded-full ${wsStatus === "CONNECTED" ? "bg-[#22C55E]" : wsStatus === "RECONNECTING" ? "bg-[#FBBF24] animate-pulse" : "bg-[#EF4444]"
                      }`}
                  />
                  <Bell className="w-3.5 h-3.5 text-[#1D4ED8]" />
                  {unreadAlertCount > 0 && (
                    <span className="px-1.5 py-0.2 rounded-full bg-[#DC2626] text-white text-[10px] font-bold tabular-nums">
                      {unreadAlertCount}
                    </span>
                  )}
                </Link>
                <button
                  type="button"
                  onClick={toggleSoundMute}
                  title={soundMuted ? "Unmute alert sound" : "Mute alert sound"}
                  aria-label={soundMuted ? "Unmute alert sound" : "Mute alert sound"}
                  className="inline-flex items-center gap-1 px-2.5 py-1 text-[11.5px] rounded-full border border-canvas-border bg-canvas-subtle text-ink hover:border-[#1D4ED8]"
                >
                  {soundMuted ? <VolumeX className="w-3.5 h-3.5 text-[#DC2626]" /> : <Volume2 className="w-3.5 h-3.5 text-[#1D4ED8]" />}
                  <span className="hidden md:inline">{soundMuted ? "Muted" : "Sound On"}</span>
                </button>
              </>
            )}
            <span
              title={user.full_name}
              className="inline-flex items-center justify-center w-8 h-8 rounded-full bg-[#138A50] text-[11px] font-bold text-white shadow-sm"
            >
              {userInitials}
            </span>
          </div>
        </header>

        <main id="main-content" tabIndex={-1} className="flex-1 px-4 sm:px-6 lg:px-8 py-7 max-w-[1440px] w-full mx-auto focus:outline-none">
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
