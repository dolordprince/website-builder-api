import os
import shutil
import subprocess
import httpx
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/v1/system", tags=["system-audit"])

@router.get("/audit")
async def audit_backend_capabilities():
    checks = {
        "python_version": os.popen("python --version").read().strip(),
        "gog_cli_installed": shutil.which("gog") is not None,
        "mmdc_installed": shutil.which("mmdc") is not None,
        "groq_api_key_configured": bool(os.getenv("GROQ_API_KEY")),
        "zai_api_key_configured": bool(os.getenv("ZAI_API_KEY")),
        "active_env_vars": [k for k in os.environ.keys() if "API" in k or "KEY" in k or "RENDER" in k],
        "local_files": os.listdir(".")
    }
    
    missing_items = []
    if not checks["gog_cli_installed"]:
        missing_items.append("gogcli binary (Google Workspace CLI) is missing from system PATH.")
    if not checks["mmdc_installed"]:
        missing_items.append("Mermaid CLI (mmdc) is missing for generating diagram slide images.")
    if not checks["groq_api_key_configured"]:
        missing_items.append("GROQ_API_KEY environment variable is not set on Render.")
    if not checks["zai_api_key_configured"]:
        missing_items.append("ZAI_API_KEY environment variable is not set on Render.")

    return {
        "backend_url": "https://website-builder-api-tozu.onrender.com",
        "github_repo": "dolordprince/website-builder-api",
        "readiness_status": "ready" if not missing_items else "action_required",
        "system_diagnostics": checks,
        "missing_autonomous_capabilities": missing_items
    }
