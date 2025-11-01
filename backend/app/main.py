from fastapi import FastAPI, HTTPException, Depends, BackgroundTasks, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import uuid
import json
import os
from datetime import datetime
import logging

from app.simple_rag import simple_rag as rag_module
from app.ollama_client import ollama_client

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Data models
class ChatMessage(BaseModel):
    role: str
    content: str
    timestamp: str

class ChatSession(BaseModel):
    id: str
    name: str
    created_at: str
    messages: List[ChatMessage] = []
    project_context: Optional[str] = None

class ChatRequest(BaseModel):
    message: str
    session_id: str
    use_rag: bool = True
    context_files: Optional[List[str]] = None
    temperature: float = 0.2
    max_tokens: int = 32768  # Increased for unlimited code generation
    rag_n_results: int = 3

class ChatResponse(BaseModel):
    response: str
    session_id: str
    message_id: str
    context_used: Optional[List[str]] = None

class SystemStatus(BaseModel):
    status: str
    timestamp: str
    sessions_count: int
    ollama_available: bool
    available_models: List[str]

# Initialize FastAPI app
app = FastAPI(title="Local AI Coder", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:3001", "http://127.0.0.1:3001", "http://localhost:3002", "http://127.0.0.1:3002"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory storage (will persist to disk)
sessions: Dict[str, ChatSession] = {}

# Session storage file
SESSIONS_FILE = "data/sessions.json"

def load_sessions():
    """Load sessions from disk"""
    global sessions
    try:
        if os.path.exists(SESSIONS_FILE):
            with open(SESSIONS_FILE, 'r') as f:
                data = json.load(f)
                for session_id, session_data in data.items():
                    sessions[session_id] = ChatSession(**session_data)
            logger.info(f"Loaded {len(sessions)} sessions from disk")
    except Exception as e:
        logger.error(f"Error loading sessions: {e}")
        sessions = {}

def save_sessions():
    """Save sessions to disk"""
    try:
        os.makedirs(os.path.dirname(SESSIONS_FILE), exist_ok=True)
        with open(SESSIONS_FILE, 'w') as f:
            json_data = {sid: session.dict() for sid, session in sessions.items()}
            json.dump(json_data, f, indent=2)
    except Exception as e:
        logger.error(f"Error saving sessions: {e}")

@app.on_event("startup")
async def startup_event():
    load_sessions()
    # Check Ollama health in background
    logger.info("Starting up Ollama client...")

# API Routes
@app.get("/")
async def root():
    return {"message": "Local AI Coder API", "status": "running"}

@app.get("/welcome")
async def welcome(request: Request):
    """Welcome endpoint that logs requests and returns a welcome message"""
    logger.info(f"Request received: {request.method} {request.url.path}")
    return {"message": "Welcome to the Local AI Coder API!"}

@app.get("/test")
async def test_endpoint(request: Request):
    """Test endpoint that logs requests and returns a test message"""
    logger.info(f"Test endpoint accessed: {request.method} {request.url.path}")
    return {"message": "Test endpoint with logging - success!", "timestamp": datetime.now().isoformat()}

@app.get("/health", response_model=SystemStatus)
async def health():
    """System health check with Ollama status"""
    ollama_available = await ollama_client.check_health()
    available_models = await ollama_client.get_models() if ollama_available else []
    
    return SystemStatus(
        status="healthy",
        timestamp=datetime.now().isoformat(),
        sessions_count=len(sessions),
        ollama_available=ollama_available,
        available_models=available_models
    )

@app.post("/sessions", response_model=ChatSession)
async def create_session(name: str = "New Chat"):
    """Create a new chat session"""
    session_id = str(uuid.uuid4())
    session = ChatSession(
        id=session_id,
        name=name,
        created_at=datetime.now().isoformat()
    )
    sessions[session_id] = session
    save_sessions()
    return session

@app.get("/sessions", response_model=List[ChatSession])
async def list_sessions():
    """List all chat sessions"""
    return list(sessions.values())

@app.get("/sessions/{session_id}", response_model=ChatSession)
async def get_session(session_id: str):
    """Get a specific session"""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    return sessions[session_id]

@app.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    """Delete a session"""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    del sessions[session_id]
    save_sessions()
    return {"message": "Session deleted"}

@app.post("/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest):
    """Main chat endpoint with Ollama integration and RAG - Unlimited processing"""
    if request.session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    # Check if Ollama is available
    if not await ollama_client.check_health():
        raise HTTPException(status_code=503, detail="Ollama service not available")

    # Add user message to session
    user_message = ChatMessage(
        role="user",
        content=request.message,
        timestamp=datetime.now().isoformat()
    )
    sessions[request.session_id].messages.append(user_message)

    # Prepare messages for Ollama
    messages_for_ollama = []
    for msg in sessions[request.session_id].messages:
        messages_for_ollama.append({
            "role": msg.role,
            "content": msg.content
        })

    # If RAG is enabled, search for relevant context
    context_used = None
    if request.use_rag:
        rag_results = rag_module.search(request.message, n_results=request.rag_n_results)
        if rag_results:
            context_used = [result['file_path'] for result in rag_results]

            # Build context prompt
            context_text = "\n\n=== RELEVANT CODE CONTEXT ===\n"
            for i, result in enumerate(rag_results, 1):
                context_text += f"\n--- File: {result['file_path']} (lines {result['line_start']}-{result['line_end']}) ---\n"
                context_text += f"```{result['language']}\n{result['content']}\n```\n"

            context_text += "\n=== END CONTEXT ===\n\n"

            # Add context to the current message
            current_message = messages_for_ollama[-1]['content']
            messages_for_ollama[-1]['content'] = (
                f"User question: {current_message}\n"
                f"{context_text}\n"
                "Please use the provided code context to answer the question accurately."
            )

    # Get response from Ollama with unlimited processing time
    try:
        # Allow unlimited max_tokens for deep-thinking and long code generation
        effective_max_tokens = request.max_tokens if request.max_tokens > 0 else 32768
        response_text = await ollama_client.generate_response(
            messages=messages_for_ollama,
            temperature=request.temperature,
            max_tokens=effective_max_tokens
        )
    except Exception as e:
        logger.error(f"Ollama generation error: {e}")
        response_text = f"Error generating response: {str(e)}"

    # Add assistant response to session
    assistant_message = ChatMessage(
        role="assistant",
        content=response_text,
        timestamp=datetime.now().isoformat()
    )
    sessions[request.session_id].messages.append(assistant_message)

    # Update session name if it's the first message
    if len(sessions[request.session_id].messages) == 2:  # user + assistant
        sessions[request.session_id].name = request.message[:50] + "..." if len(request.message) > 50 else request.message

    save_sessions()

    return ChatResponse(
        response=response_text,
        session_id=request.session_id,
        message_id=str(uuid.uuid4()),
        context_used=context_used
    )
@app.post("/rag/index")
async def index_project(project_path: str):
    """Index a codebase for RAG"""
    if not os.path.exists(project_path):
        raise HTTPException(status_code=404, detail="Project path not found")
    
    try:
        stats = rag_module.index_codebase(project_path)
        return {
            "message": "Project indexed successfully",
            "stats": stats
        }
    except Exception as e:
        logger.error(f"Error indexing project: {e}")
        raise HTTPException(status_code=500, detail=f"Error indexing project: {e}")

@app.get("/rag/search")
async def search_codebase(query: str, n_results: int = 5, file_filter: Optional[str] = None):
    """Search the indexed codebase"""
    try:
        results = rag_module.search(query, n_results, file_filter)
        return {
            "query": query,
            "results": results
        }
    except Exception as e:
        logger.error(f"Error searching codebase: {e}")
        raise HTTPException(status_code=500, detail=f"Error searching codebase: {e}")

@app.put("/sessions/{session_id}")
async def update_session(session_id: str, name: str):
    """Update session name"""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    
    sessions[session_id].name = name
    save_sessions()
    return sessions[session_id]

@app.get("/rag/stats")
async def get_rag_stats():
    """Get RAG collection statistics"""
    try:
        stats = rag_module.get_collection_stats()
        return stats
    except Exception as e:
        logger.error(f"Error getting RAG stats: {e}")
        raise HTTPException(status_code=500, detail=f"Error getting RAG stats: {e}")

@app.delete("/rag/clear")
async def clear_rag_index():
    """Clear the RAG index"""
    try:
        success = rag_module.clear_index()
        if success:
            return {"message": "RAG index cleared successfully"}
        else:
            raise HTTPException(status_code=500, detail="Failed to clear RAG index")
    except Exception as e:
        logger.error(f"Error clearing RAG index: {e}")
        raise HTTPException(status_code=500, detail=f"Error clearing RAG index: {e}")

@app.get("/files")
async def list_files(path: str = "."):
    """List files and directories for file tree navigation"""
    try:
        full_path = os.path.abspath(path)
        if not os.path.exists(full_path):
            raise HTTPException(status_code=404, detail="Path not found")

        items = []
        for item in os.listdir(full_path):
            item_path = os.path.join(full_path, item)
            items.append({
                "name": item,
                "path": os.path.relpath(item_path, "."),
                "is_directory": os.path.isdir(item_path),
                "size": os.path.getsize(item_path) if os.path.isfile(item_path) else 0
            })

        # Sort: directories first, then files, alphabetically
        items.sort(key=lambda x: (not x["is_directory"], x["name"].lower()))

        return {
            "path": path,
            "items": items
        }
    except Exception as e:
        logger.error(f"Error listing files: {e}")
        raise HTTPException(status_code=500, detail=f"Error listing files: {e}")

@app.get("/file")
async def read_file(path: str):
    """Read file content for editing"""
    try:
        if not os.path.exists(path):
            raise HTTPException(status_code=404, detail="File not found")

        if os.path.isdir(path):
            raise HTTPException(status_code=400, detail="Path is a directory")

        with open(path, 'r', encoding='utf-8') as f:
            content = f.read()

        return {
            "path": path,
            "content": content,
            "size": len(content)
        }
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="File is not text-readable")
    except Exception as e:
        logger.error(f"Error reading file: {e}")
        raise HTTPException(status_code=500, detail=f"Error reading file: {e}")

@app.put("/file")
async def write_file(path: str, content: str):
    """Write file content"""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)

        return {"message": "File saved successfully", "path": path}
    except Exception as e:
        logger.error(f"Error writing file: {e}")
        raise HTTPException(status_code=500, detail=f"Error writing file: {e}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
