import { useEffect, useState } from "react";
import PatientSelector from "./components/PatientSelector";
import AnalyticsPage from "./pages/AnalyticsPage";
import ChatbotPage from "./pages/ChatbotPage";
import DashboardPage from "./pages/DashboardPage";
import PatientReportsPage from "./pages/PatientReportsPage";
import UploadReportsPage from "./pages/UploadReportsPage";
import { checkHealth, listPatients } from "./services/api";

const NAV_ITEMS = [
  "Dashboard",
  "Upload Reports",
  "Patient Reports",
  "Analytics",
  "AI Chatbot",
];

export default function App() {
  const [activeTab, setActiveTab] = useState("Dashboard");
  const [health, setHealth] = useState({ status: "checking", detail: "" });
  const [patients, setPatients] = useState([]);
  const [selectedPatientId, setSelectedPatientId] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    checkHealth()
      .then((data) => setHealth({ status: data.status || "ok", detail: data.environment || "" }))
      .catch((err) => setHealth({ status: "offline", detail: err.message }));

    listPatients()
      .then((data) => {
        setPatients(data);
        if (data.length > 0) {
          setSelectedPatientId(data[0].id);
        }
      })
      .catch(() => {});
  }, []);

  function handlePatientCreated(created) {
    setPatients((prev) => [...prev, created]);
    setSelectedPatientId(created.id);
  }

  return (
    <div className="app-shell">
      <header className="app-header">
        <div>
          <h1>Medical Report Intelligence System</h1>
          <p className="subtitle">
            AI-powered extraction, analysis, and medical knowledge assistant
          </p>
        </div>
        <div className={`health-badge health-${health.status}`}>
          <span className="dot" />
          Backend: {health.status}
        </div>
      </header>

      <PatientSelector
        patients={patients}
        selectedId={selectedPatientId}
        onSelect={setSelectedPatientId}
        onCreated={handlePatientCreated}
      />

      <nav className="nav-tabs" aria-label="Primary navigation">
        {NAV_ITEMS.map((item) => (
          <button
            key={item}
            type="button"
            className={`nav-tab ${activeTab === item ? "active" : ""}`}
            onClick={() => setActiveTab(item)}
          >
            {item}
          </button>
        ))}
      </nav>

      <main className="main-content" key={refreshKey}>
        {activeTab === "Dashboard" && <DashboardPage patientId={selectedPatientId} />}
        {activeTab === "Upload Reports" && (
          <UploadReportsPage
            patientId={selectedPatientId}
            onUploaded={() => setRefreshKey((k) => k + 1)}
          />
        )}
        {activeTab === "Patient Reports" && <PatientReportsPage patientId={selectedPatientId} />}
        {activeTab === "Analytics" && <AnalyticsPage patientId={selectedPatientId} />}
        {activeTab === "AI Chatbot" && <ChatbotPage patientId={selectedPatientId} />}
      </main>
    </div>
  );
}
