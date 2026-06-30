"""domains/integrations/schemas.py — Integration request/response models."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


# ── GitHub ───────────────────────────────────────────────────────────────────────────────

class GitCloneRequest(BaseModel):
    url: str
    branch: str = "main"
    depth: int = Field(default=1, ge=1)
    # dest is optional — github_nexus.py computes it from workspace_dir + repo name
    dest: str | None = None


class GitCloneResponse(BaseModel):
    path: str
    branch: str
    commit_sha: str | None = None


class GitCommitRequest(BaseModel):
    repo_path: str
    message: str
    files: list[str] = Field(default_factory=list, description="Paths relative to repo root")
    push: bool = True
    remote: str = "origin"
    branch: str | None = None


class GitDiffResponse(BaseModel):
    diff: str
    files_changed: int
    insertions: int
    deletions: int


# ── Ollama ─────────────────────────────────────────────────────────────────────────────

class OllamaModel(BaseModel):
    name: str
    size: int | None = None
    digest: str | None = None
    modified_at: str | None = None


class OllamaModelsResponse(BaseModel):
    models: list[OllamaModel]


class OllamaPullRequest(BaseModel):
    model: str
    insecure: bool = False


class OllamaDeleteRequest(BaseModel):
    model: str


# ── SearXNG ───────────────────────────────────────────────────────────────────────────

class SearchRequest(BaseModel):
    query: str
    engines: list[str] = Field(default_factory=list)
    num_results: int = Field(default=10, ge=1, le=50)
    language: str = "en"


class SearchResult(BaseModel):
    title: str
    url: str
    snippet: str | None = None
    engine: str | None = None


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult]
    total: int


# ── Browser Agent ─────────────────────────────────────────────────────────────────────

class BrowseRequest(BaseModel):
    url: str
    extract_text: bool = True
    extract_links: bool = False
    # float in code, int in model — keep as int and cast at boundary
    timeout_seconds: int = Field(default=30, ge=1, le=120)


class BrowseResponse(BaseModel):
    url: str
    title: str | None
    text: str | None
    links: list[str] = Field(default_factory=list)
    status_code: int


# ── Dropbox ──────────────────────────────────────────────────────────────────────────────

class DropboxSyncRequest(BaseModel):
    local_path: str
    remote_path: str
    direction: str = Field(default="upload", pattern="^(upload|download)$")


class DropboxFileInfo(BaseModel):
    path: str
    size: int | None = None
    modified: str | None = None
    is_folder: bool = False
