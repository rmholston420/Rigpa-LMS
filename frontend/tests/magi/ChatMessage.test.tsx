/**
 * Slice 5.11 acceptance: ChatMessage renders user vs assistant roles
 * distinctly, and assistant evidence refs render as citation links.
 */
import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import ChatMessage from "@/plugins/magi/components/ChatMessage";
import type { ChatMessageView } from "@/plugins/magi/types";

describe("ChatMessage", () => {
  it("renders a user message with the user label and no citations", () => {
    const msg: ChatMessageView = {
      id: "u1",
      role: "user",
      content: "What is right action?",
      evidenceRefs: [],
    };
    render(<ChatMessage message={msg} />);
    expect(screen.getByText("You")).toBeInTheDocument();
    expect(screen.getByText("What is right action?")).toBeInTheDocument();
    expect(screen.getByLabelText("user message")).toHaveAttribute(
      "data-role",
      "user",
    );
    expect(screen.queryByTestId("magi-citation")).not.toBeInTheDocument();
  });

  it("renders an assistant message with the council label", () => {
    const msg: ChatMessageView = {
      id: "a1",
      role: "assistant",
      content: "Consider the middle way.",
      evidenceRefs: [],
    };
    render(<ChatMessage message={msg} />);
    expect(screen.getByText("Council")).toBeInTheDocument();
    expect(screen.getByLabelText("assistant message")).toHaveAttribute(
      "data-role",
      "assistant",
    );
  });

  it("renders assistant evidence refs as citation links", () => {
    const msg: ChatMessageView = {
      id: "a2",
      role: "assistant",
      content: "See the sources.",
      evidenceRefs: ["https://example.test/doc-1", "gnosis://report/42"],
    };
    render(<ChatMessage message={msg} />);
    const links = screen.getAllByTestId("magi-citation");
    expect(links).toHaveLength(2);
    expect(links[0]!.tagName).toBe("A");
    expect(links[0]!).toHaveAttribute("href", "https://example.test/doc-1");
    expect(links[1]!).toHaveAttribute("href", "gnosis://report/42");
  });
});
