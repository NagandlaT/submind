"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { SubscriptionForm } from "@/components/SubscriptionForm";
import {
  api, ApiError, Scan, Status, Subscription, SubscriptionEvent, SubscriptionInput, Summary, User,
} from "@/lib/api";
import { CYCLE_LABEL, money, relativeDay, shortDate } from "@/lib/format";

type Filter = "all" | Status;

const STATUS_STYLE: Record<Status, string> = {
  active: "bg-emerald-500/15 text-emerald-300",
  trial: "bg-amber-500/15 text-amber-300",
  cancelled: "bg-gray-500/15 text-gray-400",
};

export default function Dashboard() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [subs, setSubs] = useState<Subscription[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [scan, setScan] = useState<Scan | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [editing, setEditing] = useState<Subscription | "new" | null>(null);
  const [selected, setSelected] = useState<Subscription | null>(null);
  const [error, setError] = useState<string | null>(null);
  const poll = useRef<ReturnType<typeof setTimeout> | null>(null);

  const refresh = useCallback(async () => {
    const [s, sum] = await Promise.all([api.subscriptions(), api.summary()]);
    setSubs(s);
    setSummary(sum);
  }, []);

  const watchScan = useCallback(async function check(): Promise<void> {
    const latest = await api.latestScan();
    setScan(latest);
    if (latest?.status === "running") {
      poll.current = setTimeout(check, 1500);
    } else {
      await refresh();
      setUser(await api.me());
    }
  }, [refresh]);

  useEffect(() => {
    (async () => {
      try {
        setUser(await api.me());
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) router.replace("/");
        else setError("Can't reach the SubMind API.");
        return;
      }
      await watchScan();
    })();
    return () => {
      if (poll.current) clearTimeout(poll.current);
    };
  }, [router, watchScan]);

  async function startScan() {
    setError(null);
    try {
      setScan(await api.startScan());
      poll.current = setTimeout(watchScan, 800);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Scan failed to start");
    }
  }

  async function save(body: SubscriptionInput) {
    if (editing === "new") await api.createSubscription(body);
    else if (editing) await api.updateSubscription(editing.id, body);
    setEditing(null);
    await refresh();
  }

  async function remove(sub: Subscription) {
    if (!window.confirm(`Stop tracking ${sub.merchant}? (This doesn't cancel it with the merchant.)`)) return;
    await api.deleteSubscription(sub.id);
    setSelected(null);
    await refresh();
  }

  async function signOut() {
    await api.logout();
    router.replace("/");
  }

  async function deleteAccount() {
    if (!window.confirm("Delete your SubMind account and all data found in your inbox?")) return;
    await api.deleteAccount();
    router.replace("/");
  }

  if (!user) {
    return <main className="flex flex-1 items-center justify-center text-gray-500">{error ?? "Loading…"}</main>;
  }

  const scanning = scan?.status === "running";
  const visible = filter === "all" ? subs : subs.filter((s) => s.status === filter);
  const monthly = summary?.monthly_total ?? {};
  const yearly = summary?.yearly_total ?? {};
  const categories = Object.entries(summary?.monthly_by_category_usd ?? {});
  const maxCategory = Math.max(1, ...categories.map(([, v]) => Number(v)));

  return (
    <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-8">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-violet-500 font-semibold">S</div>
          <div>
            <h1 className="text-lg font-semibold leading-tight">SubMind</h1>
            <p className="text-xs text-gray-500">
              {user.email}
              {user.is_demo && <span className="ml-2 rounded bg-violet-500/20 px-1.5 text-violet-200">demo inbox</span>}
            </p>
          </div>
        </div>
        <div className="flex gap-2">
          <button className="btn-primary" onClick={startScan} disabled={scanning}>
            {scanning ? "Scanning…" : user.last_scan_at ? "Scan for new emails" : "Scan my inbox"}
          </button>
          <button className="btn-ghost" onClick={() => setEditing("new")}>Add manually</button>
          <button className="btn-ghost" onClick={signOut}>Sign out</button>
        </div>
      </header>

      {error && <p className="mt-4 rounded-lg bg-red-500/10 px-4 py-2 text-sm text-red-200">{error}</p>}
      <ScanBanner scan={scan} />

      {subs.length === 0 && !scanning ? (
        <div className="card mt-8 py-16 text-center">
          <h2 className="text-xl font-medium">No subscriptions yet</h2>
          <p className="mt-2 text-gray-400">
            {user.is_demo
              ? "Scan the demo inbox to see what SubMind finds."
              : "Scan your Gmail and SubMind will find receipts, renewals and free trials."}
          </p>
          <button className="btn-primary mt-6" onClick={startScan}>Scan my inbox</button>
        </div>
      ) : (
        <>
          <section className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Per month" value={totals(monthly)} hint={summary?.unpriced_count ? `${summary.unpriced_count} without a price` : "active subscriptions"} />
            <Stat label="Per year" value={totals(yearly)} hint="at current prices" />
            <Stat label="Active" value={String(summary?.active_count ?? 0)} hint={`${summary?.cancelled_count ?? 0} cancelled`} />
            <Stat label="Free trials" value={String(summary?.trial_count ?? 0)} hint="convert to paid if ignored" accent={!!summary?.trial_count} />
          </section>

          <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_320px]">
            <section className="card overflow-hidden p-0">
              <div className="flex items-center gap-1 border-b border-white/10 px-4 py-3">
                {(["all", "active", "trial", "cancelled"] as Filter[]).map((f) => (
                  <button key={f} onClick={() => setFilter(f)}
                    className={`rounded-lg px-3 py-1 text-sm capitalize ${filter === f ? "bg-white/10 text-white" : "text-gray-400 hover:text-gray-200"}`}>
                    {f === "trial" ? "Trials" : f}
                  </button>
                ))}
              </div>
              <table className="w-full text-sm">
                <thead className="text-left text-xs uppercase tracking-wide text-gray-500">
                  <tr>
                    <th className="px-4 py-2 font-medium">Service</th>
                    <th className="px-4 py-2 font-medium">Price</th>
                    <th className="hidden px-4 py-2 font-medium sm:table-cell">Next charge</th>
                    <th className="px-4 py-2 font-medium">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map((s) => (
                    <tr key={s.id} onClick={() => setSelected(s)}
                      className="cursor-pointer border-t border-white/5 hover:bg-white/[0.03]">
                      <td className="px-4 py-3">
                        <div className="font-medium text-gray-100">{s.merchant}</div>
                        <div className="text-xs text-gray-500">{s.category ?? "Uncategorized"}</div>
                      </td>
                      <td className="px-4 py-3 font-mono">
                        {money(s.amount, s.currency)}
                        <span className="ml-1 font-sans text-xs text-gray-500">{CYCLE_LABEL[s.billing_cycle]}</span>
                      </td>
                      <td className="hidden px-4 py-3 text-gray-300 sm:table-cell">
                        {s.next_charge_date ? (
                          <>{shortDate(s.next_charge_date)} <span className="text-xs text-gray-500">{relativeDay(s.next_charge_date)}</span></>
                        ) : "—"}
                      </td>
                      <td className="px-4 py-3">
                        <span className={`rounded-full px-2 py-0.5 text-xs ${STATUS_STYLE[s.status]}`}>
                          {s.status === "trial" ? "trial" : s.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                  {visible.length === 0 && (
                    <tr><td colSpan={4} className="px-4 py-8 text-center text-gray-500">Nothing here.</td></tr>
                  )}
                </tbody>
              </table>
            </section>

            <aside className="flex flex-col gap-6">
              <section className="card">
                <h2 className="text-sm font-medium text-gray-300">Next 30 days</h2>
                <ul className="mt-3 space-y-3">
                  {summary?.upcoming.map((u) => (
                    <li key={u.subscription_id} className="flex items-center justify-between text-sm">
                      <div>
                        <div className="text-gray-100">{u.merchant}</div>
                        <div className={`text-xs ${u.is_trial_end ? "text-amber-300" : "text-gray-500"}`}>
                          {u.is_trial_end ? "Trial ends " : ""}{shortDate(u.date)} · {relativeDay(u.date)}
                        </div>
                      </div>
                      <span className="font-mono text-gray-200">{money(u.amount, u.currency)}</span>
                    </li>
                  ))}
                  {!summary?.upcoming.length && <li className="text-sm text-gray-500">No charges coming up.</li>}
                </ul>
              </section>

              {categories.length > 0 && (
                <section className="card">
                  <h2 className="text-sm font-medium text-gray-300">Monthly spend by category</h2>
                  <ul className="mt-3 space-y-2">
                    {categories.map(([name, value]) => (
                      <li key={name} className="text-xs">
                        <div className="flex justify-between text-gray-400">
                          <span>{name}</span><span className="font-mono">{money(value)}</span>
                        </div>
                        <div className="mt-1 h-1.5 rounded-full bg-white/5">
                          <div className="h-1.5 rounded-full bg-violet-400" style={{ width: `${(Number(value) / maxCategory) * 100}%` }} />
                        </div>
                      </li>
                    ))}
                  </ul>
                </section>
              )}
            </aside>
          </div>
        </>
      )}

      <footer className="mt-12 flex justify-between border-t border-white/5 pt-4 text-xs text-gray-600">
        <span>Read-only Gmail access. SubMind never sends, moves or deletes mail.</span>
        <button className="hover:text-red-300" onClick={deleteAccount}>Delete my account and data</button>
      </footer>

      {selected && (
        <DetailPanel sub={selected} onClose={() => setSelected(null)}
          onEdit={() => { setEditing(selected); setSelected(null); }} onDelete={() => remove(selected)} />
      )}
      {editing && (
        <SubscriptionForm initial={editing === "new" ? undefined : editing} onSubmit={save} onCancel={() => setEditing(null)} />
      )}
    </main>
  );
}

function totals(byCurrency: Record<string, string>): string {
  const entries = Object.entries(byCurrency);
  if (entries.length === 0) return money(0);
  return entries.map(([cur, v]) => money(v, cur)).join(" + ");
}

function Stat({ label, value, hint, accent }: { label: string; value: string; hint: string; accent?: boolean }) {
  return (
    <div className="card">
      <p className="text-xs uppercase tracking-wide text-gray-500">{label}</p>
      <p className={`mt-2 text-2xl font-semibold ${accent ? "text-amber-300" : "text-white"}`}>{value}</p>
      <p className="mt-1 text-xs text-gray-500">{hint}</p>
    </div>
  );
}

function ScanBanner({ scan }: { scan: Scan | null }) {
  if (!scan) return null;
  if (scan.status === "running") {
    return (
      <div className="mt-6 flex items-center gap-3 rounded-xl border border-violet-400/30 bg-violet-500/10 px-4 py-3 text-sm text-violet-100">
        <span className="h-2 w-2 animate-pulse rounded-full bg-violet-300" />
        Scanning {scan.source === "demo" ? "the demo inbox" : "your Gmail"} for billing emails…
      </div>
    );
  }
  if (scan.status === "failed") {
    return <div className="mt-6 rounded-xl bg-red-500/10 px-4 py-3 text-sm text-red-200">Last scan failed: {scan.error}</div>;
  }
  return (
    <p className="mt-6 text-xs text-gray-500">
      Last scan {shortDate(scan.finished_at)}: {scan.emails_scanned} emails checked, {scan.candidates} looked like billing,{" "}
      {scan.new_subscriptions} new subscriptions · detector: {scan.detector === "ai" ? "OpenAI" : "rules"}
    </p>
  );
}

function DetailPanel({ sub, onClose, onEdit, onDelete }: {
  sub: Subscription; onClose: () => void; onEdit: () => void; onDelete: () => void;
}) {
  const [events, setEvents] = useState<SubscriptionEvent[] | null>(null);
  useEffect(() => {
    api.events(sub.id).then(setEvents).catch(() => setEvents([]));
  }, [sub.id]);

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-black/50" onClick={onClose}>
      <div className="h-full w-full max-w-md overflow-y-auto border-l border-white/10 bg-[#0f1218] p-6" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between">
          <div>
            <h2 className="text-xl font-semibold">{sub.merchant}</h2>
            <p className="text-sm text-gray-400">{sub.category ?? "Uncategorized"}</p>
          </div>
          <button onClick={onClose} className="text-gray-500 hover:text-gray-200" aria-label="Close">✕</button>
        </div>
        <dl className="mt-6 grid grid-cols-2 gap-4 text-sm">
          <Field label="Price" value={`${money(sub.amount, sub.currency)} ${CYCLE_LABEL[sub.billing_cycle]}`} />
          <Field label="Per month" value={money(sub.monthly_cost, sub.currency)} />
          <Field label="Next charge" value={shortDate(sub.next_charge_date)} />
          <Field label="Last charged" value={shortDate(sub.last_charged_at)} />
          {sub.trial_ends_at && <Field label="Trial ends" value={shortDate(sub.trial_ends_at)} />}
          <Field label="Found by" value={sub.source === "ai" ? `AI (${Math.round(sub.confidence * 100)}% sure)` : sub.source === "rules" ? `Rules (${Math.round(sub.confidence * 100)}%)` : "You"} />
        </dl>
        <div className="mt-6 flex gap-2">
          <button className="btn-ghost" onClick={onEdit}>Edit</button>
          <button className="btn-ghost text-red-300" onClick={onDelete}>Stop tracking</button>
        </div>
        <h3 className="mt-8 text-sm font-medium text-gray-300">Evidence from your inbox</h3>
        <ul className="mt-3 space-y-3">
          {events === null && <li className="text-sm text-gray-500">Loading…</li>}
          {events?.length === 0 && <li className="text-sm text-gray-500">Added manually.</li>}
          {events?.map((e) => (
            <li key={e.id} className="rounded-lg border border-white/5 p-3 text-sm">
              <div className="flex justify-between gap-2">
                <span className="text-gray-100">{e.subject}</span>
                <span className="shrink-0 font-mono text-gray-300">{money(e.amount, e.currency ?? "USD")}</span>
              </div>
              <div className="mt-1 text-xs text-gray-500">{shortDate(e.email_date)} · {e.kind.replace("_", " ")}</div>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-gray-500">{label}</dt>
      <dd className="mt-0.5 text-gray-100">{value}</dd>
    </div>
  );
}
