import React from "react";

export default function Sidebar({
  conversations,
  activeId,
  onSelect,
  onNew,
  onDelete,
  onOpenDocs,
}) {
  return (
    <aside className="sidebar">
      <button className="new-chat-btn" onClick={onNew}>
        + Новый чат
      </button>

      <div className="conv-list">
        {conversations.length === 0 && (
          <div className="empty-hint">Пока нет диалогов</div>
        )}
        {conversations.map((c) => (
          <div
            key={c.id}
            className={`conv-item ${c.id === activeId ? "active" : ""}`}
            onClick={() => onSelect(c.id)}
          >
            <span className="conv-title">{c.title}</span>
            <button
              className="conv-del"
              title="Удалить"
              onClick={(e) => {
                e.stopPropagation();
                onDelete(c.id);
              }}
            >
              ✕
            </button>
          </div>
        ))}
      </div>

      <button className="docs-btn" onClick={onOpenDocs}>
        📄 Документы
      </button>
    </aside>
  );
}
