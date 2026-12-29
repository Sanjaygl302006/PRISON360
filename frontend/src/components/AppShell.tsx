"use client";

<<<<<<< HEAD
import React, { useEffect, useMemo, useRef, useState } from "react";
=======
import React, { useCallback, useEffect, useRef, useState } from "react";
>>>>>>> upstream/main
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BarChart3,
  Bell,
  CalendarCheck,
  CheckCheck,
  ClipboardCheck,
  ClipboardList,
  Database,
  FileAudio,
  FileText,
  FolderLock,
  LayoutDashboard,
  LogOut,
  Menu,
  Radio,
  ScrollText,
  Settings,
  ShieldAlert,
  Sparkles,
  User,
  UserCheck,
  Users,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import { apiFetch, WS_BASE } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { getStoredToken, WS_BASE } from "@/lib/api";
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
  { href: "/recordings", label: "Recorded Audio", icon: FileAudio, group: "Operations", permission: "recordings:view" },

  // Visits & Duty Allotment (PR #1)
  { href: "/visits", label: "Visit Dashboard", icon: CalendarCheck, group: "Visits & Duty", roles: ["SUPER_ADMIN", "ADMIN"] },
  { href: "/visits/allot", label: "Book Visit (Allotment)", icon: ClipboardList, group: "Visits & Duty", roles: ["SUPER_ADMIN", "ADMIN"] },
  { href: "/visits/records", label: "Records & Shifts", icon: Database, group: "Visits & Duty", roles: ["SUPER_ADMIN", "ADMIN"] },
  { href: "/constable", label: "My Visit Assignments", icon: UserCheck, group: "Visits & Duty", roles: ["CONSTABLE"] },

  // Intelligence
  { href: "/intelligence", label: "AI Intelligence", icon: Sparkles, group: "Intelligence", roles: ["SUPER_ADMIN", "ADMIN", "PRISON_ADMIN", "MONITORING_OFFICER", "CASE_OFFICER", "SUPERVISOR", "OFFICER", "AUDITOR"] },
  { href: "/alerts", label: "AI Alerts", icon: Bell, group: "Intelligence", permission: "alerts:view" },
  { href: "/incidents", label: "Case Management", icon: ShieldAlert, group: "Intelligence", permission: "incidents:view" },
  { href: "/transcripts", label: "Transcript Explorer", icon: FileText, group: "Intelligence", permission: "recordings:view" },
  { href: "/annotations", label: "Annotation Studio", icon: ClipboardCheck, group: "Intelligence", permission: "annotations:view" },

  // Governance
  { href: "/prisoners", label: "Prisoner Management", icon: Users, group: "Governance", permission: "prisoners:view" },
  { href: "/evidence", label: "Evidence Vault", icon: FolderLock, group: "Governance", permission: "evidence:view" },
  { href: "/reports", label: "Reports", icon: BarChart3, group: "Governance", permission: "reports:view" },
  { href: "/admin", label: "Administration", icon: Settings, group: "Governance", permission: "*" },
  { href: "/audit-logs", label: "Audit Logs", icon: ScrollText, group: "Governance", permission: "audit:view" },
];

<<<<<<< HEAD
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

