/**
 * Knowsys · FSRS review queue.
 *
 * Honest empty state: no review or FSRS scheduling endpoint is mounted in
 * the knowsys SDK yet, so there is no queue to render and no fabricated
 * cards are shown. The view states plainly that review is unavailable.
 *
 * Awaiting backend endpoint: GET review-queue (FSRS, not yet mounted).
 */
import { RefreshCw } from "lucide-react";

export default function ReviewQueue() {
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
        No cards to review. The review queue is unavailable until the FSRS
        review API is mounted.
      </p>
    </section>
  );
}
