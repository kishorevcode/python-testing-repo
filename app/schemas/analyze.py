from typing import Any

from pydantic import BaseModel, Field


class AnalyzeRequest(BaseModel):
    repoPath: str = Field(
        ...,
        description="Repository path or repo name inside the local repos directory",
    )


class AnalyzeResponse(BaseModel):
    project_name: str
    stack: str
    languages: list[str]
    framework: str
    dependencies: list[dict[str, str]]
    test_framework: str
    tree: list[dict[str, Any]]
    details: dict[str, str]
    errors: list[str] = Field(default_factory=list)
