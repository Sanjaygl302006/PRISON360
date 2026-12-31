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
  const [mfaStep, setMfaStep] = useState(false);
  const [otpCode, setOtpCode] = useState("");
  const [recoveryCode, setRecoveryCode] = useState("");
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
      const loggedIn = await login(
        email.trim(),
        password,
        mfaStep ? otpCode.trim() : undefined,
        mfaStep ? recoveryCode.trim() : undefined
      );
      router.replace(landingPathForRole(loggedIn.role?.code));
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Invalid login ID or password.";
      if (msg.toLowerCase().includes("mfa verification code required")) {
        setMfaStep(true);
        setError("Enter your 6-digit authenticator code or a single-use recovery code.");
      } else {
        setError(msg);
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-12 bg-[#F6F5EF] text-ink">
      {/* Left Prisons Brand Column */}
      <div className="lg:col-span-5 bg-[#0F2619] text-white p-8 sm:p-12 flex flex-col justify-between relative overflow-hidden">
        <div>
          <div className="flex items-center gap-3">
            <img
              src="/images/karnataka-emblem.png"
              alt="Department of Prisons"
              className="w-12 h-10 object-contain"
            />
            <div>
              <div className="text-[13px] font-semibold">Correctional Services</div>
              <div className="text-[11px] text-[#B7C9BD]">Home Department – Prisons</div>
            </div>
          </div>

          <div className="mt-12">
            <div className="font-display text-2xl font-extrabold tracking-tight leading-tight">
              Prison <span className="text-[#E5B84B]">Voice &amp; Video Intelligence</span>
            </div>
            <p className="mt-2 text-[14px] text-[#C8D8CE]">
              AI-Powered Real-Time Threat Detection Platform (PS 7)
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
          <div className="font-display text-sm font-bold">Prison Administration</div>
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

              {error && (
                <div className="mt-5 p-3 bg-critical-soft border border-critical/35 rounded-sm flex items-start gap-2.5 text-[13px] text-critical-dark">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{error}</span>
                </div>
              )}

              <form onSubmit={handleSubmit} className="mt-6 space-y-4">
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
                    minLength={4}
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full px-3.5 py-2.5 bg-canvas-subtle border border-canvas-border rounded-sm text-sm"
                    placeholder="Enter password"
                  />
                </div>

                {mfaStep && (
                  <div className="p-3 bg-[#F7F9F7] border border-[#DCE5DF] rounded-sm space-y-3">
                    <div>
                      <label htmlFor="login-otp" className="block text-[12px] font-medium text-[#064E32] mb-1">Authenticator 6-Digit Code</label>
                      <input
                        id="login-otp"
                        name="otpCode"
                        value={otpCode}
                        onChange={(e) => setOtpCode(e.target.value)}
                        placeholder="123456"
                        className="w-full px-3 py-2 bg-white border border-canvas-border rounded-sm text-sm font-mono"
                      />
                    </div>
                    <div>
                      <label htmlFor="login-recovery" className="block text-[11.5px] font-medium text-ink-secondary mb-1">Or Single-Use Recovery Code</label>
                      <input
                        id="login-recovery"
                        name="recoveryCode"
                        value={recoveryCode}
                        onChange={(e) => setRecoveryCode(e.target.value)}
                        placeholder="XXXX-XXXX-XXXX"
                        className="w-full px-3 py-2 bg-white border border-canvas-border rounded-sm text-sm font-mono"
                      />
                    </div>
                  </div>
                )}

                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full mt-2 py-2.5 px-4 bg-[#3B4A32] hover:bg-[#2D3926] text-white text-sm font-semibold rounded-sm flex items-center justify-center gap-2 transition-colors disabled:opacity-60"
                >
                  {submitting ? "Authenticating…" : "Sign In"}
                  <ArrowRight className="w-4 h-4" />
                </button>
              </form>
        </div>
      </div>
    </div>
  );
}
