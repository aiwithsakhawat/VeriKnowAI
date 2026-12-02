import React, { useEffect, useState } from "react";
import {
  AgenticResponse,
  api,
  DocumentItem,
  SearchHit,
  UserProfile,
} from "./api";
import AnalyticsPage from "../app/pages/Analytics";

type Tab = "documents" | "ask" | "search" | "analytics";

export default function App() {
  const [tab, setTab] = useState<Tab>("documents");
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("vk_token"));
  const [user, setUser] = useState<UserProfile | null>(null);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [orgName, setOrgName] = useState("Default Workspace");
  const [authError, setAuthError] = useState<string | null>(null);

  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [strategy, setStrategy] = useState("recursive");
  const [docStatusMsg, setDocStatusMsg] = useState<string | null>(null);
  const [busyDoc, setBusyDoc] = useState(false);

  const [question, setQuestion] = useState("");
  const [filterDocId, setFilterDocId] = useState<string>("");
  const [askResult, setAskResult] = useState<AgenticResponse | null>(null);
  const [askBusy, setAskBusy] = useState(false);

  const [searchQuery, setSearchQuery] = useState("");
  const [searchMode, setSearchMode] = useState("hybrid");
  const [useRerank, setUseRerank] = useState(true);
  const [searchHits, setSearchHits] = useState<SearchHit[]>([]);
  const [searchBusy, setSearchBusy] = useState(false);

  const refreshProfileAndDocs = async (activeToken: string | null) => {
    try {
      const profile = await api.me(activeToken);
      setUser(profile);
      setAuthError(null);
      const list = await api.listDocuments(activeToken);
      setDocs(list);
    } catch {
      setUser(null);
      setDocs([]);
    }
  };

  useEffect(() => {
    refreshProfileAndDocs(token);
  }, [token]);

  const handleAuth = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    try {
      const res =
        authMode === "register"
          ? await api.register(email, password, orgName)
          : await api.login(email, password);
      localStorage.setItem("vk_token", res.access_token);
      setToken(res.access_token);
      setPassword("");
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Authentication failed");
    }
  };

  const logout = () => {
    localStorage.removeItem("vk_token");
    setToken(null);
    setUser(null);
  };

  const handleUploadAndProcess = async () => {
    if (!selectedFile) return;
    setBusyDoc(true);
    setDocStatusMsg(null);
    try {
      const uploaded = await api.uploadDocument(selectedFile, token);
      await api.processDocument(uploaded.id, strategy, token);
      setSelectedFile(null);
      setDocStatusMsg(`Uploaded & indexed "${uploaded.filename}" (ID #${uploaded.id}).`);
      await refreshProfileAndDocs(token);
    } catch (err) {
      setDocStatusMsg(err instanceof Error ? err.message : "Upload/processing failed");
    } finally {
      setBusyDoc(false);
    }
  };

  const handleReindex = async (docId: number) => {
    setBusyDoc(true);
    try {
      await api.reindexDocument(docId, strategy, token);
      setDocStatusMsg(`Re-indexed document #${docId}.`);
      await refreshProfileAndDocs(token);
    } catch (err) {
      setDocStatusMsg(err instanceof Error ? err.message : "Re-index failed");
    } finally {
      setBusyDoc(false);
    }
  };

  const handleDelete = async (docId: number) => {
    setBusyDoc(true);
    try {
      await api.deleteDocument(docId, token);
      setDocStatusMsg(`Deleted document #${docId}.`);
      await refreshProfileAndDocs(token);
    } catch (err) {
      setDocStatusMsg(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setBusyDoc(false);
    }
  };

  const handleAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    setAskBusy(true);
    try {
      const res = await api.askAgentic(
        question,
        filterDocId ? Number(filterDocId) : null,
        token
      );
      setAskResult(res);
    } catch (err) {
      setDocStatusMsg(err instanceof Error ? err.message : "Question failed");
    } finally {
      setAskBusy(false);
    }
  };

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    setSearchBusy(true);
    try {
      const res = useRerank
        ? await api.rerank(searchQuery, 8, token)
        : await api.search(searchQuery, searchMode, 8, token);
      setSearchHits(res.results);
    } catch (err) {
      setDocStatusMsg(err instanceof Error ? err.message : "Search failed");
    } finally {
      setSearchBusy(false);
    }
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <h1>VeriKnow AI</h1>
          <p>Multilingual, Evidence-Grounded Knowledge Intelligence</p>
        </div>
        <div className="row">
          {user ? (
            <>
              <span className="badge badge-ok">
                {user.email} (Org #{user.organization_id} · {user.role})
              </span>
              {token && (
                <button className="btn btn-secondary" onClick={logout}>
                  Sign out
                </button>
              )}
            </>
          ) : (
            <span className="badge badge-warn">Sign in required</span>
          )}
        </div>
      </header>

      {!user && (
        <div className="card">
          <div className="row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
            <h3 style={{ margin: 0 }}>{authMode === "login" ? "Sign In" : "Create Workspace Account"}</h3>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setAuthMode(authMode === "login" ? "register" : "login")}
            >
              Switch to {authMode === "login" ? "Register" : "Login"}
            </button>
          </div>
          <form onSubmit={handleAuth} className="row">
            <input
              type="email"
              required
              placeholder="Email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <input
              type="password"
              required
              minLength={6}
              placeholder="Password (min 6 chars)"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            {authMode === "register" && (
              <input
                type="text"
                required
                placeholder="Organization Name"
                value={orgName}
                onChange={(e) => setOrgName(e.target.value)}
              />
            )}
            <button className="btn" type="submit">
              {authMode === "login" ? "Sign In" : "Register"}
            </button>
          </form>
          {authError && <p className="badge badge-err" style={{ marginTop: 10 }}>{authError}</p>}
        </div>
      )}

      <nav className="tabs">
        {(
          [
            ["documents", "Documents & Ingestion"],
            ["ask", "Agentic Q&A"],
            ["search", "Hybrid Search"],
            ["analytics", "Analytics & Audit"],
          ] as [Tab, string][]
        ).map(([key, label]) => (
          <button
            key={key}
            className={`tab-btn ${tab === key ? "active" : ""}`}
            onClick={() => setTab(key)}
          >
            {label}
          </button>
        ))}
      </nav>

      {docStatusMsg && (
        <div className="card" style={{ padding: "10px 14px" }}>
          <span>{docStatusMsg}</span>
        </div>
      )}

      {tab === "documents" && (
        <>
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Upload &amp; Index PDF</h3>
            <div className="row">
              <input
                type="file"
                accept="application/pdf,.pdf"
                onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
              />
              <select value={strategy} onChange={(e) => setStrategy(e.target.value)}>
                <option value="recursive">Chunking: Recursive</option>
                <option value="sentence">Chunking: Sentence</option>
                <option value="fixed">Chunking: Fixed</option>
              </select>
              <button
                className="btn"
                disabled={!selectedFile || busyDoc}
                onClick={handleUploadAndProcess}
              >
                {busyDoc ? "Processing..." : "Upload & Process"}
              </button>
            </div>
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>Workspace Documents ({docs.length})</h3>
            {docs.length === 0 ? (
              <p className="muted">Upload a PDF above to extract, detect language, chunk, and index it.</p>
            ) : (
              <table>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Title</th>
                    <th>Type</th>
                    <th>Lang</th>
                    <th>Pages</th>
                    <th>Version</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {docs.map((d) => (
                    <tr key={d.id}>
                      <td>#{d.id}</td>
                      <td>{d.title}</td>
                      <td>{d.doc_type ?? "-"}</td>
                      <td>{d.language ?? "-"}</td>
                      <td>{d.page_count}</td>
                      <td>v{d.version}</td>
                      <td>
                        <span className={`badge ${d.status === "indexed" ? "badge-ok" : "badge-warn"}`}>
                          {d.status}
                        </span>
                      </td>
                      <td>
                        <div className="row">
                          <button
                            className="btn btn-secondary"
                            disabled={busyDoc}
                            onClick={() => handleReindex(d.id)}
                          >
                            Re-index
                          </button>
                          <button
                            className="btn btn-danger"
                            disabled={busyDoc}
                            onClick={() => handleDelete(d.id)}
                          >
                            Delete
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </>
      )}

      {tab === "ask" && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Agentic Evidence-Grounded Q&amp;A</h3>
          <form onSubmit={handleAsk} className="row" style={{ marginBottom: 16 }}>
            <input
              style={{ flex: 1, minWidth: 260 }}
              placeholder="Ask a question about your indexed documents (English, Urdu, or Roman-Urdu)..."
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
            />
            <select value={filterDocId} onChange={(e) => setFilterDocId(e.target.value)}>
              <option value="">All Documents</option>
              {docs.map((d) => (
                <option key={d.id} value={d.id}>
                  #{d.id} - {d.title}
                </option>
              ))}
            </select>
            <button className="btn" type="submit" disabled={askBusy}>
              {askBusy ? "Verifying..." : "Ask Agent"}
            </button>
          </form>

          {askResult && (
            <div className="card" style={{ background: "#020617" }}>
              <div className="row" style={{ marginBottom: 10 }}>
                <span className={`badge ${askResult.verified ? "badge-ok" : "badge-warn"}`}>
                  {askResult.verified ? "Evidence Verified" : "Abstained (Insufficient Evidence)"}
                </span>
                <span className="badge">Detected query language: {askResult.language}</span>
                {askResult.contradictions.length > 0 && (
                  <span className="badge badge-err">Contradiction Flagged</span>
                )}
              </div>
              <pre style={{ whiteSpace: "pre-wrap", fontFamily: "inherit", lineHeight: 1.55 }}>
                {askResult.answer}
              </pre>
              {askResult.citations.length > 0 && (
                <div style={{ marginTop: 14 }}>
                  <div className="muted" style={{ marginBottom: 8 }}>CITATIONS</div>
                  {askResult.citations.map((c) => (
                    <div key={c.citation_id} className="card" style={{ padding: 12, marginBottom: 8 }}>
                      <div className="row" style={{ justifyContent: "space-between" }}>
                        <strong>
                          [{c.citation_id}] Document #{c.document_id} · Page {c.page_number}
                        </strong>
                        <span className="muted">Score: {c.score}</span>
                      </div>
                      <p className="muted" style={{ marginBottom: 0 }}>{c.excerpt}</p>
                    </div>
                  ))}
                </div>
              )}
              <div className="muted" style={{ marginTop: 10 }}>
                Trace: {askResult.trace.join(" -> ")}
              </div>
            </div>
          )}
        </div>
      )}

      {tab === "search" && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Hybrid Search &amp; Reranking</h3>
          <form onSubmit={handleSearch} className="row" style={{ marginBottom: 16 }}>
            <input
              style={{ flex: 1, minWidth: 260 }}
              placeholder="Search indexed chunks..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
            <select
              value={searchMode}
              disabled={useRerank}
              onChange={(e) => setSearchMode(e.target.value)}
            >
              <option value="hybrid">Hybrid (BM25 + Vector)</option>
              <option value="bm25">BM25 Lexical</option>
              <option value="semantic">Semantic Vector</option>
            </select>
            <label className="row" style={{ gap: 6 }}>
              <input
                type="checkbox"
                checked={useRerank}
                onChange={(e) => setUseRerank(e.target.checked)}
              />
              <span className="muted">Apply Reranker</span>
            </label>
            <button className="btn" type="submit" disabled={searchBusy}>
              {searchBusy ? "Searching..." : "Search"}
            </button>
          </form>

          {searchHits.map((hit) => (
            <div key={hit.chunk_id} className="card" style={{ background: "#020617", padding: 14 }}>
              <div className="row" style={{ justifyContent: "space-between", marginBottom: 6 }}>
                <strong>
                  Doc #{hit.document_id} · Page {hit.page_number} · Chunk #{hit.chunk_id}
                </strong>
                <span className="badge">
                  Score: {hit.rerank_score ?? hit.score}
                </span>
              </div>
              <p style={{ margin: 0, lineHeight: 1.5 }}>{hit.text}</p>
            </div>
          ))}
        </div>
      )}

      {tab === "analytics" && <AnalyticsPage token={token} />}
    </div>
  );
}
