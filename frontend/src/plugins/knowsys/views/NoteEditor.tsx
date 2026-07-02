/**
 * Knowsys · Note editor view.
 *
 * TipTap runs as a purely local draft surface. There is no note-save or
 * get-note endpoint in the knowsys SDK yet, so nothing here is persisted;
 * the UI states this plainly rather than implying autosave. No fabricated
 * data or fake fetches.
 *
 * Awaiting backend endpoints: GET get-note and POST note-save (not yet
 * mounted).
 */
import { useParams } from "react-router-dom";
import { FileText } from "lucide-react";
import { EditorContent, useEditor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";

export default function NoteEditor() {
  const { id } = useParams<{ id: string }>();
  const editor = useEditor({
    extensions: [StarterKit],
    content: `<p>Local draft for note ${id ?? "?"}.</p>`,
  });

  return (
    <section aria-labelledby="knowsys-editor-heading">
      <header
        style={{
          display: "flex",
          alignItems: "center",
          gap: "var(--space-2)",
        }}
      >
        <FileText
          aria-hidden
          size={20}
          color="var(--knowsys-accent, var(--color-accent))"
        />
        <h2 id="knowsys-editor-heading" style={{ margin: 0 }}>
          Editor
        </h2>
      </header>
      <p style={{ color: "var(--color-muted)" }}>
        Local draft only, not yet persisted (no note API).
      </p>
      <div
        style={{
          border: "1px solid var(--color-border)",
          borderRadius: 4,
          padding: "var(--space-3)",
          marginTop: "var(--space-3)",
        }}
      >
        <EditorContent editor={editor} />
      </div>
    </section>
  );
}