=======
>>>>>>> upstream/main
export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, token, loading, logout, hasPermission } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
<<<<<<< HEAD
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
=======
>>>>>>> upstream/main

  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [notifOpen, setNotifOpen] = useState(false);
  const [toast, setToast] = useState<NotificationItem | null>(null);
  const [pushPerm, setPushPerm] = useState<string>("unsupported");
  const swRegRef = useRef<ServiceWorkerRegistration | null>(null);
  const reconnectAttemptRef = useRef(0);
  const seenIdsRef = useRef<Set<string>>(new Set());
  const initialLoadedRef = useRef(false);

  const triggerPopup = useCallback((incoming: NotificationItem) => {
    setToast(incoming);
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
          .catch(() => {});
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
        .catch(() => {});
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
          const latestUnread = items.find((n) => !n.is_read);
          if (latestUnread) triggerPopup(latestUnread);
        } else {
          const newlyArrived = items.filter((n) => !n.is_read && !seenIdsRef.current.has(n.id));
          items.forEach((n) => seenIdsRef.current.add(n.id));
          if (newlyArrived.length > 0) triggerPopup(newlyArrived[0]);
        }
      })
      .catch(() => {});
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
        reconnectAttemptRef.current = 0;
        loadNotifications();
      };
      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data?.type === "notification" && data.notification) {
            const incoming: NotificationItem = data.notification;
            seenIdsRef.current.add(incoming.id);
            setNotifications((prev) => {
              if (prev.some((n) => n.id === incoming.id)) return prev;
              return [incoming, ...prev];
            });
            triggerPopup(incoming);
          }
        } catch {
          // ignore malformed messages
        }
      };
      ws.onclose = () => {
        if (closedByCleanup) return;
        const delay = Math.min(1000 * Math.pow(2, reconnectAttemptRef.current), 10000);
        reconnectAttemptRef.current += 1;
        reconnectTimer = setTimeout(connect, delay);
      };
    };

    connect();
    const pollTimer = setInterval(loadNotifications, 5000);
    return () => {
      closedByCleanup = true;
      clearInterval(pollTimer);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (ws) ws.close();
    };
  }, [token, user, loadNotifications]);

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

  if (loading || !user) {
    return (
      <div className="min-h-screen bg-[#F6F5EF] flex items-center justify-center">
        <div className="flex items-center gap-2.5 text-sm text-[#153523] font-medium">
          <Activity className="w-4 h-4 animate-pulse" />
          Loading PRISON360…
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

<<<<<<< HEAD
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
=======
  async function markAllRead() {
    try {
      await apiFetch("/notifications/read-all", { method: "POST" });
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
    } catch {
      // ignore
    }
  }

  const sidebarContent = () => (
    <div className="flex flex-col h-full bg-[#0F2418] text-[#E6ECE7] border-r border-[#1F3D2B] select-none">
      <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-4" aria-label="Primary navigation">
        {GROUP_ORDER.map((group) => {
          const items = visibleItems.filter((i) => i.group === group);
          if (items.length === 0) return null;
          return (
            <div key={group} className="space-y-0.5">
              <div className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-[#8FA896]">
                {group}
              </div>
              {items.map((item) => {
                const Icon = item.icon;
                const isActive =
                  item.href === "/"
                    ? pathname === "/"
                    : item.href === "/visits"
                      ? pathname === "/visits"
                      : pathname.startsWith(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileOpen(false)}
                    className={`flex items-center gap-2.5 px-3 py-2 text-[13px] rounded transition-colors ${
                      isActive
                        ? "bg-[#244934] text-white font-semibold border-l-2 border-[#E5B84B]"
                        : "text-[#D4E0D7] hover:bg-[#173323] hover:text-white border-l-2 border-transparent"
                    }`}
                  >
                    <Icon className={`w-4 h-4 shrink-0 ${isActive ? "text-[#E5B84B]" : "text-[#9FC0AA]"}`} />
                    <span className="truncate">{item.label}</span>
                  </Link>
                );
              })}
            </div>
          );
        })}
      </nav>

      {/* Bottom Karnataka Prisons Watchtower Graphic */}
      <div className="mt-auto border-t border-[#1D3B29] bg-[#0B1C12] relative overflow-hidden">
        <div className="relative">
          <img
            src="/images/sidebar-watchtower.png"
            alt="Karnataka Prisons Watchtower"
            className="w-full h-24 object-cover object-top block"
          />
          <div className="absolute inset-0 bg-gradient-to-b from-[#0F2418]/40 via-transparent to-[#0B1C12]" />
        </div>
        <div className="px-4 pb-3.5 -mt-2 relative z-10 text-center">
          <div className="font-display text-[14px] font-bold text-white tracking-tight">
            Karnataka Prisons
          </div>
          <div className="text-[10.5px] text-[#9BB2A2] tracking-wide mt-0.5">
            Security | Reform | Rehabilitation
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex flex-col bg-[#F6F5EF] text-ink">
      {/* Top Karnataka Prisons Header */}
      <header className="h-16 bg-[#0F2619] text-white border-b border-[#244A34] sticky top-0 z-40 px-4 sm:px-6 flex items-center justify-between gap-4">
        <div className="hidden md:block absolute right-48 top-0 h-full w-[520px] pointer-events-none select-none overflow-hidden">
          <img
            src="/images/header-prison-bg.png"
            alt=""
            className="w-full h-full object-cover object-center opacity-85"
          />
          <div className="absolute inset-0 bg-gradient-to-r from-[#0F2619] via-[#0F2619]/25 to-[#0F2619]" />
        </div>

        <div className="flex items-center gap-3.5 min-w-0 relative z-10">
          <button
            onClick={() => setMobileOpen(true)}
            className="lg:hidden p-1.5 text-[#D4E0D7] hover:text-white border border-[#2C553D] rounded"
            aria-label="Open navigation"
          >
            <Menu className="w-5 h-5" />
          </button>

          <Link href={roleCode === "CONSTABLE" ? "/constable" : "/"} className="flex items-center gap-2.5 min-w-0">
            <img
              src="/images/karnataka-emblem.png"
              alt="Government of Karnataka"
              className="w-11 h-9 object-contain shrink-0"
            />
            <div className="hidden sm:block leading-tight">
              <div className="text-[13px] font-semibold text-white tracking-tight">
                Government of Karnataka
              </div>
              <div className="text-[11px] text-[#B7C9BD]">Home Department – Prisons</div>
            </div>
          </Link>

          <div className="hidden sm:block h-8 w-px bg-[#2D543D] mx-1" />

          <div className="min-w-0">
            <div className="font-display text-[20px] font-extrabold tracking-tight leading-none">
              <span className="text-white">PRISON</span>
              <span className="text-[#E5B84B]">360</span>
            </div>
            <div className="text-[11px] text-[#C5D5CA] truncate mt-0.5 hidden md:block">
              Visit &amp; Constable Allotment Platform
            </div>
          </div>
        </div>

        {/* Right Header Controls */}
        <div className="flex items-center gap-3 shrink-0 relative z-20">
          {/* Notification Bell + Dropdown */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setNotifOpen((o) => !o)}
              className="relative p-2 text-[#DCE7DF] hover:text-white hover:bg-[#1E442E] rounded-full transition-colors"
              title="Notifications"
              aria-label="Notifications"
            >
              <Bell className="w-5 h-5" />
              {unreadCount > 0 && (
                <span className="absolute top-1 right-1 min-w-4 h-4 px-1 text-[10px] font-bold bg-[#C63838] text-white rounded-full flex items-center justify-center leading-none tabular-nums">
                  {unreadCount}
                </span>
              )}
            </button>

            {notifOpen && (
              <div className="absolute right-0 mt-2 w-80 sm:w-96 bg-white text-[#17231B] border border-[#DCD8C8] rounded-lg shadow-xl z-50 overflow-hidden">
                <div className="px-4 py-2.5 bg-[#153523] text-white flex items-center justify-between gap-2">
                  <span className="text-[13px] font-semibold">Notifications ({unreadCount} unread)</span>
                  <div className="flex items-center gap-2">
                    {pushPerm === "default" && (
                      <button
                        type="button"
                        onClick={enableBrowserPush}
                        className="px-2 py-0.5 text-[10.5px] font-semibold bg-[#E5B84B] text-[#0F2619] rounded"
                      >
                        Enable Push
                      </button>
                    )}
                    {unreadCount > 0 && (
                      <button
                        type="button"
                        onClick={markAllRead}
                        className="text-[11.5px] text-[#E5B84B] hover:underline inline-flex items-center gap-1"
                      >
                        <CheckCheck className="w-3.5 h-3.5" /> Mark all read
                      </button>
                    )}
                  </div>
                </div>
                <div className="max-h-80 overflow-y-auto divide-y divide-[#ECE9DC]">
                  {notifications.length === 0 ? (
                    <div className="p-5 text-center text-[12.5px] text-[#5B6B5E]">
                      No notifications yet.
                    </div>
                  ) : (
                    notifications.map((n) => (
                      <div
                        key={n.id}
                        className={`p-3 text-[12.5px] ${n.is_read ? "bg-white" : "bg-[#FAF6E6]"}`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="font-semibold text-[#14291D]">{n.title}</div>
                          {!n.is_read && (
                            <button
                              type="button"
                              onClick={() => markRead(n.id)}
                              className="text-[11px] font-semibold text-[#184029] hover:underline shrink-0"
                            >
                              Mark read
                            </button>
                          )}
                        </div>
                        <p className="text-[#4C5D52] mt-1 leading-snug">{n.message}</p>
                        <div className="text-[10.5px] text-[#728075] mt-1">
                          {new Date(n.created_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })} IST
                        </div>
                      </div>
                    ))
                  )}
>>>>>>> upstream/main
                </div>
              </div>
            )}
          </div>

          <div className="flex items-center gap-2.5 pl-3 border-l border-[#2B513B]">
            <div className="w-8 h-8 rounded-full bg-[#244934] border border-[#4C775D] flex items-center justify-center text-[#E6ECE7]">
              <User className="w-4 h-4" />
            </div>
            <div className="hidden sm:block leading-tight">
              <div className="text-[12.5px] font-semibold text-white">{user.full_name}</div>
              <div className="text-[10.5px] text-[#B5C8BB]">{roleCode}</div>
            </div>
            <button
<<<<<<< HEAD
              onClick={() => setCollapsed(true)}
              className="p-1 text-white/70 hover:text-white rounded-md"
              title="Collapse sidebar"
              aria-label="Collapse sidebar"
=======
              type="button"
              onClick={() => {
                logout();
                router.replace("/login");
              }}
              title="Sign out"
              aria-label="Sign out"
              className="p-1.5 text-[#C5D5CA] hover:text-white hover:bg-[#1E442E] rounded transition-colors"
>>>>>>> upstream/main
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </header>

<<<<<<< HEAD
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
=======
      {/* Live Toast Popup */}
      {toast && (
        <div className="fixed bottom-4 right-4 z-50 max-w-sm bg-[#153523] text-white border border-[#E5B84B] rounded-lg shadow-2xl p-4">
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-2 text-[13px] font-bold text-[#E5B84B]">
              <Bell className="w-4 h-4 shrink-0" />
              <span>{toast.title}</span>
            </div>
            <button type="button" onClick={() => setToast(null)} className="text-[#C5D5CA] hover:text-white">
              <X className="w-4 h-4" />
            </button>
          </div>
          <p className="text-[12.5px] text-[#E6ECE7] mt-1.5 leading-snug">{toast.message}</p>
        </div>
      )}
>>>>>>> upstream/main

      <div className="flex-1 flex min-w-0">
        <aside className="hidden lg:block w-[248px] shrink-0 sticky top-16 h-[calc(100vh-4rem)] z-30">
          {sidebarContent()}
        </aside>

        {mobileOpen && (
          <div className="fixed inset-0 z-50 lg:hidden flex">
            <div className="w-[252px] h-full shadow-2xl relative z-10">{sidebarContent()}</div>
            <div className="flex-1 bg-black/60" onClick={() => setMobileOpen(false)} />
            <button
<<<<<<< HEAD
              onClick={() => setCollapsed(false)}
              className="p-2 text-white/70 hover:text-white rounded-md"
              title="Expand sidebar"
              aria-label="Expand sidebar"
=======
              onClick={() => setMobileOpen(false)}
              className="fixed top-3 right-3 z-20 p-2 bg-[#0F2418] border border-[#2C553D] text-white rounded"
              aria-label="Close navigation"
>>>>>>> upstream/main
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        )}

<<<<<<< HEAD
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
=======
        <main className="flex-1 min-w-0 px-4 sm:px-6 lg:px-7 py-5 max-w-[1480px] w-full mx-auto">
>>>>>>> upstream/main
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
