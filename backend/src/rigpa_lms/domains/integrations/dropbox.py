"""domains/integrations/dropbox.py — Dropbox file sync integration."""
from __future__ import annotations

import logging
from pathlib import Path

from rigpa_lms.core.config import settings
from rigpa_lms.domains.integrations.schemas import DropboxFileInfo, DropboxSyncRequest

logger = logging.getLogger(__name__)


def _get_dbx():
    """Lazy-import dropbox SDK and return authenticated client."""
    import dropbox  # type: ignore
    token = settings.dropbox_access_token
    if not token:
        raise RuntimeError("DROPBOX_ACCESS_TOKEN not configured")
    return dropbox.Dropbox(token)


async def sync(req: DropboxSyncRequest) -> dict:
    """Upload or download a file/folder to/from Dropbox."""
    import asyncio

    loop = asyncio.get_event_loop()

    def _sync_blocking() -> dict:
        dbx = _get_dbx()
        if req.direction == "upload":
            local = Path(req.local_path)
            with local.open("rb") as f:
                dbx.files_upload(f.read(), req.remote_path, mute=True)
            return {"uploaded": req.remote_path}
        else:
            local = Path(req.local_path)
            local.parent.mkdir(parents=True, exist_ok=True)
            meta, response = dbx.files_download(req.remote_path)
            local.write_bytes(response.content)
            return {"downloaded": str(local)}

    return await loop.run_in_executor(None, _sync_blocking)


async def list_folder(remote_path: str) -> list[DropboxFileInfo]:
    import asyncio

    def _list_blocking() -> list[DropboxFileInfo]:
        dbx = _get_dbx()
        result = dbx.files_list_folder(remote_path)
        items: list[DropboxFileInfo] = []
        for entry in result.entries:
            import dropbox.files as dbx_files  # type: ignore
            items.append(
                DropboxFileInfo(
                    path=entry.path_display,
                    is_folder=isinstance(entry, dbx_files.FolderMetadata),
                    size=getattr(entry, "size", None),
                    modified=str(getattr(entry, "server_modified", None)),
                )
            )
        return items

    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _list_blocking)
