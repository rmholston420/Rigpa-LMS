/**
 * SDK path augmentation for the Magi thread-history endpoint (Slice 5.11).
 *
 * WHY THIS FILE EXISTS — spec-vs-repo drift:
 * The Slice 5.9 history route `GET /api/v1/magi/threads/{thread_id}/messages`
 * exists in the backend router but is ABSENT from the checked-in generated
 * SDK (`src/sdk/schema.ts` / `openapi.json`), which predates Slice 5.9.
 * Regenerating the SDK requires a running backend (`npm run gen-sdk`) and
 * would edit the sdk — both out of scope for this frontend-only slice.
 *
 * To honor ADR-010 ("every network call flows through the generated `paths`
 * type and the shared `createRigpaClient` factory — no hand-rolled clients")
 * WITHOUT modifying any sdk file, we declaration-merge the missing path into
 * the generated `paths` interface here, scoped to the magi plugin. When the
 * SDK is regenerated this augmentation becomes a redundant no-op and can be
 * deleted.
 *
 * The response shape mirrors `MessagePageOut` / `MessageOut` from
 * plugins/magi/src/rigpa_magi/router.py.
 */
import "@/sdk/schema";

declare module "@/sdk/schema" {
  interface MagiMessageOut {
    id: string;
    thread_id: string;
    role: string;
    content: string;
    evidence_refs?: string[] | null;
    tone_directive?: unknown;
    created_at: string;
  }

  interface MagiMessagePageOut {
    messages: MagiMessageOut[];
    next_cursor?: string | null;
  }

  interface paths {
    "/api/v1/magi/threads/{thread_id}/messages": {
      parameters: {
        query?: {
          cursor?: string | null;
          limit?: number;
        };
        header?: never;
        path: {
          thread_id: string;
        };
        cookie?: never;
      };
      get: {
        parameters: {
          query?: {
            cursor?: string | null;
            limit?: number;
          };
          header?: never;
          path: {
            thread_id: string;
          };
          cookie?: never;
        };
        requestBody?: never;
        responses: {
          200: {
            headers: {
              [name: string]: unknown;
            };
            content: {
              "application/json": MagiMessagePageOut;
            };
          };
        };
      };
      put?: never;
      post?: never;
      delete?: never;
      options?: never;
      head?: never;
      patch?: never;
      trace?: never;
    };
  }
}
