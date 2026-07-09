import React, { useEffect, useRef, useState } from "react";
import { api } from "../api/client.js";

export default function DocumentsPanel({ onClose }) {
  const [docs, setDocs] = useState([]);
  const [url, setUrl] = useState("");
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef(null);

  const refresh = async () => {
    try {
      setDocs(await api.listDocuments());
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 2500); // poll while processing
    return () => clearInterval(t);
  }, []);

  const handleFiles = async (files) => {
    setUploading(true);
    try {
      for (const f of files) {
        await api.uploadDocument(f);
      }
      await refresh();
    } catch (e) {
      alert("Ошибка загрузки: " + e.message);
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const handleUrl = async () => {
    if (!url.trim()) return;
    try {
      await api.ingestUrl(url.trim());
      setUrl("");
      await refresh();
    } catch (e) {
      alert("Ошибка: " + e.message);
    }
  };

  const handleDelete = async (id) => {
    await api.deleteDocument(id);
    await refresh();
  };

  const statusLabel = (d) => {
    if (d.status === "ready") return `✅ ${d.num_chunks} фрагм.`;
    if (d.status === "processing") return "⏳ обработка…";
    if (d.status === "error") return `❌ ${d.error || "ошибка"}`;
    return d.status;
  };

  return (
    <div className="docs-overlay" onClick={onClose}>
      <div className="docs-panel" onClick={(e) => e.stopPropagation()}>
        <div className="docs-header">
          <h2>Документы для поиска</h2>
          <button className="close-btn" onClick={onClose}>
            ✕
          </button>
        </div>

        <div className="docs-actions">
          <div
            className="dropzone"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              handleFiles(Array.from(e.dataTransfer.files));
            }}
            onClick={() => fileRef.current?.click()}
          >
            {uploading
              ? "Загрузка…"
              : "Перетащите файлы сюда или нажмите (PDF, DOCX, TXT, MD, код, CSV, JSON)"}
            <input
              ref={fileRef}
              type="file"
              multiple
              hidden
              onChange={(e) => handleFiles(Array.from(e.target.files))}
            />
          </div>

          <div className="url-row">
            <input
              type="text"
              placeholder="https:// адрес веб-страницы"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleUrl()}
            />
            <button onClick={handleUrl}>Добавить URL</button>
          </div>
        </div>

        <div className="docs-list">
          {docs.length === 0 && <div className="empty-hint">Нет документов</div>}
          {docs.map((d) => (
            <div key={d.id} className="doc-item">
              <div className="doc-info">
                <span className="doc-name">{d.name}</span>
                <span className={`doc-status status-${d.status}`}>
                  {statusLabel(d)}
                </span>
              </div>
              <button className="doc-del" onClick={() => handleDelete(d.id)}>
                Удалить
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
