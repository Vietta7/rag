import React, { useRef } from "react";

export default function ChatInput({ value, onChange, onSend, disabled, onStop, streaming }) {
  const taRef = useRef(null);

  const handleKey = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (!disabled) onSend();
    }
  };

  const autoGrow = (e) => {
    onChange(e.target.value);
    const el = taRef.current;
    if (el) {
      el.style.height = "auto";
      el.style.height = Math.min(el.scrollHeight, 200) + "px";
    }
  };

  return (
    <div className="chat-input">
      <textarea
        ref={taRef}
        rows={1}
        placeholder="Спросите что-нибудь… (Enter — отправить, Shift+Enter — новая строка)"
        value={value}
        onChange={autoGrow}
        onKeyDown={handleKey}
      />
      {streaming ? (
        <button className="send-btn stop" onClick={onStop}>
          ■ Стоп
        </button>
      ) : (
        <button className="send-btn" onClick={onSend} disabled={disabled}>
          ↑
        </button>
      )}
    </div>
  );
}
