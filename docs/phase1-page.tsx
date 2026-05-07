async function getBackendHealth() {
  const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
  try {
    const res = await fetch(`${apiUrl}/health/db`, { cache: "no-store" });
    if (!res.ok) return { ok: false, error: `HTTP ${res.status}` };
    return { ok: true, data: await res.json() };
  } catch (err) {
    return { ok: false, error: err instanceof Error ? err.message : "unknown error" };
  }
}

export default async function Home() {
  const health = await getBackendHealth();

  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-8 p-8">
      <div className="text-center">
        <h1 className="text-5xl font-bold tracking-tight">SubMind</h1>
        <p className="mt-3 text-lg text-gray-500 dark:text-gray-400">
          AI-powered subscription discovery
        </p>
      </div>

      <div className="rounded-lg border border-gray-200 bg-white px-6 py-4 shadow-sm dark:border-gray-800 dark:bg-gray-900">
        <p className="text-sm font-medium text-gray-500 dark:text-gray-400">
          Backend status
        </p>
        {health.ok ? (
          <p className="mt-1 font-mono text-green-600 dark:text-green-400">
            ✓ {JSON.stringify(health.data)}
          </p>
        ) : (
          <p className="mt-1 font-mono text-red-600 dark:text-red-400">
            ✗ {health.error}
          </p>
        )}
      </div>

      <p className="text-xs text-gray-400">Phase 1 — Foundation</p>
    </main>
  );
}
