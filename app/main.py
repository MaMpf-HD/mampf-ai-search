import uuid
from fastapi import FastAPI
from pydantic import BaseModel
from typing import Optional

app = FastAPI(title="MaMpfsearch API")

# --- Pydantic Models for Request Bodies ---

class IngestRequest(BaseModel):
    # Mock payload for now; later this might take a file ID or upload path
    lecture_id: str

class SearchRequest(BaseModel):
    query: str
    filters: Optional[dict] = None

# --- API Endpoints ---

@app.get("/health")
def get_health():
    """
    Returns if the API is fully functional[cite: 86, 87].
    """
    return {"status": "ok"}

@app.post("/ingest")
def post_ingest(request: IngestRequest):
    """
    Processes a document or lecture and inserts it into the database for searching[cite: 82, 83].
    Returns a job id[cite: 83].
    """
    # Generate a random UUID to act as our mock job ID
    mock_job_id = str(uuid.uuid4())
    return {"job_id": mock_job_id}

@app.get("/status/{job_id}")
def get_status(job_id: str):
    """
    Takes a job id of an ingest request and returns the state of that job[cite: 88, 89].
    Possible states include: 'received', 'processing', 'failed', and 'finished'[cite: 38].
    """
    # Hardcoded mock response for local testing
    return {
        "job_id": job_id, 
        "state": "received" 
    }

@app.post("/search")
def post_search(request: SearchRequest):
    """
    Takes filters and a query and returns the top k matches for that query[cite: 84, 85].
    """
    # Returns an empty mock list of matches for now
    return {
        "query": request.query, 
        "matches": []
    }