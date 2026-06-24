from fastapi import APIRouter

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/providers")
def providers():
    return {
        "providers": [
            {"value": "openai", "label": "OpenAI"},
            {"value": "local", "label": "Local Gemma / Ollama"},
        ]
    }

