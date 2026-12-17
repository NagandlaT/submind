export type Cycle = "weekly" | "monthly" | "quarterly" | "yearly" | "unknown";
export type Status = "active" | "trial" | "cancelled";

export interface User {
  id: number;
  email: string;
  name: string | null;
  picture_url: string | null;
  is_demo: boolean;
  gmail_connected: boolean;
  last_scan_at: string | null;
}

export interface AuthConfig {
  google_enabled: boolean;
  demo_enabled: boolean;
  ai_enabled: boolean;
}

export interface Subscription {
  id: number;
  merchant: string;
  amount: string | null;
  currency: string;
  billing_cycle: Cycle;
  status: Status;
  category: string | null;
  next_charge_date: string | null;
  trial_ends_at: string | null;
  last_charged_at: string | null;
  monthly_cost: string | null;
  confidence: number;
  source: "ai" | "rules" | "manual";
  user_edited: boolean;
}

export interface SubscriptionEvent {
  id: number;
  kind: string;
  email_date: string;
  subject: string;
  sender: string;
  amount: string | null;
  currency: string | null;
}

export interface Summary {
  active_count: number;
  trial_count: number;
  cancelled_count: number;
  unpriced_count: number;
  monthly_total: Record<string, string>;
  yearly_total: Record<string, string>;
  monthly_by_category_usd: Record<string, string>;
  upcoming: {
    subscription_id: number;
    merchant: string;
    date: string;
    amount: string | null;
    currency: string;
    is_trial_end: boolean;
  }[];
}

export interface Scan {
  id: number;
  status: "running" | "succeeded" | "failed";
  detector: "ai" | "rules";
  source: "gmail" | "demo";
  emails_scanned: number;
  candidates: number;
  detections: number;
  new_subscriptions: number;
  error: string | null;
  started_at: string;
  finished_at: string | null;
}

export type SubscriptionInput = Partial<
  Pick<Subscription, "merchant" | "amount" | "currency" | "billing_cycle" | "status" | "category" | "next_charge_date">
>;

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(path, {
    ...init,
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(init.headers ?? {}) },
  });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, message);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

export const api = {
  config: () => request<AuthConfig>("/api/auth/config"),
  demoLogin: () => request<User>("/api/auth/demo", { method: "POST" }),
  logout: () => request<void>("/api/auth/logout", { method: "POST" }),
  me: () => request<User>("/api/me"),
  deleteAccount: () => request<void>("/api/me", { method: "DELETE" }),
  subscriptions: () => request<Subscription[]>("/api/subscriptions"),
  summary: () => request<Summary>("/api/subscriptions/summary"),
  events: (id: number) => request<SubscriptionEvent[]>(`/api/subscriptions/${id}/events`),
  createSubscription: (body: SubscriptionInput) =>
    request<Subscription>("/api/subscriptions", { method: "POST", body: JSON.stringify(body) }),
  updateSubscription: (id: number, body: SubscriptionInput) =>
    request<Subscription>(`/api/subscriptions/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteSubscription: (id: number) => request<void>(`/api/subscriptions/${id}`, { method: "DELETE" }),
  startScan: () => request<Scan>("/api/scans", { method: "POST" }),
  latestScan: () => request<Scan | null>("/api/scans/latest"),
};

export const GOOGLE_LOGIN_URL = "/api/auth/google/login";
