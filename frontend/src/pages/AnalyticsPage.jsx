import { useEffect, useState } from "react";
import {
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  Legend,
  LinearScale,
  LineElement,
  PointElement,
  Title,
  Tooltip,
} from "chart.js";
import { Bar, Line } from "react-chartjs-2";
import { analyzeDataset, getPatientEda } from "../services/api";

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Title,
  Tooltip,
  Legend
);

export default function AnalyticsPage({ patientId }) {
  const [eda, setEda] = useState(null);
  const [selectedTest, setSelectedTest] = useState("");
  const [datasetPath, setDatasetPath] = useState("data/raw/nhanes/GLU_J.xpt");
  const [datasetStats, setDatasetStats] = useState(null);
  const [selectedDatasetCol, setSelectedDatasetCol] = useState("");
  const [loadingDataset, setLoadingDataset] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!patientId) {
      setEda(null);
      setSelectedTest("");
      return;
    }
    getPatientEda(patientId)
      .then((data) => {
        setEda(data);
        const keys = Object.keys(data.tests || {});
        setSelectedTest(keys[0] || "");
      })
      .catch((err) => setError(err.message));
  }, [patientId]);

  async function handleAnalyzeDataset(e) {
    e.preventDefault();
    setLoadingDataset(true);
    setError("");
    try {
      const data = await analyzeDataset(datasetPath.trim());
      setDatasetStats(data);
      const numCols = Object.keys(data.numeric_summary || {});
      setSelectedDatasetCol(numCols.find((c) => c !== "SEQN") || numCols[0] || "");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingDataset(false);
    }
  }

  const testNames = Object.keys(eda?.tests || {});
  const activeTest = selectedTest && eda?.tests?.[selectedTest];
  const lineData = activeTest
    ? {
        labels: activeTest.chart_series.labels,
        datasets: [
          {
            label: `${selectedTest} (${activeTest.unit || "value"})`,
            data: activeTest.chart_series.values,
            borderColor: "#1d6fa5",
            backgroundColor: "rgba(29, 111, 165, 0.15)",
            tension: 0.2,
          },
        ],
      }
    : null;

  const activeColStats = selectedDatasetCol && datasetStats?.numeric_summary?.[selectedDatasetCol];
  const barData = activeColStats
    ? {
        labels: activeColStats.histogram.bin_edges
          .slice(0, -1)
          .map((edge, idx) => `${edge} – ${activeColStats.histogram.bin_edges[idx + 1]}`),
        datasets: [
          {
            label: `${selectedDatasetCol} Distribution`,
            data: activeColStats.histogram.counts,
            backgroundColor: "#1d6fa5",
          },
        ],
      }
    : null;

  return (
    <div className="stack">
      <section className="card stack">
        <div className="row-between">
          <h2>Patient Lab Trends</h2>
          {testNames.length > 0 && (
            <select value={selectedTest} onChange={(e) => setSelectedTest(e.target.value)}>
              {testNames.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          )}
        </div>

        {!patientId ? (
          <p className="muted">Select a patient above to visualize lab trends.</p>
        ) : !lineData ? (
          <p className="muted">No numeric measurements available for charting yet.</p>
        ) : (
          <div className="chart-box">
            <Line data={lineData} options={{ responsive: true, maintainAspectRatio: false }} />
          </div>
        )}
      </section>

      <section className="card stack">
        <h2>Multi-Patient Dataset EDA</h2>
        <form className="form-row" onSubmit={handleAnalyzeDataset}>
          <input
            type="text"
            className="grow"
            value={datasetPath}
            onChange={(e) => setDatasetPath(e.target.value)}
            placeholder="e.g. data/raw/nhanes/GLU_J.xpt"
          />
          <button type="submit" className="btn btn-primary" disabled={loadingDataset}>
            {loadingDataset ? "Analyzing..." : "Analyze Dataset"}
          </button>
        </form>

        {error && <p className="error-text">{error}</p>}

        {datasetStats && (
          <div className="stack">
            <p>
              <strong>File:</strong> {datasetStats.file} · <strong>Rows:</strong>{" "}
              {datasetStats.row_count} · <strong>Columns:</strong> {datasetStats.column_count}
            </p>

            {Object.keys(datasetStats.numeric_summary || {}).length > 0 && (
              <div className="form-row">
                <label htmlFor="col-select">Numeric Column:</label>
                <select
                  id="col-select"
                  value={selectedDatasetCol}
                  onChange={(e) => setSelectedDatasetCol(e.target.value)}
                >
                  {Object.keys(datasetStats.numeric_summary).map((col) => (
                    <option key={col} value={col}>
                      {col}
                    </option>
                  ))}
                </select>
              </div>
            )}

            {activeColStats && (
              <div className="stats-grid">
                <div className="card stat-card">
                  <span className="stat-label">Mean</span>
                  <strong className="stat-value">{activeColStats.mean}</strong>
                </div>
                <div className="card stat-card">
                  <span className="stat-label">Median</span>
                  <strong className="stat-value">{activeColStats.median}</strong>
                </div>
                <div className="card stat-card">
                  <span className="stat-label">Min / Max</span>
                  <strong className="stat-value">{activeColStats.min} / {activeColStats.max}</strong>
                </div>
                <div className="card stat-card">
                  <span className="stat-label">IQR Outliers</span>
                  <strong className="stat-value">{activeColStats.iqr_outlier_count}</strong>
                </div>
              </div>
            )}

            {barData && (
              <div className="chart-box">
                <Bar data={barData} options={{ responsive: true, maintainAspectRatio: false }} />
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
