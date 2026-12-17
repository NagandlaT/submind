"use client";

import { FormEvent, useState } from "react";

import { Cycle, Status, Subscription, SubscriptionInput } from "@/lib/api";

const CATEGORIES = [
  "Streaming", "Music", "Software", "Cloud Storage", "News", "Fitness", "Food",
  "Shopping", "Gaming", "Education", "Productivity", "AI", "Other",
];

export function SubscriptionForm({
  initial,
  onSubmit,
  onCancel,
}: {
  initial?: Subscription;
  onSubmit: (body: SubscriptionInput) => Promise<void>;
  onCancel: () => void;
}) {
  const [merchant, setMerchant] = useState(initial?.merchant ?? "");
  const [amount, setAmount] = useState(initial?.amount ?? "");
  const [cycle, setCycle] = useState<Cycle>(initial?.billing_cycle ?? "monthly");
  const [status, setStatus] = useState<Status>(initial?.status ?? "active");
  const [category, setCategory] = useState(initial?.category ?? "");
  const [nextCharge, setNextCharge] = useState(initial?.next_charge_date ?? "");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await onSubmit({
        merchant: merchant.trim(),
        amount: amount === "" ? null : String(amount),
        billing_cycle: cycle,
        status,
        category: category || null,
        next_charge_date: nextCharge || null,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" onClick={onCancel}>
      <form onSubmit={submit} onClick={(e) => e.stopPropagation()} className="card w-full max-w-md bg-[#12151c]">
        <h2 className="text-lg font-medium">{initial ? `Edit ${initial.merchant}` : "Add a subscription"}</h2>
        <div className="mt-4 grid grid-cols-2 gap-3">
          <label className="col-span-2 text-xs text-gray-400">
            Name
            <input className="input mt-1" required value={merchant} onChange={(e) => setMerchant(e.target.value)} />
          </label>
          <label className="text-xs text-gray-400">
            Price
            <input className="input mt-1" type="number" min="0" step="0.01" value={amount}
              onChange={(e) => setAmount(e.target.value)} />
          </label>
          <label className="text-xs text-gray-400">
            Billed
            <select className="input mt-1" value={cycle} onChange={(e) => setCycle(e.target.value as Cycle)}>
              <option value="weekly">Weekly</option>
              <option value="monthly">Monthly</option>
              <option value="quarterly">Quarterly</option>
              <option value="yearly">Yearly</option>
              <option value="unknown">Unknown</option>
            </select>
          </label>
          <label className="text-xs text-gray-400">
            Status
            <select className="input mt-1" value={status} onChange={(e) => setStatus(e.target.value as Status)}>
              <option value="active">Active</option>
              <option value="trial">Free trial</option>
              <option value="cancelled">Cancelled</option>
            </select>
          </label>
          <label className="text-xs text-gray-400">
            Category
            <select className="input mt-1" value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="">—</option>
              {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
          <label className="col-span-2 text-xs text-gray-400">
            Next charge
            <input className="input mt-1" type="date" value={nextCharge} onChange={(e) => setNextCharge(e.target.value)} />
          </label>
        </div>
        {error && <p className="mt-3 text-sm text-red-300">{error}</p>}
        <div className="mt-5 flex justify-end gap-2">
          <button type="button" className="btn-ghost" onClick={onCancel}>Cancel</button>
          <button type="submit" className="btn-primary" disabled={saving}>{saving ? "Saving…" : "Save"}</button>
        </div>
      </form>
    </div>
  );
}
