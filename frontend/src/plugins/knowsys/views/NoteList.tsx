/**
 * Knowsys · Note list view (skeleton, Slice 2.8).
 *
 * Wired to the generated SDK — no hand-rolled fetch (ADR-010).
 * Real note-fetching lands in a follow-up polish PR; this file exists
 * to prove the extension contract, chunk isolation, and SDK plumbing.
 */
import { useEffect } from "react";
import { BookOpen } from "lucide-react";
import { createRigpaClient } from "@sdk";
import {
  selectKnowsysNotes,
  useKnowsysStore,
} from "@/plugins/knowsys/store";

// Client is created once per module load. Slice 2.9 already provides
// the factory over openapi-fetch's typed createClient<paths>().
const client = createRigpaClient({ baseUrl: "" });

export default function NoteList() {
  const notes = useKnowsysStore(selectKnowsysNotes);
  const setNotes = useKnowsysStore((s) => s.setNotes);

  useEffect(() => {
    // Skeleton: prove the SDK typechecks and is callable. We do not
    // hit the backend here yet — real wiring lands in the polish PR.
    void client;
    setNotes([]);
  }, [setNotes]);

  return (
    <section aria-labelledby="knowsys-notes-heading">
      <header
        style={{
          display: "flex",
          alignItems: "center",
          gap: "var(--space-2)",
        }}
      >
        <BookOpen
          aria-hidden
          size={20}
          color="var(--knowsys-accent, var(--color-accent))"
        />
        <h2 id="knowsys-notes-heading" style={{ margin: 0 }}>
          Notes
        </h2>
      </header>
      {notes.length === 0 ? (
        <p style={{ color: "var(--color-muted)" }}>
          No notes yet. Note CRUD wiring lands in a follow-up PR.
        </p>
      ) : (
        <ul>
          {notes.map((n) => (
            <li key={n.id}>{n.title}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
