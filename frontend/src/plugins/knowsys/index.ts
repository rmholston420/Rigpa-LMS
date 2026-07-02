/**
 * Knowsys frontend extension entry point.
 *
 * Exports the `RigpaFrontendPlugin` object per ADR-010 and registers
 * it with the kernel shell at module load. The shell imports this
 * module for its side effects (see frontend/src/App.tsx).
 *
 * Routes contributed:
 *   /knowsys              → NoteList      (BookOpen)
 *   /knowsys/search       → SearchView    (Search)
 *   /knowsys/ingest       → IngestView    (Upload)
 *   /knowsys/notes/:id    → NoteEditor    (FileText, TipTap)
 *   /knowsys/review       → ReviewQueue   (RefreshCw)
 *   /knowsys/graph        → BacklinkGraph (Share2, react-force-graph)
 *
 * Design token override: `--knowsys-accent: #2d6a4f` scopes a green
 * accent to the Knowsys route subtree only.
 */
import type { RigpaFrontendPlugin } from "@/shell/RigpaFrontendPlugin";
import { registerPlugin } from "@/shell/extensions";

export const knowsysPlugin: RigpaFrontendPlugin = {
  name: "knowsys",
  stateNamespace: "knowsys",
  designTokens: {
    "--knowsys-accent": "#2d6a4f",
  },
  routes: [
    {
      path: "/knowsys",
      label: "Notes",
      icon: "BookOpen",
      lazy: () => import("./views/NoteList"),
    },
    {
      path: "/knowsys/search",
      label: "Search",
      icon: "Search",
      lazy: () => import("./views/SearchView"),
    },
    {
      path: "/knowsys/ingest",
      label: "Ingest",
      icon: "Upload",
      lazy: () => import("./views/IngestView"),
    },
    {
      path: "/knowsys/notes/:id",
      label: "Note",
      icon: "FileText",
      lazy: () => import("./views/NoteEditor"),
    },
    {
      path: "/knowsys/review",
      label: "Review",
      icon: "RefreshCw",
      lazy: () => import("./views/ReviewQueue"),
    },
    {
      path: "/knowsys/graph",
      label: "Graph",
      icon: "Share2",
      lazy: () => import("./views/BacklinkGraph"),
    },
  ],
};

registerPlugin(knowsysPlugin);

export default knowsysPlugin;
