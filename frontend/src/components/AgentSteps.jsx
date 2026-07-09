import React, { useState } from "react";

const LABELS = {
  web_search: "Поиск в интернете",
  fetch_page: "Чтение страницы",
};

function StepIcon({ name }) {
  if (name === "web_search") return <span className="step-icon">🔍</span>;
  if (name === "fetch_page") return <span className="step-icon">📄</span>;
  return <span className="step-icon">⚙️</span>;
}

export default function AgentSteps({ steps, running }) {
  const [open, setOpen] = useState(true);
  if (!steps || steps.length === 0) return null;

  return (
    <div className="agent-steps">
      <button className="steps-toggle" onClick={() => setOpen((o) => !o)}>
        {open ? "▾" : "▸"} {running ? "Агент работает…" : "Шаги агента"} ({steps.length})
      </button>
      {open && (
        <div className="steps-list">
          {steps.map((s, i) => (
            <div key={i} className="step-item">
              <div className="step-head">
                <StepIcon name={s.name} />
                <span className="step-label">{LABELS[s.name] || s.name}</span>
                {s.status === "running" && <span className="step-spinner">⏳</span>}
                {s.status === "done" && <span className="step-check">✓</span>}
              </div>

              {s.name === "web_search" && s.query && (
                <div className="step-detail">
                  запрос: <em>{s.query}</em>
                </div>
              )}
              {s.name === "web_search" && s.results?.length > 0 && (
                <div className="step-results">
                  {s.results.map((r, j) => (
                    <a
                      key={j}
                      href={r.url}
                      target="_blank"
                      rel="noreferrer"
                      className="step-result-link"
                      title={r.snippet}
                    >
                      {r.title || r.url}
                    </a>
                  ))}
                </div>
              )}
              {s.name === "fetch_page" && s.url && (
                <div className="step-detail">
                  <a href={s.url} target="_blank" rel="noreferrer">
                    {s.title || s.url}
                  </a>
                  {s.chars ? ` · ${s.chars} символов` : ""}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
