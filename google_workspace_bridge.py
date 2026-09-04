import os
import json
import subprocess
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import List, Optional

router = APIRouter(prefix="/api/v1/workspace", tags=["google-workspace-bridge"])

class GogCommandRequest(BaseModel):
    args: List[str] = Field(..., description="List of arguments to pass to the gog cli tool")
    account: Optional[str] = Field(default=None, description="Optional Google account override email")

class MarkdownSlideRequest(BaseModel):
    title: str
    markdown_content: str
    output_filename: str = "presentation.md"

@router.post("/gog/execute")
async def execute_gog_command(payload: GogCommandRequest):
    cmd = ["gog"]
    if payload.account:
        cmd.extend(["--account", payload.account])
    cmd.extend(payload.args)
    
    try:
        process = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=30
        )
        if process.returncode != 0:
            raise HTTPException(
                status_code=400,
                detail=f"Gog CLI execution failed: {process.stderr.strip()}"
            )
        return {
            "status": "success",
            "command": " ".join(cmd),
            "output": process.stdout.strip()
        }
    except FileNotFoundError:
        raise HTTPException(
            status_code=500,
            detail="gogcli is not installed or not found in system PATH on Render backend."
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(
            status_code=504,
            detail="Gog CLI execution timed out after 30 seconds."
        )

@router.post("/slides/markdown")
async def create_slides_from_markdown(payload: MarkdownSlideRequest):
    file_path = f"/tmp/{payload.output_filename}"
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(payload.markdown_content)
        
        cmd = ["gog", "slides", "create-from-markdown", payload.title, "--content-file", file_path]
        process = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=45
        )
        
        if process.returncode != 0:
            raise HTTPException(
                status_code=400,
                detail=f"Failed to generate slides: {process.stderr.strip()}"
            )
            
        return {
            "status": "success",
            "title": payload.title,
            "output": process.stdout.strip()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)
