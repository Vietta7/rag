import React, { useState } from "react";

export default function Sources({ sources }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="sources">
      <button className="sources-toggle" onClick={() => setOpen((o) => !o)}>
        {open ? "▾" : "▸"} Источники ({sources.length})
      </button>
      {open && (
        <div className="sources-list">
          {sources.map((s) => (
            <div key={s.index} className="source-item">
              <div className="source-head">
                <span className="source-badge">[{s.index}]</span>
                <span className="source-name">{s.document_name}</span>
                <span className="source-score">score {s.score}</span>
              </div>
              <div className="source-snippet">{s.snippet}…</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
