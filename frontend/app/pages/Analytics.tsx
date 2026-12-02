import React, { useEffect, useState } from "react";
import { api, AnalyticsSummary, AuditEntry } from "../../src/api";

interface Props {
  token?: string | null;
}

export const AnalyticsPage: React.FC<Props> = ({ token = null }) => {
  const [data, setData] = useState<AnalyticsSummary | null>(null);
  const [logs, setLogs] = useState<AuditEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const loadSummary = async () => {
    setLoading(true);
    try {
      const [summary, audit] = await Promise.all([
        api.analyticsSummary(token),
        api.auditLogs(token).catch(() => []),
      ]);
      setData(summary);
      setLogs(audit);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load analytics");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSummary();
  }, [token]);

  if (loading) {
    return <div className="card muted">Loading VeriKnow AI analytics...</div>;
  }

  if (error || !data) {
    return <div className="card badge-err">Unable to load analytics: {error ?? "Unknown error"}</div>;
  }

  const maxLatency = Math.max(
    ...(data.retrieval.recent_latencies_ms.length ? data.retrieval.recent_latencies_ms : [1])
  );
  const totalAgentic = data.agentic.verified + data.agentic.abstained;
  const verificationRate =
    totalAgentic > 0 ? Math.round((data.agentic.verified / totalAgentic) * 100) : 100;

  return (
    <div>
      <div className="row" style={{ justifyContent: "space-between", marginBottom: 14 }}>
        <div>
          <h2 style={{ margin: 0 }}>Telemetry & Audit Overview</h2>
          <p className="muted">Corpus ingestion, hybrid retrieval latency, and verification telemetry</p>
        </div>
        <button className="btn btn-secondary" onClick={loadSummary}>
          Refresh
        </button>
      </div>

      <div className="grid-4" style={{ marginBottom: 16 }}>
        <div className="card">
          <div className="muted">DOCUMENTS</div>
          <div style={{ fontSize: "1.8rem", fontWeight: 700, marginTop: 6 }}>{data.documents.total}</div>
          <div className="muted">{data.pages_total} extracted pages</div>
        </div>
        <div className="card">
          <div className="muted">INDEXED CHUNKS</div>
          <div style={{ fontSize: "1.8rem", fontWeight: 700, marginTop: 6 }}>{data.chunks_total}</div>
          <div className="muted">Hybrid BM25 + Vector</div>
        </div>
        <div className="card">
          <div className="muted">RETRIEVAL P95</div>
          <div style={{ fontSize: "1.8rem", fontWeight: 700, marginTop: 6 }}>
            {data.retrieval.p95_latency_ms} ms
          </div>
          <div className="muted">Avg {data.retrieval.avg_latency_ms} ms</div>
        </div>
        <div className="card">
          <div className="muted">VERIFICATION RATE</div>
          <div style={{ fontSize: "1.8rem", fontWeight: 700, marginTop: 6 }}>{verificationRate}%</div>
          <div className="muted">
            {data.agentic.verified} verified / {data.agentic.abstained} abstained
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Documents by Status</h3>
          {Object.entries(data.documents.by_status).map(([status, count]) => {
            const pct = data.documents.total ? Math.round((count / data.documents.total) * 100) : 0;
            return (
              <div key={status} style={{ marginBottom: 12 }}>
                <div className="row" style={{ justifyContent: "space-between", marginBottom: 4 }}>
                  <span style={{ textTransform: "capitalize" }}>{status}</span>
                  <span className="muted">{count}</span>
                </div>
                <div className="bar-track">
                  <div className="bar-fill" style={{ width: `${pct}%` }} />
                </div>
              </div>
            );
          })}
          {Object.keys(data.documents.by_status).length === 0 && (
            <div className="muted">No documents ingested yet.</div>
          )}
        </div>

        <div className="card">
          <h3 style={{ marginTop: 0 }}>Recent Retrieval Latencies (ms)</h3>
          <div className="spark-wrap">
            {data.retrieval.recent_latencies_ms.map((ms, idx) => {
              const heightPct = Math.max(8, Math.round((ms / maxLatency) * 100));
              return (
                <div
                  key={idx}
                  title={`${ms} ms`}
                  className="spark-bar"
                  style={{ height: `${heightPct}%` }}
                />
              );
            })}
            {data.retrieval.recent_latencies_ms.length === 0 && (
              <div className="muted">Run a search or Q&amp;A query to capture latency samples.</div>
            )}
          </div>
        </div>
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Recent Workspace Audit Events</h3>
        {logs.length === 0 ? (
          <div className="muted">No audit events recorded yet.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Action</th>
                <th>Target</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {logs.slice(0, 12).map((entry) => (
                <tr key={entry.id}>
                  <td>
                    <span className="badge">{entry.action}</span>
                  </td>
                  <td className="muted">
                    {entry.target_type} #{entry.target_id ?? "-"}
                  </td>
                  <td>{entry.details ?? "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
};

export default AnalyticsPage;
