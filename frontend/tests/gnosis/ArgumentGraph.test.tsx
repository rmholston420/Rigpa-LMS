/**
 * Gnosis ArgumentGraph · demo-data affordance (Slice UI-3).
 *
 * With demo off and no completed run (graph=null) the empty state shows; with
 * demo on the dense demo graph renders regardless — so 3D rotate/zoom can be
 * verified without a fresh research run. Both force-graph libs are mocked
 * (WebGL is unavailable under jsdom).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import ArgumentGraph from "@/plugins/gnosis/views/ArgumentGraph";
import { useGraphDimensionStore } from "@/shell/graphDimensionStore";

function forceGraphMock(testid: string) {
  return (props: {
    graphData: { nodes: unknown[]; links: unknown[] };
  }) => (
    <div
      data-testid={testid}
      data-nodes={JSON.stringify(props.graphData.nodes)}
      data-links={JSON.stringify(props.graphData.links)}
    />
  );
}

vi.mock("react-force-graph-2d", () => ({ default: forceGraphMock("force-graph") }));
vi.mock("react-force-graph-3d", () => ({
  default: forceGraphMock("force-graph-3d"),
}));

beforeEach(() => {
  useGraphDimensionStore.setState({ dimension: "2d", demo: false });
});

afterEach(() => {
  vi.clearAllMocks();
});

describe("ArgumentGraph · demo data", () => {
  it("shows the empty state (no canvas) when demo is off and graph is null", () => {
    render(<ArgumentGraph graph={null} />);
    expect(screen.getByTestId("gnosis-graph-empty")).toBeInTheDocument();
    expect(screen.queryByTestId("gnosis-graph-canvas")).not.toBeInTheDocument();
  });

  it("renders the demo canvas + legend when demo is on, even with null graph", () => {
    useGraphDimensionStore.setState({ demo: true });
    render(<ArgumentGraph graph={null} />);

    expect(screen.getByTestId("gnosis-graph-canvas")).toBeInTheDocument();
    expect(screen.getByTestId("gnosis-graph-legend")).toBeInTheDocument();
    expect(screen.queryByTestId("gnosis-graph-empty")).not.toBeInTheDocument();

    const nodes = JSON.parse(
      screen.getByTestId("force-graph").getAttribute("data-nodes")!,
    );
    expect(nodes.length).toBeGreaterThanOrEqual(18);
  });

  it("renders the 3D demo canvas when flipped to 3D", () => {
    useGraphDimensionStore.setState({ demo: true });
    render(<ArgumentGraph graph={null} />);

    fireEvent.click(screen.getByRole("radio", { name: "3D" }));
    expect(screen.getByTestId("force-graph-3d")).toBeInTheDocument();
  });
});
