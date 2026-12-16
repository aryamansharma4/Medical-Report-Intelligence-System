import { useState } from "react";
import { createPatient } from "../services/api";

export default function PatientSelector({ patients, selectedId, onSelect, onCreated }) {
  const [showForm, setShowForm] = useState(false);
  const [patientCode, setPatientCode] = useState("");
  const [fullName, setFullName] = useState("");
  const [age, setAge] = useState("");
  const [sex, setSex] = useState("");
  const [isSynthetic, setIsSynthetic] = useState(false);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function handleCreate(e) {
    e.preventDefault();
    setError("");
    if (!patientCode.trim()) {
      setError("Patient code is required.");
      return;
    }
    setSaving(true);
    try {
      const created = await createPatient({
        patient_code: patientCode.trim(),
        full_name: fullName.trim() || null,
        age: age ? Number(age) : null,
        sex: sex.trim() || null,
        is_synthetic: isSynthetic,
      });
      setPatientCode("");
      setFullName("");
      setAge("");
      setSex("");
      setIsSynthetic(false);
      setShowForm(false);
      onCreated(created);
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="patient-bar card">
      <div className="patient-bar-row">
        <div className="patient-select-group">
          <label htmlFor="patient-select">Active Patient:</label>
          <select
            id="patient-select"
            value={selectedId || ""}
            onChange={(e) => onSelect(e.target.value ? Number(e.target.value) : null)}
          >
            <option value="">-- Select a patient --</option>
            {patients.map((p) => (
              <option key={p.id} value={p.id}>
                {p.patient_code}
                {p.full_name ? ` — ${p.full_name}` : ""}
                {p.is_synthetic ? " (Synthetic)" : ""}
              </option>
            ))}
          </select>
        </div>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={() => setShowForm((v) => !v)}
        >
          {showForm ? "Cancel" : "+ New Patient"}
        </button>
      </div>

      {showForm && (
        <form className="patient-form" onSubmit={handleCreate}>
          <input
            type="text"
            placeholder="Patient Code (e.g. PAT-001)*"
            value={patientCode}
            onChange={(e) => setPatientCode(e.target.value)}
            required
          />
          <input
            type="text"
            placeholder="Full Name (optional)"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
          />
          <input
            type="number"
            placeholder="Age"
            min="0"
            max="130"
            value={age}
            onChange={(e) => setAge(e.target.value)}
          />
          <select value={sex} onChange={(e) => setSex(e.target.value)}>
            <option value="">Sex (optional)</option>
            <option value="Female">Female</option>
            <option value="Male">Male</option>
            <option value="Other">Other</option>
          </select>
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={isSynthetic}
              onChange={(e) => setIsSynthetic(e.target.checked)}
            />
            Synthetic test record
          </label>
          <button type="submit" className="btn btn-primary" disabled={saving}>
            {saving ? "Saving..." : "Create Patient"}
          </button>
          {error && <p className="error-text">{error}</p>}
        </form>
      )}
    </div>
  );
}
