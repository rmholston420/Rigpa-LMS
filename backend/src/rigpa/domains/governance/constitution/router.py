from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.database import get_session
from rigpa.domains.governance.constitution.amend_service import (
    AmendmentConflictError,
    AmendmentExpiredError,
    AmendmentNotFoundError,
    ConstitutionAmendService,
)
from rigpa.domains.governance.constitution.schemas import (
    AmendChallengeOut,
    AmendProposalIn,
    AmendRatifiedOut,
    AmendSignatureIn,
    ConstitutionDiffOut,
    ConstitutionVersionOut,
)
from rigpa.domains.governance.constitution.service import ConstitutionService
from rigpa.domains.governance.constitution.verifier import ConstitutionVerifier

router = APIRouter(prefix="/api/v1/governance/constitution", tags=["governance-constitution"])
service = ConstitutionService()
verifier = ConstitutionVerifier()


@router.get("/current", response_model=ConstitutionVersionOut)
async def get_current() -> ConstitutionVersionOut:
    return service.get_current()


@router.get("/versions", response_model=list[ConstitutionVersionOut])
async def list_versions() -> list[ConstitutionVersionOut]:
    return service.list_versions()


@router.get("/versions/{version_number}", response_model=ConstitutionVersionOut)
async def get_version(version_number: int) -> ConstitutionVersionOut:
    try:
        return service.get_version(version_number)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/diff", response_model=ConstitutionDiffOut)
async def diff_versions(
    from_version: int = Query(..., gt=0),
    to_version: int = Query(..., gt=0),
) -> ConstitutionDiffOut:
    try:
        return service.diff_versions(from_version, to_version)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/amend", response_model=AmendChallengeOut, status_code=status.HTTP_201_CREATED)
async def amend(
    proposal: AmendProposalIn,
    session: AsyncSession = Depends(get_session),
) -> AmendChallengeOut:
    amend_service = ConstitutionAmendService(session)
    try:
        return await amend_service.create_amendment_challenge(proposal.proposed_yaml)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.post("/amend/{challenge_id}/sign", response_model=AmendRatifiedOut)
async def amend_sign(
    challenge_id: UUID,
    payload: AmendSignatureIn,
    session: AsyncSession = Depends(get_session),
) -> AmendRatifiedOut:
    amend_service = ConstitutionAmendService(session)

    try:
        canonical_json = await amend_service.get_challenge_canonical_json(challenge_id)
    except AmendmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    if not verifier.verify(canonical_json, payload.jws_signature):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="invalid signature")

    try:
        return await amend_service.ratify_amendment(
            challenge_id,
            jws_signature=payload.jws_signature,
        )
    except AmendmentExpiredError as exc:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=str(exc)) from exc
    except AmendmentConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
