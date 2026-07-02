/**
 * Slice 5.11 acceptance: CouncillorInspector is collapsed by default,
 * expands on click, and renders the aggregate resolution fields from the
 * done frame (Option A — no fabricated per-councillor data).
 */
import { beforeEach, describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import CouncillorInspector from "@/plugins/magi/components/CouncillorInspector";
import { useMagiStore } from "@/plugins/magi/store";

describe("CouncillorInspector", () => {
  beforeEach(() => {
    useMagiStore.setState({ inspectorOpen: false, lastResolution: null });
  });

  it("is collapsed by default (body hidden)", () => {
    render(<CouncillorInspector />);
    const toggle = screen.getByRole("button");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByTestId("inspector-strategy")).not.toBeInTheDocument();
  });

  it("expands on click", () => {
    render(<CouncillorInspector />);
    fireEvent.click(screen.getByRole("button"));
    const toggle = screen.getByRole("button");
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    // With no resolution yet, expanded shows the empty-state copy.
    expect(
      screen.getByText(/No resolution yet/i),
    ).toBeInTheDocument();
  });

  it("renders the aggregate resolution fields when expanded", () => {
    useMagiStore.setState({
      inspectorOpen: true,
      lastResolution: {
        council_id: "c-1",
        strategy_used: "WEIGHTED",
        dissent_summary: "Melchior dissented on framing.",
        evidence_refs: ["https://example.test/a", "https://example.test/b"],
      },
    });
    render(<CouncillorInspector />);
    expect(screen.getByTestId("inspector-strategy")).toHaveTextContent(
      "WEIGHTED",
    );
    expect(screen.getByTestId("inspector-dissent")).toHaveTextContent(
      "Melchior dissented on framing.",
    );
    const cites = screen.getAllByTestId("inspector-citation");
    expect(cites).toHaveLength(2);
    expect(cites[0]!.tagName).toBe("A");
    expect(
      screen.getByText("Per-councillor detail not yet available."),
    ).toBeInTheDocument();
  });
});
