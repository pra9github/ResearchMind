import json
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.pipeline import stream_pipeline

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
app = FastAPI(title="ResearchMind API")


def sse(payload: dict) -> str:
    """Format one Server-Sent Event."""
    return f"data: {json.dumps(payload)}\n\n"


def parse_feedback(feedback: str) -> dict:
    score = re.search(r"Score:\s*(\d+(?:\.\d+)?)\s*/\s*10", feedback)
    verdict = re.search(r"One line Verdict:\s*(.+)", feedback)
    return {
        "score": score.group(1) if score else None,
        "verdict": verdict.group(1).strip() if verdict else "",
    }


@app.get("/api/research")
def research(topic: str = Query(..., max_length=200)):
    topic = topic.strip()
    if len(topic) < 3:
        raise HTTPException(status_code=422, detail="Topic must be at least 3 characters.")

    def event_stream():
        for event in stream_pipeline(topic):
            if event["type"] == "result":
                event["data"].update(parse_feedback(event["data"]["feedback"]))
            yield sse(event)
        yield sse({"type": "done"})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/")
def index():
    return FileResponse(FRONTEND_DIR / "index.html")

app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")