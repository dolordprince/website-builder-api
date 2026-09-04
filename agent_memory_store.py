import os
import json
from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional
import httpx

router = APIRouter(prefix="/api/v1/agent", tags=["agent-memory"])

MEMORY_DB_FILE = "agent_memories.json"

class MemoryItem(BaseModel):
    key: str
    value: Any
    namespace: Optional[str] = "default"

class AgentQuery(BaseModel):
    prompt: str
    session_id: Optional[str] = "default_session"
    context_keys: Optional[List[str]] = []

def load_memories() -> dict:
    if os.path.exists(MEMORY_DB_FILE):
        try:
            with open(MEMORY_DB_FILE, "r") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_memories(data: dict):
    with open(MEMORY_DB_FILE, "w") as f:
        json.dump(data, f, indent=2)

@router.post("/memory")
async def upsert_memory(item: MemoryItem):
    db = load_memories()
    ns = item.namespace or "default"
    if ns not in db:
        db[ns] = {}
    db[ns][item.key] = item.value
    save_memories(db)
    return {"status": "stored", "namespace": ns, "key": item.key}

@router.get("/memory/{namespace}/{key}")
async def get_memory(namespace: str, key: str):
    db = load_memories()
    if namespace in db and key in db[namespace]:
        return {"namespace": namespace, "key": key, "value": db[namespace][key]}
    raise HTTPException(status_code=404, detail="Memory key not found")

@router.post("/interact")
async def agent_interact(payload: AgentQuery):
    db = load_memories()
    session_ns = f"session_{payload.session_id}"
    session_memories = db.get(session_ns, {})
    
    context_str = "\n".join([f"- {k}: {v}" for k, v in session_memories.items()])
    
    ZAI_API_URL = os.getenv("ZAI_API_URL", "https://api.zai.org/v1/chat/completions")
    ZAI_API_KEY = os.getenv("ZAI_API_KEY", "")
    
    if not ZAI_API_KEY:
        raise HTTPException(status_code=500, detail="ZAI_API_KEY missing on backend server.")

    system_prompt = f"You are a persistent AI agent with state memory. Current Session Memories:\n{context_str}"
    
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
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": payload.prompt}
                ],
                "temperature": 0.3
            }
        )
        if response.status_code != 200:
            raise HTTPException(status_code=502, detail=f"Gateway error: {response.text}")
        
        res_data = response.json()
        answer = res_data["choices"][0]["message"]["content"]
        
        if session_ns not in db:
            db[session_ns] = {}
        db[session_ns]["last_interaction"] = payload.prompt
        db[session_ns]["last_response"] = answer
        save_memories(db)
        
        return {
            "status": "success",
            "session_id": payload.session_id,
            "response": answer,
            "active_memories": list(db[session_ns].keys())
        }
