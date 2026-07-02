/**
 * ChatMessage — renders one Magi chat turn (Slice 5.11).
 *
 * User and assistant roles render distinctly. Assistant `evidenceRefs`
 * render as citation links (anchor tags). House rule: no emojis, no
 * markdown italics in UI copy.
 */
import type { ChatMessageView } from "../types";

export interface ChatMessageProps {
  message: ChatMessageView;
}

export default function ChatMessage({ message }: ChatMessageProps) {
  const isAssistant = message.role === "assistant";
  return (
    <article
      data-role={message.role}
      aria-label={`${message.role} message`}
      style={{
        display: "flex",
        flexDirection: "column",
        gap: "var(--space-1)",
        padding: "var(--space-2) var(--space-3)",
        margin: "var(--space-2) 0",
        borderRadius: 8,
        border: "1px solid var(--color-border)",
        borderLeft: isAssistant
          ? "3px solid var(--magi-accent, var(--color-accent))"
          : "3px solid var(--color-border)",
        background: isAssistant ? "var(--color-surface, transparent)" : "transparent",
      }}
    >
      <header
        style={{
          fontSize: 12,
          fontWeight: 600,
          color: isAssistant
            ? "var(--magi-accent, var(--color-accent))"
            : "var(--color-muted)",
        }}
      >
        {isAssistant ? "Council" : "You"}
      </header>
      <div style={{ whiteSpace: "pre-wrap" }}>{message.content}</div>
      {isAssistant && message.evidenceRefs.length > 0 && (
        <footer aria-label="Citations" style={{ marginTop: "var(--space-1)" }}>
          <span
            style={{
              fontSize: 12,
              color: "var(--color-muted)",
              marginRight: "var(--space-2)",
            }}
          >
            Citations
          </span>
          <ul
            style={{
              listStyle: "none",
              display: "flex",
              flexWrap: "wrap",
              gap: "var(--space-2)",
              padding: 0,
              margin: 0,
            }}
          >
            {message.evidenceRefs.map((ref, i) => (
              <li key={`${ref}-${i}`}>
                <a
                  href={ref}
                  className="magi-citation"
                  data-testid="magi-citation"
                  rel="noreferrer"
                  target="_blank"
                >
                  {ref}
                </a>
              </li>
            ))}
          </ul>
        </footer>
      )}
    </article>
  );
}
