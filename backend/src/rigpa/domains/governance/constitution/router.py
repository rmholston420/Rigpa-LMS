from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status

from rigpa.domains.governance.constitution.schemas import (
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
def get_current() -> ConstitutionVersionOut:
    return service.get_current()


@router.get("/versions", response_model=list[ConstitutionVersionOut])
def list_versions() -> list[ConstitutionVersionOut]:
    return service.list_versions()


@router.get("/versions/{version_number}", response_model=ConstitutionVersionOut)
def get_version(version_number: int) -> ConstitutionVersionOut:
    try:
        return service.get_version(version_number)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/diff", response_model=ConstitutionDiffOut)
def diff_versions(
    from_version: int = Query(..., gt=0),
    to_version: int = Query(..., gt=0),
) -> ConstitutionDiffOut:
    try:
        return service.diff_versions(from_version, to_version)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/amend", status_code=status.HTTP_422_UNPROCESSABLE_ENTITY)
def amend_missing_signature() -> None:
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="jws_signature required")


@router.post("/amend/{challenge_id}/sign", status_code=status.HTTP_403_FORBIDDEN)
def amend_sign(challenge_id: str, payload: AmendSignatureIn) -> None:
    canonical_json = service.get_current().json_content.encode("utf-8")
    if not verifier.verify(canonical_json, payload.jws_signature):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="invalid signature")
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail=f"challenge {challenge_id} not implemented")
