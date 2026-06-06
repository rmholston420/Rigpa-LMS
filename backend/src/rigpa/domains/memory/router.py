"""
rigpa.domains.memory.router — knowledge-graph memory API endpoints.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from rigpa.core.security import get_current_user_id
from rigpa.domains.memory import schemas
from rigpa.domains.memory.service import MemoryService

router = APIRouter(prefix="/memory", tags=["memory"])


def _svc() -> MemoryService:
    return MemoryService()


@router.post("/store", response_model=schemas.MemoryStoreResponse, status_code=201)
async def store(
    payload: schemas.MemoryStoreRequest,
    user_id: str = Depends(get_current_user_id),
    svc: MemoryService = Depends(_svc),
) -> schemas.MemoryStoreResponse:
    memory_id = await svc.store_memory(user_id, payload.content, payload.metadata)
    return schemas.MemoryStoreResponse(memory_id=memory_id)


@router.get("/query", response_model=schemas.MemoryQueryResponse)
async def query(
    q: str,
    limit: int = 10,
    user_id: str = Depends(get_current_user_id),
    svc: MemoryService = Depends(_svc),
) -> schemas.MemoryQueryResponse:
    results = await svc.query_memories(user_id, q, limit)
    return schemas.MemoryQueryResponse(results=results)


@router.post("/link", status_code=204)
async def link(
    payload: schemas.MemoryLinkRequest,
    user_id: str = Depends(get_current_user_id),
    svc: MemoryService = Depends(_svc),
) -> None:
    await svc.link_memories(payload.source_id, payload.target_id, payload.relationship)


@router.get("/graph", response_model=schemas.MemoryGraphResponse)
async def graph(
    depth: int = 2,
    user_id: str = Depends(get_current_user_id),
    svc: MemoryService = Depends(_svc),
) -> schemas.MemoryGraphResponse:
    result = await svc.get_memory_graph(user_id, depth)
    return schemas.MemoryGraphResponse(**result)


@router.delete("/{memory_id}", status_code=204)
async def delete_memory(
    memory_id: str,
    user_id: str = Depends(get_current_user_id),
    svc: MemoryService = Depends(_svc),
) -> None:
    await svc.delete_memory(memory_id)
