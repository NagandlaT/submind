"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { api, AuthConfig, GOOGLE_LOGIN_URL } from "@/lib/api";

const ERRORS: Record<string, string> = {
  access_denied: "Google sign-in was cancelled.",
  invalid_state: "Sign-in expired or was tampered with. Please try again.",
  google_auth_failed: "Google sign-in failed. Please try again.",
  email_not_verified: "Your Google email address isn't verified.",
};

const FEATURES = [
  { title: "Scans Gmail, read-only", body: "Finds receipts, renewals and trial emails from the past year. Never sends or deletes mail." },
  { title: "AI extraction", body: "An LLM pulls out merchant, price, billing cycle and next charge date, with a rule-based fallback." },
  { title: "One clear dashboard", body: "Monthly and yearly spend, upcoming charges, and trials about to convert, all in one place." },
];

export default function Home() {
  const router = useRouter();
  const [config, setConfig] = useState<AuthConfig | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const code = new URLSearchParams(window.location.search).get("error");
    api.me().then(() => router.replace("/dashboard")).catch(() => {});
    api
      .config()
      .then((c) => {
        setConfig(c);
        if (code) setError(ERRORS[code] ?? "Sign-in failed.");
      })
      .catch(() => setError("Can't reach the SubMind API. Is the backend running?"));
  }, [router]);

  async function tryDemo() {
    setLoading(true);
    try {
      await api.demoLogin();
      router.push("/dashboard");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Demo sign-in failed.");
      setLoading(false);
    }
  }

  return (
    <main className="relative flex flex-1 flex-col items-center overflow-hidden px-6 py-24">
      <div className="pointer-events-none absolute -top-40 h-[480px] w-[880px] rounded-full bg-violet-600/20 blur-3xl" />

      <div className="relative max-w-2xl text-center">
        <span className="rounded-full border border-violet-400/30 bg-violet-500/10 px-3 py-1 text-xs text-violet-200">
          AI subscription finder
        </span>
        <h1 className="mt-6 text-5xl font-semibold tracking-tight sm:text-6xl">
          Every subscription in your inbox, <span className="text-violet-300">found for you.</span>
        </h1>
        <p className="mt-5 text-lg text-gray-400">
          SubMind reads your billing emails, spots the subscriptions and free trials hiding in them, and shows you
          what you really pay each month before the next charge lands.
        </p>

        {error && (
          <p className="mx-auto mt-6 max-w-md rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-2 text-sm text-red-200">
            {error}
          </p>
        )}

        <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
          {config?.google_enabled ? (
            <a href={GOOGLE_LOGIN_URL} className="btn-primary px-6 py-3 text-base">
              <GoogleMark /> Continue with Google
            </a>
          ) : (
            <span
              className="btn-ghost cursor-not-allowed px-6 py-3 text-base opacity-60"
              title="Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend/.env"
            >
              <GoogleMark /> Google sign-in not configured
            </span>
          )}
          {config?.demo_enabled && (
            <button onClick={tryDemo} disabled={loading} className="btn-ghost px-6 py-3 text-base">
              {loading ? "Loading demo…" : "Try the demo inbox"}
            </button>
          )}
        </div>
        {config && (
          <p className="mt-4 text-xs text-gray-500">
            Detection engine: {config.ai_enabled ? "OpenAI structured extraction" : "rule-based (add OPENAI_API_KEY for AI)"}
          </p>
        )}
      </div>

      <div className="relative mt-20 grid w-full max-w-4xl gap-4 sm:grid-cols-3">
        {FEATURES.map((f) => (
          <div key={f.title} className="card">
            <h3 className="font-medium text-gray-100">{f.title}</h3>
            <p className="mt-2 text-sm text-gray-400">{f.body}</p>
          </div>
        ))}
      </div>
    </main>
  );
}

function GoogleMark() {
  return (
    <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden>
      <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
      <path fill="#FF3D00" d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
      <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z" />
      <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
    </svg>
  );
}
