## Magi thread auth + display repair

This change fixes the Magi first-send lifecycle in two places.

### 1. Authenticated backend thread creation
- The frontend now creates a backend Magi thread before the first council stream.
- The thread-create request uses the Rigpa SDK auth path instead of raw fetch, so bearer-token middleware is applied consistently.
- The generated frontend OpenAPI schema is currently stale and does not include `POST /api/v1/magi/threads`, so the Magi store uses a narrow local cast as a temporary workaround.
- Follow-up cleanup: regenerate or repair the frontend schema so the cast can be removed.

### 2. Final assistant reply stays visible
- The chat pane previously displayed assistant output only through the temporary `streamingBuffer` row while streaming.
- On the terminal done-frame, the UI cleared `streamingBuffer` and stopped streaming without appending the assistant reply into the persistent transcript.
- The pane now appends the completed assistant text into `messages` on stream completion, so Magi results remain visible after the stream ends.

### Verification
- Backend log verified: `POST /api/v1/magi/threads` -> `201 Created`
- Backend log verified: `GET /api/v1/magi/threads/{thread_id}/messages` -> `200 OK`
- Backend log verified: `POST /magi/council` -> `200 OK`
- Backend log verified: persistence tail commits inserts into `magi_messages`, `magi_councils`, and `magi_councillor_replies`
- Frontend verified with build and full test suite green
