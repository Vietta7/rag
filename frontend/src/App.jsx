import React, { useEffect, useRef, useState } from "react";
import Sidebar from "./components/Sidebar.jsx";
import Message from "./components/Message.jsx";
import ChatInput from "./components/ChatInput.jsx";
import DocumentsPanel from "./components/DocumentsPanel.jsx";
import { api, streamChat } from "./api/client.js";

export default function App() {
  const [conversations, setConversations] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [models, setModels] = useState([]);
  const [model, setModel] = useState("");
  const [useRag, setUseRag] = useState(true);
  const [useWeb, setUseWeb] = useState(false);
  const [showDocs, setShowDocs] = useState(false);

  const abortRef = useRef(null);
  const scrollRef = useRef(null);

  // Load models + conversations on mount
  useEffect(() => {
    api.listModels().then((d) => {
      setModels(d.models);
      setModel(d.default);
    });
    refreshConversations();
  }, []);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, streaming]);

  const refreshConversations = async () => {
    setConversations(await api.listConversations());
  };

  const loadConversation = async (id) => {
    setActiveId(id);
    const conv = await api.getConversation(id);
    setMessages(conv.messages || []);
    if (conv.model) setModel(conv.model);
  };

  const newChat = () => {
    setActiveId(null);
    setMessages([]);
  };

  const deleteConv = async (id) => {
    await api.deleteConversation(id);
    if (id === activeId) newChat();
    await refreshConversations();
  };

  const send = async () => {
    const text = input.trim();
    if (!text || streaming) return;

    setInput("");
    const userMsg = { id: "tmp-u", role: "user", content: text, sources: [] };
    const assistantMsg = { id: "tmp-a", role: "assistant", content: "", sources: [], steps: [] };
    setMessages((m) => [...m, userMsg, assistantMsg]);
    setStreaming(true);

    const controller = new AbortController();
    abortRef.current = controller;
    let convId = activeId;

    const updateLast = (patch) =>
      setMessages((m) => {
        const copy = [...m];
        const last = copy[copy.length - 1];
        copy[copy.length - 1] = typeof patch === "function" ? patch(last) : { ...last, ...patch };
        return copy;
      });

    await streamChat(
      { conversationId: activeId, message: text, model, useRag, useWeb },
      {
        signal: controller.signal,
        onMeta: (meta) => {
          convId = meta.conversation_id;
          updateLast((last) => ({ ...last, sources: meta.sources || [] }));
        },
        onToolCall: (tc) => {
          updateLast((last) => ({
            ...last,
            steps: [
              ...(last.steps || []),
              { name: tc.name, query: tc.arguments?.query, url: tc.arguments?.url, status: "running" },
            ],
          }));
        },
        onToolResult: (tr) => {
          updateLast((last) => {
            const steps = [...(last.steps || [])];
            for (let i = steps.length - 1; i >= 0; i--) {
              if (steps[i].name === tr.name && steps[i].status === "running") {
                steps[i] = {
                  ...steps[i],
                  status: "done",
                  results: tr.payload?.results,
                  title: tr.payload?.title,
                  url: tr.payload?.url || steps[i].url,
                  chars: tr.payload?.chars,
                };
                break;
              }
            }
            return { ...last, steps };
          });
        },
        onWebSources: (srcs) => {
          updateLast((last) => ({
            ...last,
            sources: [
              ...(last.sources || []),
              ...srcs.map((s, i) => ({
                index: (last.sources?.length || 0) + i + 1,
                document_name: s.title || s.url,
                url: s.url,
                snippet: "",
                score: null,
              })),
            ],
          }));
        },
        onToken: (tok) => {
          updateLast((last) => ({ ...last, content: last.content + tok }));
        },
        onError: (err) => {
          updateLast((last) => ({
            ...last,
            content: last.content + `\n\n⚠️ Ошибка: ${err.message}`,
          }));
        },
        onDone: async () => {
          setStreaming(false);
          abortRef.current = null;
          if (!activeId && convId) setActiveId(convId);
          await refreshConversations();
        },
      }
    );
    setStreaming(false);
  };

  const stop = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setStreaming(false);
  };

  return (
    <div className="app">
      <Sidebar
        conversations={conversations}
        activeId={activeId}
        onSelect={loadConversation}
        onNew={newChat}
        onDelete={deleteConv}
        onOpenDocs={() => setShowDocs(true)}
      />

      <main className="main">
        <header className="topbar">
          <div className="brand">Local ChatGPT · RAG</div>
          <div className="controls">
            <label className="rag-toggle">
              <input
                type="checkbox"
                checked={useRag}
                onChange={(e) => setUseRag(e.target.checked)}
              />
              Поиск по документам
            </label>
            <label className="rag-toggle">
              <input
                type="checkbox"
                checked={useWeb}
                onChange={(e) => setUseWeb(e.target.checked)}
              />
              🌐 Интернет
            </label>
            <select value={model} onChange={(e) => setModel(e.target.value)}>
              {models.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>
        </header>

        <div className="messages" ref={scrollRef}>
          {messages.length === 0 && (
            <div className="welcome">
              <h1>Локальный ассистент с поиском по документам</h1>
              <p>
                Загрузите документы во вкладке «Документы» и задавайте вопросы —
                ответы будут опираться на их содержимое с указанием источников.
              </p>
            </div>
          )}
          {messages.map((m, i) => (
            <Message
              key={m.id + i}
              role={m.role}
              content={m.content}
              sources={m.sources}
              steps={m.steps}
              streaming={streaming && i === messages.length - 1 && m.role === "assistant"}
            />
          ))}
        </div>

        <ChatInput
          value={input}
          onChange={setInput}
          onSend={send}
          disabled={streaming}
          streaming={streaming}
          onStop={stop}
        />
      </main>

      {showDocs && <DocumentsPanel onClose={() => setShowDocs(false)} />}
    </div>
  );
}
