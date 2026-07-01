/**
 * Knowsys · FSRS review queue (skeleton, Slice 2.8).
 *
 * Real FSRS scheduling and card interaction land in a follow-up PR.
 * Wired to the generated SDK to enforce ADR-010's "no hand-rolled
 * clients" rule.
 */
import { RefreshCw } from "lucide-react";
import { createRigpaClient } from "@sdk";

const client = createRigpaClient({ baseUrl: "" });

export default function ReviewQueue() {
  void client;
  return (
    <section aria-labelledby="knowsys-review-heading">
      <header
        style={{
          display: "flex",
          alignItems: "center",
          gap: "var(--space-2)",
        }}
      >
        <RefreshCw
          aria-hidden
          size={20}
          color="var(--knowsys-accent, var(--color-accent))"
        />
        <h2 id="knowsys-review-heading" style={{ margin: 0 }}>
          Review queue
        </h2>
      </header>
      <p style={{ color: "var(--color-muted)" }}>
        FSRS scheduling UI lands in a follow-up polish PR. This skeleton
        confirms the route is registered and the chunk is code-split.
      </p>
    </section>
  );
}
