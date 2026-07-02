/**
 * Knowsys BacklinkGraph acceptance: empty vs populated backlink mapping,
 * broken-link coloring, and the live GET call through the SDK.
 *
 * react-force-graph-2d is mocked (canvas is unavailable under jsdom) so we
 * can inspect the exact nodes/links it receives and the resolved link
 * colors.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import BacklinkGraph from "@/plugins/knowsys/views/BacklinkGraph";
import { useKnowsysStore } from "@/plugins/knowsys/store";
import { useGraphDimensionStore } from "@/shell/graphDimensionStore";

const { postMock, getMock } = vi.hoisted(() => ({
  postMock: vi.fn(),
  getMock: vi.fn(),
}));

vi.mock("@sdk", () => ({
  createRigpaClient: () => ({ POST: postMock, GET: getMock }),
}));

function forceGraphMock(testid: string) {
  return (props: {
    graphData: { nodes: unknown[]; links: Record<string, unknown>[] };
    linkColor?: (l: unknown) => string;
  }) => {
    const links = props.graphData.links.map((l) => ({
      ...l,
      color: props.linkColor ? props.linkColor(l) : null,
    }));
    return (
      <div
        data-testid={testid}
        data-nodes={JSON.stringify(props.graphData.nodes)}
        data-links={JSON.stringify(links)}
      />
    );
  };
}

vi.mock("react-force-graph-2d", () => ({ default: forceGraphMock("force-graph") }));

// WebGL is unavailable under jsdom; mock the 3D renderer so the wrapper's
// import never boots three.js. A distinct testid lets tests assert the mode.
vi.mock("react-force-graph-3d", () => ({
  default: forceGraphMock("force-graph-3d"),
}));

const FOCUS_ID = "22222222-2222-2222-2222-222222222222";

function resetStore() {
  useKnowsysStore.setState({
    selectedNoteId: null,
    backlinks: [],
    backlinksStatus: "idle",
    backlinksError: null,
    backlinksNoteId: null,
    propertyGraphNodes: [],
    propertyGraphEdges: [],
    propertyGraphStatus: "idle",
    propertyGraphError: null,
  });
}

function renderGraph() {
  render(
    <MemoryRouter>
      <BacklinkGraph />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  resetStore();
  getMock.mockReset();
  useGraphDimensionStore.setState({ dimension: "2d" });
});

afterEach(() => {
  vi.clearAllMocks();
});

describe("BacklinkGraph", () => {
  it("shows the empty state when the note has no backlinks", () => {
    useKnowsysStore.setState({
      backlinksStatus: "success",
      backlinksNoteId: FOCUS_ID,
      backlinks: [],
    });
    renderGraph();
    expect(screen.getByText("No backlinks")).toBeInTheDocument();
    expect(screen.queryByTestId("force-graph")).not.toBeInTheDocument();
  });

  it("maps backlinks to a focus node plus one source node per link", () => {
    useKnowsysStore.setState({
      backlinksStatus: "success",
      backlinksNoteId: FOCUS_ID,
      backlinks: [
        {
          source_note_id: "aaaa",
          anchor_text: "see also",
          raw_target: "[[x]]",
          is_broken: false,
        },
        {
          source_note_id: "bbbb",
          anchor_text: "compare",
          raw_target: "[[y]]",
          is_broken: true,
        },
      ],
    });
    renderGraph();

    const graph = screen.getByTestId("force-graph");
    const nodes = JSON.parse(graph.getAttribute("data-nodes")!);
    const links = JSON.parse(graph.getAttribute("data-links")!);

    expect(nodes).toHaveLength(3); // focus + two distinct sources
    expect(nodes.map((n: { id: string }) => n.id)).toContain(FOCUS_ID);
    expect(links).toHaveLength(2);
    expect(links[0].target).toBe(FOCUS_ID);
    expect(links[0].label).toBe("see also");
  });

  it("colors a broken backlink distinctly from a healthy one", () => {
    useKnowsysStore.setState({
      backlinksStatus: "success",
      backlinksNoteId: FOCUS_ID,
      backlinks: [
        {
          source_note_id: "aaaa",
          anchor_text: "ok",
          raw_target: "[[x]]",
          is_broken: false,
        },
        {
          source_note_id: "bbbb",
          anchor_text: "broken",
          raw_target: "[[y]]",
          is_broken: true,
        },
      ],
    });
    renderGraph();

    const links = JSON.parse(
      screen.getByTestId("force-graph").getAttribute("data-links")!,
    );
    const healthy = links.find((l: { broken: boolean }) => !l.broken);
    const broken = links.find((l: { broken: boolean }) => l.broken);
    expect(broken.color).toBe("#b00020");
    expect(healthy.color).not.toBe("#b00020");
  });

  it("loads backlinks through the SDK when a note id is submitted", async () => {
    getMock.mockResolvedValue({
      data: {
        note_id: FOCUS_ID,
        count: 1,
        backlinks: [
          {
            source_note_id: "aaaa",
            anchor_text: "ref",
            raw_target: "[[x]]",
            is_broken: false,
          },
        ],
      },
      error: undefined,
    });
    renderGraph();

    fireEvent.change(screen.getByLabelText("Note id"), {
      target: { value: FOCUS_ID },
    });
    fireEvent.click(screen.getByRole("button", { name: "Load" }));

    await waitFor(() => {
      expect(getMock).toHaveBeenCalledWith(
        "/api/v1/knowsys/graph/{note_id}/backlinks",
        { params: { path: { note_id: FOCUS_ID } } },
      );
    });
    expect(await screen.findByTestId("force-graph")).toBeInTheDocument();
  });

  it("renders an error state when the backlink request fails", async () => {
    getMock.mockResolvedValue({ data: undefined, error: { detail: "no" } });
    renderGraph();

    fireEvent.change(screen.getByLabelText("Note id"), {
      target: { value: FOCUS_ID },
    });
    fireEvent.click(screen.getByRole("button", { name: "Load" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Backlink request failed.",
    );
  });
});

describe("BacklinkGraph · property-graph source toggle", () => {
  it("renders both source options and defaults to Backlinks", () => {
    renderGraph();
    const backlinksRadio = screen.getByRole("radio", { name: "Backlinks" });
    const propertyRadio = screen.getByRole("radio", { name: "Property graph" });
    expect(backlinksRadio).toBeChecked();
    expect(propertyRadio).not.toBeChecked();
    // Backlinks mode shows the note-id input.
    expect(screen.getByLabelText("Note id")).toBeInTheDocument();
  });

  it("invokes the property-graph SDK call and hides the note-id input", async () => {
    getMock.mockResolvedValue({
      data: {
        nodes: [{ id: "a" }, { id: "b" }],
        edges: [{ src: "a", dst: "b", anchor_text: "see also" }],
      },
      error: undefined,
    });
    renderGraph();

    fireEvent.click(screen.getByRole("radio", { name: "Property graph" }));

    await waitFor(() => {
      expect(getMock).toHaveBeenCalledWith("/api/v1/knowsys/graph/property");
    });
    // Property mode is the whole graph — no per-note input.
    expect(screen.queryByLabelText("Note id")).not.toBeInTheDocument();

    const graph = await screen.findByTestId("force-graph");
    const nodes = JSON.parse(graph.getAttribute("data-nodes")!);
    const links = JSON.parse(graph.getAttribute("data-links")!);
    expect(nodes).toHaveLength(2);
    expect(links).toHaveLength(1);
    expect(links[0].source).toBe("a");
    expect(links[0].target).toBe("b");
  });

  it("shows the property-graph empty state when there are no nodes", async () => {
    getMock.mockResolvedValue({
      data: { nodes: [], edges: [] },
      error: undefined,
    });
    renderGraph();

    fireEvent.click(screen.getByRole("radio", { name: "Property graph" }));

    expect(
      await screen.findByText(
        "No property-graph edges yet — ingest cross-linked notes",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByTestId("force-graph")).not.toBeInTheDocument();
  });

  it("renders an error state when the property-graph request fails", async () => {
    getMock.mockResolvedValue({ data: undefined, error: { detail: "no" } });
    renderGraph();

    fireEvent.click(screen.getByRole("radio", { name: "Property graph" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Property graph request failed.",
    );
  });
});

describe("BacklinkGraph · 2D/3D dimension toggle", () => {
  const populated = {
    backlinksStatus: "success" as const,
    backlinksNoteId: FOCUS_ID,
    backlinks: [
      {
        source_note_id: "aaaa",
        anchor_text: "see also",
        raw_target: "[[x]]",
        is_broken: false,
      },
    ],
  };

  it("renders the toggle, defaults to 2D, and shows the 2D graph", () => {
    useKnowsysStore.setState(populated);
    renderGraph();

    expect(screen.getByTestId("graph-dimension-toggle")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "2D" })).toBeChecked();
    expect(screen.getByRole("radio", { name: "3D" })).not.toBeChecked();
    expect(screen.getByTestId("force-graph")).toBeInTheDocument();
    expect(screen.queryByTestId("force-graph-3d")).not.toBeInTheDocument();
  });

  it("renders the 3D graph when flipped to 3D", () => {
    useKnowsysStore.setState(populated);
    renderGraph();

    fireEvent.click(screen.getByRole("radio", { name: "3D" }));

    expect(screen.getByTestId("force-graph-3d")).toBeInTheDocument();
    expect(screen.queryByTestId("force-graph")).not.toBeInTheDocument();
    expect(useGraphDimensionStore.getState().dimension).toBe("3d");
  });

  it("renders the dense demo canvas with no live load when demo is on", () => {
    // No backlinks loaded (idle) — the demo affordance must still show a graph.
    useGraphDimensionStore.setState({ demo: true });
    renderGraph();

    const graph = screen.getByTestId("force-graph");
    const nodes = JSON.parse(graph.getAttribute("data-nodes")!);
    const links = JSON.parse(graph.getAttribute("data-links")!);
    expect(nodes.length).toBeGreaterThanOrEqual(18);
    expect(links.length).toBeGreaterThanOrEqual(30);
    expect(screen.queryByText("No backlinks")).not.toBeInTheDocument();
  });
});
