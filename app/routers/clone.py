from fastapi import APIRouter, HTTPException, status

from app.schemas.clone import CloneRequest, CloneResponse
from app.services.repo_cloner import CloneError, clone_repository


router = APIRouter(tags=["clone"])


@router.post(
    "/clone",
    response_model=CloneResponse,
    status_code=status.HTTP_200_OK,
)
def clone_repo(payload: CloneRequest) -> CloneResponse:
    try:
        result = clone_repository(str(payload.repoUrl))
    except CloneError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while cloning the repository.",
        ) from exc

    return CloneResponse(
        success=True,
        repoName=result.repo_name,
        path=str(result.path),
        message="Repo cloned successfully",
    )

