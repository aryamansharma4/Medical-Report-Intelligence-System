import { useEffect, useState } from "react";
import {
  comparePatientReports,
  getReportMeasurements,
  listPatientReports,
} from "../services/api";

export default function PatientReportsPage({ patientId }) {
  const [reports, setReports] = useState([]);
  const [selectedReportId, setSelectedReportId] = useState(null);
  const [measurements, setMeasurements] = useState([]);
  const [compareIds, setCompareIds] = useState([]);
  const [comparison, setComparison] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!patientId) {
      setReports([]);
      setSelectedReportId(null);
      setMeasurements([]);
      setComparison(null);
      return;
    }
    setError("");
    listPatientReports(patientId)
      .then((data) => {
        setReports(data);
        if (data.length > 0) {
          setSelectedReportId(data[0].id);
        } else {
          setSelectedReportId(null);
          setMeasurements([]);
        }
      })
      .catch((err) => setError(err.message));
  }, [patientId]);

  useEffect(() => {
    if (!patientId || !selectedReportId) return;
    getReportMeasurements(patientId, selectedReportId)
      .then(setMeasurements)
      .catch((err) => setError(err.message));
  }, [patientId, selectedReportId]);

  function toggleCompare(id) {
    setCompareIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  }

  async function handleCompare() {
    setError("");
    try {
      const data = await comparePatientReports(patientId, compareIds);
      setComparison(data);
    } catch (err) {
      setError(err.message);
    }
  }

  if (!patientId) {
    return (
      <section className="card">
        <h2>Patient Reports</h2>
        <p className="muted">Select a patient above to inspect reports and measurements.</p>
      </section>
    );
  }

  return (
    <div className="stack">
      <section className="card stack">
        <div className="row-between">
          <h2>Uploaded Reports</h2>
          <button
            type="button"
            className="btn btn-secondary"
            disabled={reports.length < 2}
            onClick={handleCompare}
          >
            {compareIds.length >= 2
              ? `Compare Selected (${compareIds.length})`
              : "Compare Latest Two"}
          </button>
        </div>

        {error && <p className="error-text">{error}</p>}

        {reports.length === 0 ? (
          <p className="muted">No reports found for this patient.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Compare</th>
                  <th>Filename</th>
                  <th>Type</th>
                  <th>Report Date</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {reports.map((r) => (
                  <tr key={r.id} className={selectedReportId === r.id ? "selected-row" : ""}>
                    <td>
                      <input
                        type="checkbox"
                        checked={compareIds.includes(r.id)}
                        onChange={() => toggleCompare(r.id)}
                      />
                    </td>
                    <td>{r.original_filename}</td>
                    <td>{r.file_type.toUpperCase()}</td>
                    <td>{r.report_date || "—"}</td>
                    <td>{r.processing_status}</td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-small"
                        onClick={() => setSelectedReportId(r.id)}
                      >
                        View Labs
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {selectedReportId && (
        <section className="card stack">
          <h3>Extracted Measurements (Report #{selectedReportId})</h3>
          {measurements.length === 0 ? (
            <p className="muted">No structured measurements extracted for this report.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Test Name</th>
                    <th>Value</th>
                    <th>Unit</th>
                    <th>Reference Range</th>
                    <th>Flag</th>
                    <th>Verification</th>
                  </tr>
                </thead>
                <tbody>
                  {measurements.map((m) => (
                    <tr key={m.id}>
                      <td><strong>{m.test_name}</strong></td>
                      <td>{m.test_value ?? m.test_value_text ?? "—"}</td>
                      <td>{m.unit || "—"}</td>
                      <td>{m.reference_range || "—"}</td>
                      <td>
                        {m.abnormality_flag ? (
                          <span className={`badge badge-${m.abnormality_flag}`}>
                            {m.abnormality_flag}
                          </span>
                        ) : "—"}
                      </td>
                      <td>{m.needs_verification ? "Needs Verification" : "OK"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {comparison && (
        <section className="card stack">
          <h3>Historical Comparison (Reports: {comparison.report_ids.join(", ")})</h3>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Test Name</th>
                  <th>Values Over Time</th>
                  <th>Delta</th>
                  <th>% Change</th>
                  <th>Trend</th>
                </tr>
              </thead>
              <tbody>
                {comparison.comparisons.map((c) => (
                  <tr key={c.test_name}>
                    <td><strong>{c.test_name}</strong></td>
                    <td>
                      {c.entries.map((e) => `${e.date}: ${e.value ?? "—"} ${c.unit || ""}`).join(" → ")}
                    </td>
                    <td>{c.delta ?? "—"}</td>
                    <td>{c.percent_change !== null ? `${c.percent_change}%` : "—"}</td>
                    <td>{c.trend}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="disclaimer">{comparison.disclaimer}</p>
        </section>
      )}
    </div>
  );
}
