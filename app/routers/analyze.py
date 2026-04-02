from pathlib import Path

from fastapi import APIRouter, HTTPException, status

from app.config import REPOS_DIR
from app.schemas.analyze import AnalyzeRequest, AnalyzeResponse
from app.services.analyze import RepositoryAnalyzer


router = APIRouter(tags=["analyze"])


@router.post(
    "/analyze",
    response_model=AnalyzeResponse,
    status_code=status.HTTP_200_OK,
)
def analyze_repo(payload: AnalyzeRequest) -> AnalyzeResponse:
    try:
        repo_path = _resolve_repo_path(payload.repoPath)
        report = RepositoryAnalyzer(repo_path).analyze()
    except (FileNotFoundError, NotADirectoryError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while analyzing the repository.",
        ) from exc

    report.setdefault("errors", [])
    return AnalyzeResponse(**report)


def _resolve_repo_path(repo_input: str) -> Path:
    candidate = Path(repo_input)
    if candidate.is_absolute() or len(candidate.parts) > 1:
        return candidate
    return REPOS_DIR / repo_input
