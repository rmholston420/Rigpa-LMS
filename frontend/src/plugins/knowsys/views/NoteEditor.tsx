/**
 * Knowsys · Note editor view (skeleton, Slice 2.8).
 *
 * Imports TipTap 2.5 to prove tree-shaking + chunk isolation. Real
 * editor UX (slash commands, backlinks, autosave) lands in a follow-up
 * polish PR.
 *
 * SDK is imported to enforce the "no hand-rolled clients" rule from
 * ADR-010; the fetch is not yet wired.
 */
import { useParams } from "react-router-dom";
import { FileText } from "lucide-react";
import { EditorContent, useEditor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import { createRigpaClient } from "@sdk";

const client = createRigpaClient({ baseUrl: "" });

export default function NoteEditor() {
  const { id } = useParams<{ id: string }>();
  const editor = useEditor({
    extensions: [StarterKit],
    content: `<p>Note ${id ?? "?"} — editor skeleton. Real wiring in a follow-up PR.</p>`,
  });

  // Silence unused-var check while the SDK is not yet wired.
  void client;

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
