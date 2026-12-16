import { useState } from "react";
import { uploadReport } from "../services/api";

export default function UploadReportsPage({ patientId, onUploaded }) {
  const [file, setFile] = useState(null);
  const [reportDate, setReportDate] = useState("");
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    if (!patientId) {
      setError("Please select or create a patient first.");
      return;
    }
    if (!file) {
      setError("Please choose a medical report file to upload.");
      return;
    }
    setUploading(true);
    setError("");
    setResult(null);
    try {
      const data = await uploadReport(patientId, file, reportDate || null);
      setResult(data);
      setFile(null);
      if (onUploaded) onUploaded();
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  }

  function handleDrop(e) {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      setFile(e.dataTransfer.files[0]);
    }
  }

  return (
    <section className="card stack">
      <div>
        <h2>Upload Medical Report</h2>
        <p className="muted">
          Supported formats: <strong>PDF, JPG, PNG, CSV, XLS, XLSX</strong> (max 20 MB).
        </p>
      </div>

      <form className="stack" onSubmit={handleSubmit}>
        <div
          className={`dropzone ${dragging ? "dragging" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
        >
          <p>{file ? `Selected: ${file.name}` : "Drag & drop a report here, or browse below"}</p>
          <input
            type="file"
            accept=".pdf,.jpg,.jpeg,.png,.csv,.xls,.xlsx"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
          />
        </div>

        <div className="form-row">
          <label htmlFor="report-date">Report Date (optional):</label>
          <input
            id="report-date"
            type="date"
            value={reportDate}
            onChange={(e) => setReportDate(e.target.value)}
          />
          <button type="submit" className="btn btn-primary" disabled={uploading || !patientId}>
            {uploading ? "Processing..." : "Upload & Extract"}
          </button>
        </div>
      </form>

      {error && <p className="error-text">{error}</p>}

      {result && (
        <div className="result-box">
          <h3>Extraction Complete</h3>
          <p>
            <strong>Report ID:</strong> {result.report_id} · <strong>Status:</strong>{" "}
            {result.processing_status} · <strong>Measurements Extracted:</strong>{" "}
            {result.measurements_count}
          </p>
          {result.warnings?.length > 0 && (
            <div className="warnings-box">
              <strong>Extraction Warnings (verify manually):</strong>
              <ul>
                {result.warnings.map((w, idx) => (
                  <li key={idx}>{w}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
