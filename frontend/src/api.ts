const API_BASE = "";

export interface UserProfile {
  id: number;
  email: string;
  organization_id: number;
  role: string;
}

export interface DocumentItem {
  id: number;
  title: string;
  filename: string;
  checksum: string;
  language: string | null;
  doc_type: string | null;
  version: number;
  page_count: number;
  status: string;
  created_at?: string | null;
}

export interface SearchHit {
  chunk_id: number;
  document_id: number;
  page_number: number;
  language?: string | null;
  text: string;
  score: number;
  bm25_score?: number;
  semantic_score?: number;
  rerank_score?: number;
}

export interface CitationItem {
  citation_id: number;
  document_id: number;
  page_number: number;
  chunk_id: number;
  score: number;
  excerpt: string;
}

export interface AgenticResponse {
  query: string;
  language: string;
  answer: string;
  citations: CitationItem[];
  contradictions: string[];
  verified: boolean;
  abstained: boolean;
  trace: string[];
}

export interface AnalyticsSummary {
  documents: { total: number; by_status: Record<string, number> };
  pages_total: number;
  chunks_total: number;
  retrieval: {
    avg_latency_ms: number;
    p95_latency_ms: number;
    recent_latencies_ms: number[];
  };
  agentic: { verified: number; abstained: number };
}

export interface AuditEntry {
  id: number;
  user_id: number | null;
  organization_id: number | null;
  action: string;
  target_type: string;
  target_id: string | null;
  details: string | null;
  created_at: string | null;
}

function authHeaders(token: string | null): Record<string, string> {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      msg = err.detail || msg;
    } catch {
      // ignore json parse failure
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  register: (email: string, password: string, organization_name: string) =>
    request<{ access_token: string }>("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, organization_name, role: "admin" }),
    }),

  login: (email: string, password: string) =>
    request<{ access_token: string }>("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    }),

  me: (token: string | null) =>
    request<UserProfile>("/api/auth/me", { headers: authHeaders(token) }),

  listDocuments: (token: string | null) =>
    request<DocumentItem[]>("/api/documents", { headers: authHeaders(token) }),

  uploadDocument: (file: File, token: string | null) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ id: number; filename: string; checksum: string; status: string }>(
      "/api/documents/upload",
      {
        method: "POST",
        headers: authHeaders(token),
        body: form,
      }
    );
  },

  processDocument: (docId: number, strategy: string, token: string | null) =>
    request(`/api/documents/${docId}/process?strategy=${encodeURIComponent(strategy)}`, {
      method: "POST",
      headers: authHeaders(token),
    }),

  reindexDocument: (docId: number, strategy: string, token: string | null) =>
    request(`/api/documents/${docId}/reindex?strategy=${encodeURIComponent(strategy)}`, {
      method: "POST",
      headers: authHeaders(token),
    }),

  deleteDocument: (docId: number, token: string | null) =>
    request(`/api/documents/${docId}`, {
      method: "DELETE",
      headers: authHeaders(token),
    }),

  search: (query: string, mode: string, top_k: number, token: string | null) =>
    request<{ results: SearchHit[] }>("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders(token) },
      body: JSON.stringify({ query, mode, top_k }),
    }),

  rerank: (query: string, top_k: number, token: string | null) =>
    request<{ results: SearchHit[] }>("/api/rerank", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders(token) },
      body: JSON.stringify({ query, top_k }),
    }),

  askAgentic: (query: string, document_id: number | null, token: string | null) =>
    request<AgenticResponse>("/api/agentic/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders(token) },
      body: JSON.stringify({ query, document_id, top_k: 5 }),
    }),

  analyticsSummary: (token: string | null) =>
    request<AnalyticsSummary>("/api/analytics/summary", { headers: authHeaders(token) }),

  auditLogs: (token: string | null) =>
    request<AuditEntry[]>("/api/auth/audit-logs", { headers: authHeaders(token) }),
};
