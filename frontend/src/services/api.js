const API_BASE_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, options);
  const contentType = response.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await response.json() : await response.text();
  if (!response.ok) {
    const detail = typeof data === "object" && data?.detail ? data.detail : `Request failed (${response.status})`;
    throw new Error(detail);
  }
  return data;
}

export function checkHealth() {
  return request("/health");
}

export function listPatients(includeSynthetic = true) {
  return request(`/patients?include_synthetic=${includeSynthetic}`);
}

export function createPatient(payload) {
  return request("/patients", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function uploadReport(patientId, file, reportDate) {
  const formData = new FormData();
  formData.append("patient_id", String(patientId));
  if (reportDate) {
    formData.append("report_date", reportDate);
  }
  formData.append("file", file);
  return request("/reports/upload", {
    method: "POST",
    body: formData,
  });
}

export function listPatientReports(patientId) {
  return request(`/patients/${patientId}/reports`);
}

export function getReportMeasurements(patientId, reportId) {
  return request(`/patients/${patientId}/reports/${reportId}/measurements`);
}

export function getPatientEda(patientId, testName) {
  const query = testName ? `?test_name=${encodeURIComponent(testName)}` : "";
  return request(`/patients/${patientId}/eda${query}`);
}

export function comparePatientReports(patientId, reportIds = []) {
  const params = new URLSearchParams();
  reportIds.forEach((id) => params.append("report_ids", String(id)));
  const qs = params.toString();
  return request(`/patients/${patientId}/reports/compare${qs ? `?${qs}` : ""}`);
}

export function analyzeDataset(filePath, columns = null) {
  return request("/datasets/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ file_path: filePath, columns }),
  });
}

export function sendChatQuestion(patientId, question, history = []) {
  return request("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ patient_id: patientId, question, history }),
  });
}
