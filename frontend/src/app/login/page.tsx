"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, ArrowRight, Lock, Shield } from "lucide-react";
import { useAuth } from "@/lib/auth";

function landingPathForRole(roleCode?: string): string {
  const r = (roleCode || "").toUpperCase();
  if (r === "CONSTABLE") return "/constable";
  if (r === "ANNOTATOR") return "/annotations";
  return "/";
}

export default function LoginPage() {
  const router = useRouter();
  const { user, login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (user) {
      router.replace(landingPathForRole(user.role?.code));
    }
  }, [user, router]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const loggedIn = await login(email.trim(), password);
      router.replace(landingPathForRole(loggedIn.role?.code));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid login ID or password.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-12 bg-[#F6F5EF] text-ink">
      {/* Left Karnataka Prisons Brand Column */}
      <div className="lg:col-span-5 bg-[#0F2619] text-white p-8 sm:p-12 flex flex-col justify-between relative overflow-hidden">
        <div>
          <div className="flex items-center gap-3">
            <img
              src="/images/karnataka-emblem.png"
              alt="Government of Karnataka"
              className="w-12 h-10 object-contain"
            />
            <div>
              <div className="text-[13px] font-semibold">Government of Karnataka</div>
              <div className="text-[11px] text-[#B7C9BD]">Home Department – Prisons</div>
            </div>
          </div>

          <div className="mt-12">
            <div className="font-display text-3xl font-extrabold tracking-tight">
              PRISON<span className="text-[#E5B84B]">360</span>
            </div>
            <p className="mt-2 text-[14px] text-[#C8D8CE]">
              Prison Visit &amp; Constable Allotment System
            </p>
          </div>

          <div className="mt-8 p-4 rounded-lg bg-[#163624] border border-[#28533B] text-[12.5px] text-[#D7E4DB] space-y-2">
            <div className="flex items-center gap-2 font-semibold text-[#E5B84B]">
              <Shield className="w-4 h-4" /> Authorised Personnel Only
            </div>
            <p className="leading-relaxed">
              Accounts are provisioned exclusively by the Super Admin. Constables and administrators sign in directly with their assigned Login ID and password.
            </p>
          </div>
        </div>

        <div className="mt-10 pt-4 border-t border-[#214531] text-center">
          <div className="font-display text-sm font-bold">Karnataka Prisons</div>
          <div className="text-[11px] text-[#9BB2A2]">Security | Reform | Rehabilitation</div>
        </div>
      </div>

      {/* Right Direct Login Form */}
      <div className="lg:col-span-7 flex items-center justify-center p-6 sm:p-12">
        <div className="w-full max-w-md bg-white border border-[#DCD8C8] rounded-lg shadow-sm p-7 sm:p-8">
          <div className="flex items-center gap-2 text-[#153523] font-display text-xl font-bold">
            <Lock className="w-5 h-5 text-[#246A3D]" />
            <span>Sign In</span>
          </div>
          <p className="text-[13px] text-[#526358] mt-1">
            Enter your assigned Login ID and password to access your dashboard.
          </p>

<<<<<<< HEAD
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
=======
          {error && (
            <div className="mt-4 p-3 rounded bg-[#FDF3F3] border border-[#EAC6C6] text-[12.5px] text-[#8A2424] flex items-start gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
>>>>>>> upstream/main
          )}

          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            <div>
              <label htmlFor="login-email" className="block text-[12px] font-semibold text-[#24372B] mb-1">
                Login ID (Email)
              </label>
              <input
                id="login-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="admin@karnataka.gov.in"
                className="w-full px-3 py-2.5 bg-[#FAF9F5] border border-[#D4D0C2] rounded text-[13.5px] focus:outline-none focus:border-[#184029]"
              />
            </div>

            <div>
              <label htmlFor="login-password" className="block text-[12px] font-semibold text-[#24372B] mb-1">
                Password
              </label>
              <input
                id="login-password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full px-3 py-2.5 bg-[#FAF9F5] border border-[#D4D0C2] rounded text-[13.5px] focus:outline-none focus:border-[#184029]"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 px-4 bg-[#184029] hover:bg-[#102E1D] disabled:opacity-60 text-white font-semibold text-[13.5px] rounded inline-flex items-center justify-center gap-2 transition-colors"
            >
              <span>{submitting ? "Signing in…" : "Sign In"}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
