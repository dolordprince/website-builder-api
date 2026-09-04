import os
import json
import subprocess
import httpx
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from pydantic import BaseModel, Field
from typing import List, Optional, Any

router = APIRouter(prefix="/api/v1/agent-engine", tags=["groq-workspace-engine"])

GROQ_API_URL = "https://api.groq.com/openai/v1"

class GroqChatRequest(BaseModel):
    prompt: str = Field(..., description="User prompt")
    model: Optional[str] = Field(default="groq/openai/gpt-oss-120b", description="Groq model ref")
    system_prompt: Optional[str] = Field(default="You are an autonomous AI agent.", description="System prompt")
    temperature: Optional[float] = Field(default=0.3, description="Sampling temperature")
    reasoning_effort: Optional[str] = Field(default=None, description="Reasoning effort level: low, medium, high")

class GogExecRequest(BaseModel):
    args: List[str] = Field(..., description="Arguments for gog cli")
    account: Optional[str] = Field(default=None, description="Google account email override")

class SlideGenRequest(BaseModel):
    title: str = Field(..., description="Presentation title")
    markdown_content: str = Field(..., description="Slidey-flavored markdown content")
    output_filename: str = Field(default="presentation.md", description="Temp filename")

@router.post("/chat")
async def groq_chat_completion(payload: GroqChatRequest):
    groq_api_key = os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        raise HTTPException(status_code=500, detail="GROQ_API_KEY is not configured on the Render backend.")
    
    actual_model = payload.model.replace("groq/", "") if payload.model.startswith("groq/") else payload.model
    
    json_payload: dict[str, Any] = {
        "model": actual_model,
        "messages": [
            {"role": "system", "content": payload.system_prompt},
            {"role": "user", "content": payload.prompt}
        ],
        "temperature": payload.temperature
    }
    
    if payload.reasoning_effort in ["low", "medium", "high"]:
        json_payload["reasoning_effort"] = payload.reasoning_effort

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{GROQ_API_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {groq_api_key}",
                "Content-Type": "application/json"
            },
            json=json_payload
        )
        if response.status_code != 200:
            raise HTTPException(status_code=502, detail=f"Groq API error: {response.text}")
        return response.json()

@router.post("/audio/transcriptions")
async def groq_audio_transcription(file: UploadFile = File(...), model: Optional[str] = Form(default="whisper-large-v3-turbo")):
    groq_api_key = os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        raise HTTPException(status_code=500, detail="GROQ_API_KEY is not configured on the Render backend.")
    
    file_bytes = await file.read()
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{GROQ_API_URL}/audio/transcriptions",
            headers={
                "Authorization": f"Bearer {groq_api_key}"
            },
            files={
                "file": (file.filename or "audio.wav", file_bytes, file.content_type or "audio/wav")
            },
            data={
                "model": model
            }
        )
        if response.status_code != 200:
            raise HTTPException(status_code=502, detail=f"Groq Transcription error: {response.text}")
        return response.json()

@router.post("/gog/execute")
async def execute_gog_cli(payload: GogExecRequest):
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
            timeout=45
        )
        if process.returncode != 0:
            raise HTTPException(status_code=400, detail=f"gog CLI error: {process.stderr.strip()}")
        return {
            "status": "success",
            "command": " ".join(cmd),
            "output": process.stdout.strip()
        }
    except FileNotFoundError:
        raise HTTPException(status_code=500, detail="gogcli binary is not installed on Render system PATH.")
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="gog CLI command timed out.")

@router.post("/slides/create-markdown")
async def create_slides_markdown(payload: SlideGenRequest):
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
            timeout=60
        )
        if process.returncode != 0:
            raise HTTPException(status_code=400, detail=f"Slide creation failed: {process.stderr.strip()}")
            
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
