"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, ArrowRight, Lock, Shield, UserPlus } from "lucide-react";
import { apiFetch, setStoredToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();
  const [setupRequired, setSetupRequired] = useState(false);
  const [checking, setChecking] = useState(true);

  const [fullName, setFullName] = useState("");
  const [facility, setFacility] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    apiFetch<{ setup_required: boolean }>("/auth/setup-status")
      .then((res) => setSetupRequired(Boolean(res.setup_required)))
      .catch(() => setSetupRequired(false))
      .finally(() => setChecking(false));
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      if (setupRequired) {
        const res = await apiFetch<{ access_token: string }>("/auth/setup", {
          method: "POST",
          body: JSON.stringify({
            email,
            password,
            full_name: fullName,
            facility: facility || "Unassigned",
            role_code: "ADMIN",
          }),
        });
        setStoredToken(res.access_token);
        window.location.href = "/";
      } else {
        await login(email, password);
        router.push("/");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-12 bg-canvas text-ink">
      {/* Left Institutional Brand Column — Clean Soft Sand + Olive */}
      <div className="lg:col-span-5 bg-[#FAF6E6] text-[#1D2418] border-b lg:border-b-0 lg:border-r border-[#E2DCC5] p-8 sm:p-12 lg:p-14 flex flex-col justify-between">
        <div>
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 bg-white border border-[#D4CCB0] flex items-center justify-center rounded-sm">
              <Shield className="w-5 h-5 text-[#4A5D3F]" />
            </div>
            <div>
              <div className="font-display text-xl font-bold tracking-tight text-[#36462E] leading-none">
                PRISON<span className="text-[#647A56]">360</span>
              </div>
              <div className="text-[10px] uppercase tracking-[0.16em] text-[#5B6B51] mt-1">
                Voice Intelligence Platform
              </div>
            </div>
          </div>

          <h1 className="mt-12 lg:mt-20 text-3xl sm:text-[38px] font-display font-bold leading-[1.14] tracking-tight text-[#36462E]">
            Listen. Understand.
            <br />
            Detect. <span className="text-[#647A56]">Verify.</span>
          </h1>
          <p className="mt-5 text-[14px] leading-relaxed text-[#4A5643] max-w-md">
            Operational voice intelligence for authorised prison communication
            screening, multilingual transcription, contextual review suggestions,
            and auditable evidence management.
          </p>

          <div className="mt-10 pt-8 border-t border-[#E2DCC5] grid grid-cols-2 gap-6 text-[12px]">
            <div>
              <div className="text-[#36462E] font-semibold uppercase tracking-wider text-[10px]">
                Human Verification
              </div>
              <p className="mt-1.5 text-[#5B6B51] leading-relaxed">
                AI flags are preliminary indicators requiring authorised officer review.
              </p>
            </div>
            <div>
              <div className="text-[#36462E] font-semibold uppercase tracking-wider text-[10px]">
                Accountable Access
              </div>
              <p className="mt-1.5 text-[#5B6B51] leading-relaxed">
                Scoped role permissions, SHA-256 evidence hashing, and audit logs.
              </p>
            </div>
          </div>
        </div>

        <div className="mt-12 text-[11px] text-[#737F69]">
          Authorised Personnel Only · All Access Is Audited
        </div>
      </div>

      {/* Right Sign-In / Setup Form */}
      <div className="lg:col-span-7 flex items-center justify-center p-6 sm:p-12 bg-canvas">
        <div className="w-full max-w-[420px] bg-canvas-surface border border-canvas-border rounded-sm p-8">
          {checking ? (
            <div className="text-sm text-ink-secondary">Checking system status…</div>
          ) : (
            <>
              <div className="flex items-center gap-2 text-[11px] font-semibold tracking-[0.12em] uppercase text-ink-secondary">
                {setupRequired ? (
                  <>
                    <UserPlus className="w-3.5 h-3.5 text-amberx" />
                    One-Time System Setup
                  </>
                ) : (
                  <>
                    <Lock className="w-3.5 h-3.5 text-amberx" />
                    Authorised Sign-In
                  </>
                )}
              </div>
              <h2 className="mt-2 text-2xl font-display font-semibold tracking-tight text-ink">
                {setupRequired ? "Create Administrator Account" : "Access Console"}
              </h2>
              <p className="mt-1.5 text-[13px] text-ink-secondary">
                {setupRequired
                  ? "No users exist yet. Create the initial administrator account to secure this instance."
                  : "Enter your department credentials to continue."}
              </p>

              {error && (
                <div className="mt-5 p-3 bg-critical-soft border border-critical/35 rounded-sm flex items-start gap-2.5 text-[13px] text-critical-dark">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{error}</span>
                </div>
              )}

              <form onSubmit={handleSubmit} className="mt-6 space-y-4">
                {setupRequired && (
                  <>
                    <div>
                      <label htmlFor="login-full-name" className="block text-[12px] font-medium text-ink-secondary mb-1.5">Full Name</label>
                      <input
                        id="login-full-name"
                        name="fullName"
                        type="text"
                        required
                        value={fullName}
                        onChange={(e) => setFullName(e.target.value)}
                        className="w-full px-3.5 py-2.5 bg-canvas-subtle border border-canvas-border rounded-sm text-sm"
                        placeholder="Administrator full name"
                      />
                    </div>
                    <div>
                      <label htmlFor="login-facility" className="block text-[12px] font-medium text-ink-secondary mb-1.5">Facility / Unit</label>
                      <input
                        id="login-facility"
                        name="facility"
                        type="text"
                        value={facility}
                        onChange={(e) => setFacility(e.target.value)}
                        className="w-full px-3.5 py-2.5 bg-canvas-subtle border border-canvas-border rounded-sm text-sm"
                        placeholder="Facility name"
                      />
                    </div>
                  </>
                )}

                <div>
                  <label htmlFor="login-email" className="block text-[12px] font-medium text-ink-secondary mb-1.5">Official Email</label>
                  <input
                    id="login-email"
                    name="email"
                    type="email"
                    required
                    autoComplete="username"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full px-3.5 py-2.5 bg-canvas-subtle border border-canvas-border rounded-sm text-sm"
                    placeholder="name@department.gov.in"
                  />
                </div>

                <div>
                  <label htmlFor="login-password" className="block text-[12px] font-medium text-ink-secondary mb-1.5">Password</label>
                  <input
                    id="login-password"
                    name="password"
                    type="password"
                    required
                    minLength={setupRequired ? 8 : 4}
                    autoComplete={setupRequired ? "new-password" : "current-password"}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full px-3.5 py-2.5 bg-canvas-subtle border border-canvas-border rounded-sm text-sm"
                    placeholder={setupRequired ? "Minimum 8 characters" : "Enter password"}
                  />
                </div>

                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full mt-2 py-2.5 px-4 bg-[#3B4A32] hover:bg-[#2D3926] text-white text-sm font-semibold rounded-sm flex items-center justify-center gap-2 transition-colors disabled:opacity-60"
                >
                  {submitting ? "Authenticating…" : setupRequired ? "Initialize Administrator" : "Sign In"}
                  <ArrowRight className="w-4 h-4" />
                </button>
              </form>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
