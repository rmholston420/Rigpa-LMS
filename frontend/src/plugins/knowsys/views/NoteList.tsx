/**
 * Knowsys · Note list view.
 *
 * Honest empty state: knowsys does not yet mount a list-notes endpoint
 * (the SDK exposes only search, ingest, backlinks, export, import), so
 * this view cannot enumerate notes. It renders whatever the store holds
 * and otherwise states plainly that note listing awaits a backend
 * endpoint. No fabricated data.
 *
 * Awaiting backend endpoint: GET list-notes (not yet mounted).
 */
import { BookOpen } from "lucide-react";
import { Link } from "react-router-dom";
import { selectKnowsysNotes, useKnowsysStore } from "@/plugins/knowsys/store";

export default function NoteList() {
  const notes = useKnowsysStore(selectKnowsysNotes);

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
          Note listing is not available yet; the knowsys backend does not
          expose a list-notes endpoint. Use{" "}
          <Link to="/knowsys/search">Search</Link> to find notes or{" "}
          <Link to="/knowsys/ingest">Ingest</Link> to add one.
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
