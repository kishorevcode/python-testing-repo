from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
from urllib.parse import urlparse

from app.config import REPOS_DIR


class CloneError(Exception):
    """Raised when repository cloning fails."""


@dataclass(frozen=True)
class CloneResult:
    repo_name: str
    path: Path


def clone_repository(repo_url: str) -> CloneResult:
    repo_name = _extract_repo_name(repo_url)
    target_path = REPOS_DIR / repo_name

    _ensure_git_available()
    REPOS_DIR.mkdir(parents=True, exist_ok=True)

    if target_path.exists():
        shutil.rmtree(target_path)

    command = ["git", "clone", repo_url, str(target_path)]

    try:
        completed = subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise CloneError("Git is not installed or not available in PATH.") from exc
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or "").strip()
        stdout = (exc.stdout or "").strip()
        details = stderr or stdout or "Unknown git clone error."

        if target_path.exists():
            shutil.rmtree(target_path, ignore_errors=True)

        raise CloneError(f"Failed to clone repository: {details}") from exc

    if completed.returncode != 0 or not target_path.exists():
        raise CloneError("Repository clone did not complete successfully.")

    return CloneResult(repo_name=repo_name, path=target_path.resolve())


def _extract_repo_name(repo_url: str) -> str:
    parsed = urlparse(repo_url)
    repo_path = parsed.path.rstrip("/")

    if not repo_path:
        raise CloneError("Invalid repository URL.")

    repo_name = Path(repo_path).name

    if repo_name.endswith(".git"):
        repo_name = repo_name[:-4]

    if not repo_name:
        raise CloneError("Could not determine repository name from URL.")

    return repo_name


def _ensure_git_available() -> None:
    try:
        subprocess.run(
            ["git", "--version"],
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise CloneError("Git is not installed or not available in PATH.") from exc
    except subprocess.CalledProcessError as exc:
        raise CloneError("Git is installed but not working correctly.") from exc
