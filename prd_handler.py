import os
import json
import re
import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import List, Optional

router = APIRouter(prefix="/api/v1", tags=["prd-to-app"])

class PRDRequest(BaseModel):
    prd_text: str = Field(..., description="The Product Requirement Document text")
    project_name: str = Field(..., description="Target project name")
    framework: str = Field(default="vanilla-vite", description="Target framework")

class FileArtifact(BaseModel):
    path: str
    content: str

class PRDResponse(BaseModel):
    status: str
    project_name: str
    files: List[FileArtifact]
    deployment_url: Optional[str] = None

ZAI_API_URL = os.getenv("ZAI_API_URL", "https://api.zai.org/v1/chat/completions")
ZAI_API_KEY = os.getenv("ZAI_API_KEY", "")

async def call_llm_gateway(prompt: str) -> str:
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            ZAI_API_URL,
            headers={
                "Authorization": f"Bearer {ZAI_API_KEY}",
                "Content-Type": "application/json"
            },
            json={
                "model": "glm-5.3",
                "messages": [
                    {
                        "role": "system",
                        "content": "You are an expert full-stack code generation engine. Return ONLY a valid JSON object containing an array of files with 'path' and 'content' keys. Ensure all strings inside file contents are properly escaped."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                "temperature": 0.2
            }
        )
        if response.status_code != 200:
            raise HTTPException(status_code=502, detail=f"Model gateway error: {response.text}")
        data = response.json()
        return data["choices"][0]["message"]["content"]

def robust_json_parse(raw: str) -> dict:
    cleaned = raw.strip()
    if cleaned.startswith("```json"):
        cleaned = cleaned[7:]
    elif cleaned.startswith("```"):
        cleaned = cleaned[3:]
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3]
    cleaned = cleaned.strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r'\{.*\}', cleaned, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError as e:
                raise ValueError(f"Extracted JSON block failed parsing: {str(e)}")
        raise ValueError("No valid JSON object found in raw output")

@router.post("/prd-to-app", response_model=PRDResponse)
async def generate_app_from_prd(payload: PRDRequest):
    if not ZAI_API_KEY:
        raise HTTPException(status_code=500, detail="ZAI_API_KEY is not configured on the server.")
    
    prompt = f"""
    Generate a complete production-ready application based on the following PRD:
    Project Name: {payload.project_name}
    Framework: {payload.framework}
    PRD:
    {payload.prd_text}

    Return a JSON object with this exact structure:
    {{
      "files": [
        {{"path": "index.html", "content": "<!DOCTYPE html>..."}},
        {{"path": "src/main.js", "content": "..."}},
        {{"path": "package.json", "content": "..."}}
      ]
    }}
    """
    
    raw_output = await call_llm_gateway(prompt)
    
    try:
        parsed = robust_json_parse(raw_output)
        files = [FileArtifact(**f) for f in parsed.get("files", [])]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to parse generated files: {str(e)}. Raw: {raw_output}")

    return PRDResponse(
        status="success",
        project_name=payload.project_name,
        files=files,
        deployment_url=f"[https://website-builder-api-tozu.onrender.com/preview/](https://website-builder-api-tozu.onrender.com/preview/){payload.project_name}"
    )
