"""domains/integrations/router.py — Integrations FastAPI router."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from rigpa.core.auth.dependencies import get_current_user
from rigpa.domains.auth.schemas import UserResponse
from rigpa.domains.integrations import (
    browser_agent,
    dropbox,
    github_nexus,
    ollama,
    searxng,
)
from rigpa.domains.integrations.schemas import (
    BrowseRequest,
    BrowseResponse,
    DropboxFileInfo,
    DropboxSyncRequest,
    GitCloneRequest,
    GitCloneResponse,
    GitCommitRequest,
    GitDiffResponse,
    OllamaDeleteRequest,
    OllamaModel,
    OllamaPullRequest,
    SearchRequest,
    SearchResponse,
)

router = APIRouter()


# ── GitHub / Git ──────────────────────────────────────────────────────────────

@router.post("/github/clone", response_model=GitCloneResponse)
async def clone_repo(
    req: GitCloneRequest,
    _: Annotated[UserResponse, Depends(get_current_user)],
) -> GitCloneResponse:
    try:
        return await github_nexus.clone_repo(req)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc


@router.post("/github/commit")
async def commit_and_push(
    req: GitCommitRequest,
    _: Annotated[UserResponse, Depends(get_current_user)],
) -> dict:
    sha = await github_nexus.commit_and_push(req)
    return {"sha": sha}


@router.get("/github/diff", response_model=GitDiffResponse)
async def diff(
    repo_path: str,
    base: str = "HEAD",
    head: str = "",
    _: Annotated[UserResponse, Depends(get_current_user)] = None,
) -> GitDiffResponse:
    return await github_nexus.diff(repo_path, base, head)


# ── Ollama ────────────────────────────────────────────────────────────────────

@router.get("/ollama/models", response_model=list[OllamaModel])
async def list_ollama_models(
    _: Annotated[UserResponse, Depends(get_current_user)],
) -> list[OllamaModel]:
    return await ollama.list_models()


@router.post("/ollama/pull")
async def pull_ollama_model(
    req: OllamaPullRequest,
    _: Annotated[UserResponse, Depends(get_current_user)],
) -> dict:
    return await ollama.pull_model(req.model, req.insecure)


@router.delete("/ollama/models")
async def delete_ollama_model(
    req: OllamaDeleteRequest,
    _: Annotated[UserResponse, Depends(get_current_user)],
) -> dict:
    return await ollama.delete_model(req.model)


# ── SearXNG ───────────────────────────────────────────────────────────────────

@router.post("/search", response_model=SearchResponse)
async def search(
    req: SearchRequest,
    _: Annotated[UserResponse, Depends(get_current_user)],
) -> SearchResponse:
    return await searxng.search(req.query, req.engines or None, req.num_results, req.language)


# ── Browser Agent ─────────────────────────────────────────────────────────────

@router.post("/browse", response_model=BrowseResponse)
async def browse(
    req: BrowseRequest,
    _: Annotated[UserResponse, Depends(get_current_user)],
) -> BrowseResponse:
    return await browser_agent.browse(req)


# ── Dropbox ───────────────────────────────────────────────────────────────────

@router.post("/dropbox/sync")
async def dropbox_sync(
    req: DropboxSyncRequest,
    _: Annotated[UserResponse, Depends(get_current_user)],
) -> dict:
    return await dropbox.sync(req)


@router.get("/dropbox/list", response_model=list[DropboxFileInfo])
async def dropbox_list(
    remote_path: str = "/",
    _: Annotated[UserResponse, Depends(get_current_user)] = None,
) -> list[DropboxFileInfo]:
    return await dropbox.list_folder(remote_path)
