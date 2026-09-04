from fastapi import FastAPI
from prd_handler import router as prd_router
from agent_memory_store import router as memory_router
from google_workspace_bridge import router as workspace_router
from groq_workspace_extension import router as groq_router
from system_readiness_audit import router as system_router

app = FastAPI(
    title="Autonomous Agent Production API",
    version="2.0.0",
    description="Production backend API integrating Groq LLM inference, Google Workspace CLI bridge, state memory, and PRD code generation."
)

app.include_router(prd_router)
app.include_router(memory_router)
app.include_router(workspace_router)
app.include_router(groq_router)
app.include_router(system_router)

@app.get("/")
async def root():
    return {
        "status": "online",
        "service": "website-builder-api",
        "backend_url": "https://website-builder-api-tozu.onrender.com",
        "docs": "/docs",
        "audit": "/api/v1/system/audit"
    }
