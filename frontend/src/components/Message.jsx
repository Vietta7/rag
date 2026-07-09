import React from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";
import { oneDark } from "react-syntax-highlighter/dist/esm/styles/prism";
import Sources from "./Sources.jsx";
import AgentSteps from "./AgentSteps.jsx";

export default function Message({ role, content, sources, steps, streaming }) {
  const isUser = role === "user";
  return (
    <div className={`msg ${isUser ? "msg-user" : "msg-assistant"}`}>
      <div className="msg-avatar">{isUser ? "Я" : "AI"}</div>
      <div className="msg-body">
        {!isUser && steps?.length > 0 && (
          <AgentSteps steps={steps} running={streaming && !content} />
        )}
        {isUser ? (
          <div className="msg-text plain">{content}</div>
        ) : (
          <div className="msg-text">
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              components={{
                code({ inline, className, children, ...props }) {
                  const match = /language-(\w+)/.exec(className || "");
                  if (!inline && match) {
                    return (
                      <SyntaxHighlighter
                        style={oneDark}
                        language={match[1]}
                        PreTag="div"
                        {...props}
                      >
                        {String(children).replace(/\n$/, "")}
                      </SyntaxHighlighter>
                    );
                  }
                  return (
                    <code className="inline-code" {...props}>
                      {children}
                    </code>
                  );
                },
              }}
            >
              {content || (streaming ? "" : "")}
            </ReactMarkdown>
            {streaming && <span className="cursor">▋</span>}
          </div>
        )}
        {!isUser && sources?.length > 0 && <Sources sources={sources} />}
      </div>
    </div>
  );
}
