/**
 * Knowsys IngestView acceptance: idle / uploading / success / error states
 * around the multipart upload endpoint, exercised through the mocked SDK
 * (ADR-010: no hand-rolled fetch).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import IngestView from "@/plugins/knowsys/views/IngestView";
import { useKnowsysStore } from "@/plugins/knowsys/store";

const { postMock, getMock } = vi.hoisted(() => ({
  postMock: vi.fn(),
  getMock: vi.fn(),
}));

vi.mock("@sdk", () => ({
  createRigpaClient: () => ({ POST: postMock, GET: getMock }),
}));

function resetStore() {
  useKnowsysStore.setState({
    ingestStatus: "idle",
    ingestError: null,
    ingestResult: null,
  });
}

function pickFile() {
  const file = new File(["hello"], "note.md", { type: "text/markdown" });
  fireEvent.change(screen.getByLabelText("Choose a document to ingest"), {
    target: { files: [file] },
  });
}

beforeEach(() => {
  resetStore();
  postMock.mockReset();
});

afterEach(() => {
  vi.clearAllMocks();
});

describe("IngestView", () => {
  it("renders the idle dropzone with no result", () => {
    render(<IngestView />);
    expect(screen.getByTestId("knowsys-ingest-dropzone")).toBeInTheDocument();
    expect(
      screen.queryByTestId("knowsys-ingest-success"),
    ).not.toBeInTheDocument();
  });

  it("shows an uploading state while the request is in flight", async () => {
    let resolve!: (v: unknown) => void;
    postMock.mockReturnValue(
      new Promise((r) => {
        resolve = r;
      }),
    );
    render(<IngestView />);
    pickFile();

    expect(await screen.findByText("Uploading...")).toBeInTheDocument();

    resolve({
      data: {
        job_id: "job-1",
        state: "QUEUED",
        dedup_hit: false,
        content_hash: "abc",
      },
      error: undefined,
    });
    expect(
      await screen.findByTestId("knowsys-ingest-success"),
    ).toBeInTheDocument();
  });

  it("reports the created job on success", async () => {
    postMock.mockResolvedValue({
      data: {
        job_id: "job-42",
        state: "QUEUED",
        dedup_hit: false,
        content_hash: "abc",
      },
      error: undefined,
    });
    render(<IngestView />);
    pickFile();

    const success = await screen.findByTestId("knowsys-ingest-success");
    expect(success).toHaveTextContent("job-42");
    expect(success).toHaveTextContent("QUEUED");
    expect(postMock).toHaveBeenCalledOnce();
  });

  it("renders an error state when the upload fails", async () => {
    postMock.mockResolvedValue({ data: undefined, error: { detail: "no" } });
    render(<IngestView />);
    pickFile();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Upload failed.",
    );
  });
});
