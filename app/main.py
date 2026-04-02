from fastapi import FastAPI

from app.routers.analyze import router as analyze_router
from app.routers.clone import router as clone_router


app = FastAPI(
    title="Repository Cloner API",
    version="1.0.0",
    description="API for cloning GitHub repositories into a local repos directory.",
)

app.include_router(analyze_router)
app.include_router(clone_router)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
