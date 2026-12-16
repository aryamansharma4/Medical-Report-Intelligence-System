import { useState } from "react";
import { sendChatQuestion } from "../services/api";

export default function ChatbotPage({ patientId }) {
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSend(e) {
    e.preventDefault();
    if (!patientId) {
      setError("Please select or create a patient above before asking questions.");
      return;
    }
    const trimmed = question.trim();
    if (!trimmed) return;

    const historyPayload = messages.map((m) => ({ role: m.role, content: m.content }));
    const userMsg = { role: "user", content: trimmed };
    setMessages((prev) => [...prev, userMsg]);
    setQuestion("");
    setLoading(true);
    setError("");

    try {
      const res = await sendChatQuestion(patientId, trimmed, historyPayload);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: res.answer,
          toolsUsed: res.tools_used || [],
          sources: res.sources || [],
        },
      ]);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="card stack">
      <div>
        <h2>AI Medical Assistant</h2>
        <p className="muted">
          Ask about your lab values, report comparisons, trends, or medical reference concepts.
        </p>
      </div>

      <div className="chat-window">
        {messages.length === 0 ? (
          <p className="muted">
            Example questions: &ldquo;What is my latest haemoglobin level?&rdquo;, &ldquo;Compare my
            last two reports&rdquo;, or &ldquo;What does low haemoglobin mean?&rdquo;
          </p>
        ) : (
          messages.map((msg, idx) => (
            <div key={idx} className={`chat-msg chat-${msg.role}`}>
              <div className="chat-role">{msg.role === "user" ? "You" : "AI Assistant"}</div>
              <div className="chat-body">{msg.content}</div>
              {msg.toolsUsed?.length > 0 && (
                <div className="chat-meta">
                  Tools used: {msg.toolsUsed.join(", ")}
                </div>
              )}
              {msg.sources?.length > 0 && (
                <div className="chat-sources">
                  <strong>Sources:</strong>
                  <ul>
                    {msg.sources.map((s, sIdx) => (
                      <li key={sIdx}>
                        {s.source_url ? (
                          <a href={s.source_url} target="_blank" rel="noreferrer">
                            {s.title} ({s.source})
                          </a>
                        ) : (
                          `${s.title} (${s.source})`
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          ))
        )}
        {loading && <div className="chat-msg chat-assistant">Thinking and querying tools...</div>}
      </div>

      {error && <p className="error-text">{error}</p>}

      <form className="form-row" onSubmit={handleSend}>
        <input
          type="text"
          className="grow"
          placeholder="Ask a question..."
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          disabled={loading || !patientId}
        />
        <button type="submit" className="btn btn-primary" disabled={loading || !patientId}>
          {loading ? "Sending..." : "Send"}
        </button>
      </form>

      <p className="disclaimer">
        Informational &amp; analytical tool only — never a replacement for professional medical advice.
      </p>
    </section>
  );
}
