import { useEffect, useState } from "react";
import { getPatientEda, listPatientReports } from "../services/api";

export default function DashboardPage({ patientId }) {
  const [reports, setReports] = useState([]);
  const [eda, setEda] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!patientId) {
      setReports([]);
      setEda(null);
      return;
    }
    setLoading(true);
    setError("");
    Promise.all([listPatientReports(patientId), getPatientEda(patientId)])
      .then(([reps, edaData]) => {
        setReports(reps);
        setEda(edaData);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [patientId]);

  if (!patientId) {
    return (
      <section className="card">
        <h2>Dashboard</h2>
        <p className="muted">Select or create a patient above to view their medical report summary.</p>
      </section>
    );
  }

  if (loading) {
    return <section className="card"><p>Loading dashboard...</p></section>;
  }

  if (error) {
    return <section className="card"><p className="error-text">{error}</p></section>;
  }

  const testEntries = eda ? Object.entries(eda.tests || {}) : [];
  const unusual = eda?.unusual_values || [];

  return (
    <div className="stack">
      <div className="stats-grid">
        <div className="card stat-card">
          <span className="stat-label">Uploaded Reports</span>
          <strong className="stat-value">{reports.length}</strong>
        </div>
        <div className="card stat-card">
          <span className="stat-label">Tracked Lab Tests</span>
          <strong className="stat-value">{testEntries.length}</strong>
        </div>
        <div className="card stat-card">
          <span className="stat-label">Flagged Values</span>
          <strong className="stat-value">{unusual.length}</strong>
        </div>
        <div className="card stat-card">
          <span className="stat-label">Missing Numeric Values</span>
          <strong className="stat-value">{eda?.missing_value_count ?? 0}</strong>
        </div>
      </div>

      <section className="card">
        <h3>Latest Lab Summary</h3>
        {testEntries.length === 0 ? (
          <p className="muted">No lab measurements recorded yet. Upload a report to begin.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Test Name</th>
                  <th>Latest Value</th>
                  <th>Unit</th>
                  <th>Mean</th>
                  <th>Min / Max</th>
                  <th>Latest Date</th>
                </tr>
              </thead>
              <tbody>
                {testEntries.map(([name, info]) => (
                  <tr key={name}>
                    <td><strong>{name}</strong></td>
                    <td>{info.latest_value ?? "—"}</td>
                    <td>{info.unit || "—"}</td>
                    <td>{info.mean ?? "—"}</td>
                    <td>{info.min ?? "—"} / {info.max ?? "—"}</td>
                    <td>{info.latest_date}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card">
        <h3>Recent Activity</h3>
        {reports.length === 0 ? (
          <p className="muted">No reports uploaded yet.</p>
        ) : (
          <ul className="activity-list">
            {reports.slice(0, 5).map((r) => (
              <li key={r.id}>
                <span><strong>{r.original_filename}</strong> ({r.file_type.toUpperCase()})</span>
                <span className="muted">
                  {r.report_date || "No date"} · {r.processing_status}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
