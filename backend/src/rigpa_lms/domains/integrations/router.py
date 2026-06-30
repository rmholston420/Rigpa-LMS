"""
rigpa_lms.domains.integrations.router — External integration endpoints.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from rigpa_lms.core.security import get_current_user_id
from rigpa_lms.domains.integrations import schemas
from rigpa_lms.domains.integrations.browser_agent import BrowserAgent
from rigpa_lms.domains.integrations.github_nexus import GitHubNexus
from rigpa_lms.domains.integrations.ollama import OllamaIntegration
from rigpa_lms.domains.integrations.searxng import SearXNGClient

router = APIRouter()


@router.post("/github/clone", response_model=schemas.GitCloneResponse)
async def github_clone(
    payload: schemas.GitCloneRequest,
    user_id: str = Depends(get_current_user_id),
) -> schemas.GitCloneResponse:
    nexus = GitHubNexus()
    # dest field is informational only; clone_repo derives path from workspace_dir
    result = await nexus.clone_repo(payload.url, branch=payload.branch, depth=payload.depth)
    return schemas.GitCloneResponse(path=result, branch=payload.branch)


@router.get("/ollama/models", response_model=schemas.OllamaModelsResponse)
async def list_ollama_models(
    user_id: str = Depends(get_current_user_id),
) -> schemas.OllamaModelsResponse:
    ollama = OllamaIntegration()
    return await ollama.list_models()


@router.post("/search", response_model=schemas.SearchResponse)
async def search(
    payload: schemas.SearchRequest,
    user_id: str = Depends(get_current_user_id),
) -> schemas.SearchResponse:
    client = SearXNGClient()
    return await client.search(
        payload.query, engines=payload.engines, num_results=payload.num_results
    )


@router.post("/browse", response_model=schemas.BrowseResponse)
async def browse(
    payload: schemas.BrowseRequest,
    user_id: str = Depends(get_current_user_id),
) -> schemas.BrowseResponse:
    agent = BrowserAgent()
    return await agent.browse(payload.url, extract_text=payload.extract_text)
