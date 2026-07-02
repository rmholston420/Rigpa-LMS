/**
 * Knowsys · Ingest view.
 *
 * Uploads a single document to the live ingestion endpoint
 * (POST /api/v1/knowsys/ingest/upload) as multipart/form-data through the
 * generated SDK — no hand-rolled fetch (ADR-010). Supports drag-and-drop
 * and a file picker, with explicit idle / uploading / success / error
 * states. On success it reports the created job id and dedup status from
 * the IngestUploadResponse.
 */
import { useRef, useState, type DragEvent } from "react";
import { Upload } from "lucide-react";
import { createRigpaClient } from "@sdk";
import {
  selectKnowsysIngestError,
  selectKnowsysIngestResult,
  selectKnowsysIngestStatus,
  useKnowsysStore,
} from "@/plugins/knowsys/store";

const client = createRigpaClient({ baseUrl: "" });

export default function IngestView() {
  const [isDragging, setIsDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const status = useKnowsysStore(selectKnowsysIngestStatus);
  const error = useKnowsysStore(selectKnowsysIngestError);
  const result = useKnowsysStore(selectKnowsysIngestResult);
  const store = useKnowsysStore;

  async function uploadFile(file: File) {
    store.getState().setIngestLoading();
    const { data, error: apiError } = await client.POST(
      "/api/v1/knowsys/ingest/upload",
      {
        body: { file } as unknown as { file: string },
        bodySerializer: (body: { file: string }) => {
          const fd = new FormData();
          fd.append("file", body.file as unknown as File);
          return fd;
        },
      },
    );

    if (apiError !== undefined || data === undefined) {
      store.getState().setIngestError("Upload failed.");
      return;
    }
    store.getState().setIngestSuccess(data);
  }

  function handleDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file !== undefined) void uploadFile(file);
  }

  return (
    <section aria-labelledby="knowsys-ingest-heading">
      <header
        style={{
          display: "flex",
          alignItems: "center",
          gap: "var(--space-2)",
        }}
      >
        <Upload
          aria-hidden
          size={20}
          color="var(--knowsys-accent, var(--color-accent))"
        />
        <h2 id="knowsys-ingest-heading" style={{ margin: 0 }}>
          Ingest document
        </h2>
      </header>

      <div
        data-testid="knowsys-ingest-dropzone"
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        style={{
          marginTop: "var(--space-3)",
          padding: "var(--space-4)",
          border: `2px dashed ${
            isDragging
              ? "var(--knowsys-accent, var(--color-accent))"
              : "var(--color-border)"
          }`,
          borderRadius: 8,
          textAlign: "center",
          color: "var(--color-muted)",
        }}
      >
        <p style={{ marginTop: 0 }}>
          Drag a document here, or pick a file to ingest.
        </p>
        <input
          ref={inputRef}
          aria-label="Choose a document to ingest"
          type="file"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file !== undefined) void uploadFile(file);
          }}
          disabled={status === "loading"}
        />
      </div>

      <div style={{ marginTop: "var(--space-3)" }} aria-live="polite">
        {status === "loading" && <p>Uploading...</p>}

        {status === "error" && (
          <p role="alert" style={{ color: "var(--color-danger, #b00020)" }}>
            {error}
          </p>
        )}

        {status === "success" && result !== null && (
          <div data-testid="knowsys-ingest-success">
            <p style={{ margin: 0 }}>
              Upload accepted. Job {result.job_id} is {result.state}.
            </p>
            {result.dedup_hit && (
              <p style={{ margin: 0, color: "var(--color-muted)" }}>
                Duplicate of an existing note; no reprocessing needed.
              </p>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
