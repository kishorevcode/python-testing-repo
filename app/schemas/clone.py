from pydantic import BaseModel, Field, HttpUrl


class CloneRequest(BaseModel):
    repoUrl: HttpUrl = Field(..., description="Git repository URL to clone")


class CloneResponse(BaseModel):
    success: bool
    repoName: str
    path: str
    message: str
