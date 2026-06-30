"""
rigpa_lms.domains.memory.router — Neo4j knowledge graph endpoints.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from rigpa_lms.core.security import get_current_user_id
from rigpa_lms.domains.memory import schemas, service

router = APIRouter()


@router.post("/store", response_model=schemas.MemoryResponse, status_code=201)
async def store_memory(
    payload: schemas.MemoryCreate,
    user_id: str = Depends(get_current_user_id),
) -> schemas.MemoryResponse:
    return await service.store(UUID(user_id), payload)


@router.post("/query", response_model=schemas.MemoryQueryResponse)
async def query_memories(
    payload: schemas.MemoryQueryRequest,
    user_id: str = Depends(get_current_user_id),
) -> schemas.MemoryQueryResponse:
    results = await service.query(UUID(user_id), payload.query, payload.limit)
    return schemas.MemoryQueryResponse(results=results)


@router.post("/link", status_code=204)
async def link_memories(
    payload: schemas.MemoryLink,
    user_id: str = Depends(get_current_user_id),
) -> None:
    await service.link(UUID(user_id), payload)


@router.get("/graph", response_model=schemas.MemoryGraph)
async def get_graph(
    depth: int = 2,
    user_id: str = Depends(get_current_user_id),
) -> schemas.MemoryGraph:
    return await service.get_graph(UUID(user_id), depth)


@router.delete("/{memory_id}", status_code=204)
async def delete_memory(
    memory_id: str,
    user_id: str = Depends(get_current_user_id),
) -> None:
    await service.delete(UUID(user_id), memory_id)
