"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BarChart3,
  Bell,
  ChevronRight,
  ClipboardCheck,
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
  X,
} from "lucide-react";
import { useAuth } from "@/lib/auth";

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
  { href: "/annotations", label: "Annotation Studio", icon: ClipboardCheck, group: "Intelligence", permission: "annotations:view" },
  { href: "/prisoners", label: "Prisoner Management", icon: Users, group: "Governance", permission: "prisoners:view" },
  { href: "/evidence", label: "Evidence Vault", icon: FolderLock, group: "Governance", permission: "evidence:view" },
  { href: "/reports", label: "Reports", icon: BarChart3, group: "Governance", permission: "reports:view" },
  { href: "/admin", label: "Administration", icon: Settings, group: "Governance", permission: "*" },
  { href: "/audit-logs", label: "Audit Logs", icon: ScrollText, group: "Governance", permission: "audit:view" },
];

const GROUP_ORDER: Array<NavItem["group"]> = ["Operations", "Intelligence", "Governance"];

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

  const visibleItems = useMemo(
    () => NAV_ITEMS.filter((item) => !item.permission || hasPermission(item.permission)),
    [hasPermission]
  );

  const crumbs = useMemo(() => routeBreadcrumb(pathname), [pathname]);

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
      <div className="flex flex-col h-full bg-white border-r border-canvas-border text-ink">
        {/* Brand */}
        <div className={`h-14 border-b border-canvas-border flex items-center ${isNarrow ? "justify-center px-2" : "justify-between px-4"}`}>
          <Link href="/" className="flex items-center gap-2.5 min-w-0">
            <div className="w-7 h-7 bg-[#FAF6E6] border border-[#E2DCC5] flex items-center justify-center rounded-sm shrink-0">
              <Shield className="w-4 h-4 text-[#4A5D3F]" />
            </div>
            {!isNarrow && (
              <div className="min-w-0">
                <div className="font-display text-[15px] font-bold tracking-tight text-[#36462E] leading-none">
                  PRISON<span className="text-[#647A56]">360</span>
                </div>
                <div className="text-[9.5px] uppercase tracking-[0.14em] text-ink-tertiary mt-1 truncate">
                  Voice Intelligence
                </div>
              </div>
            )}
          </Link>
          {!isMobile && !isNarrow && (
            <button
              onClick={() => setCollapsed(true)}
              className="p-1 text-ink-tertiary hover:text-ink rounded-sm"
              title="Collapse sidebar"
              aria-label="Collapse sidebar"
            >
              <PanelLeftClose className="w-4 h-4" />
            </button>
          )}
        </div>

        {/* Navigation Groups */}
        <nav className="flex-1 overflow-y-auto px-2.5 py-4 space-y-5" aria-label="Primary navigation">
          {GROUP_ORDER.map((group) => {
            const items = visibleItems.filter((i) => i.group === group);
            if (items.length === 0) return null;
            return (
              <div key={group}>
                {!isNarrow && (
                  <div className="px-2.5 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-ink-tertiary">
                    {group}
                  </div>
                )}
                <div className="space-y-0.5">
                  {items.map((item) => {
                    const isActive = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
                    const Icon = item.icon;
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        onClick={() => setMobileOpen(false)}
                        title={isNarrow ? item.label : undefined}
                        className={`flex items-center ${isNarrow ? "justify-center px-2" : "gap-2.5 px-2.5"} py-2 text-[13px] rounded-sm transition-colors ${
                          isActive
                            ? "bg-[#FAF6E6] text-[#36462E] font-semibold border-l-2 border-[#4A5D3F]"
                            : "text-[#525E49] hover:bg-[#FAF6E6]/60 hover:text-[#1D2418] border-l-2 border-transparent"
                        }`}
                      >
                        <Icon className={`w-4 h-4 shrink-0 ${isActive ? "text-[#4A5D3F]" : "text-[#7D8873]"}`} />
                        {!isNarrow && <span className="truncate">{item.label}</span>}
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
              className="p-2 text-ink-tertiary hover:text-ink rounded-sm"
              title="Expand sidebar"
              aria-label="Expand sidebar"
            >
              <PanelLeftOpen className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Session Footer */}
        <div className={`border-t border-canvas-border p-3 flex items-center ${isNarrow ? "justify-center" : "justify-between gap-2"}`}>
          {!isNarrow && (
            <div className="min-w-0">
              <div className="text-[12.5px] font-medium text-ink truncate">{user.full_name}</div>
              <div className="text-[10.5px] text-ink-tertiary font-mono truncate">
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
            className="p-1.5 text-ink-tertiary hover:text-critical-dark hover:bg-canvas-subtle rounded-sm transition-colors shrink-0"
          >
            <LogOut className="w-4 h-4" />
          </button>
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
        {/* Top institutional breadcrumb & facility bar */}
        <header className="h-14 bg-canvas-surface border-b border-canvas-border sticky top-0 z-20 px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-1.5 text-ink-secondary hover:text-ink border border-canvas-border rounded-sm"
              aria-label="Open navigation"
            >
              <Menu className="w-4 h-4" />
            </button>
            <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-[12.5px] min-w-0 truncate">
              <span className="text-ink-tertiary hidden sm:inline">PRISON360</span>
              {crumbs.map((c, idx) => (
                <React.Fragment key={`${c}-${idx}`}>
                  <ChevronRight className="w-3.5 h-3.5 text-ink-tertiary shrink-0 hidden sm:inline" />
                  <span className={idx === crumbs.length - 1 ? "font-medium text-ink truncate" : "text-ink-secondary truncate"}>
                    {c}
                  </span>
                </React.Fragment>
              ))}
            </nav>
          </div>
          <div className="flex items-center gap-3 shrink-0">
            <span className="hidden md:inline-flex items-center gap-1.5 text-[11px] font-mono px-2.5 py-1 bg-canvas-subtle border border-canvas-border rounded-sm text-ink-secondary">
              {user.facility || "Global Scope"}
            </span>
            <span className="hidden sm:inline text-[11px] text-amberx font-medium tracking-wide">
              Human Verification Required
            </span>
          </div>
        </header>

        <main className="flex-1 px-4 sm:px-6 lg:px-8 py-7 max-w-[1440px] w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
