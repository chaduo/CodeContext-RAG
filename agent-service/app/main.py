import sys
import time
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI
from pydantic import BaseModel, Field


BASE_DIR = Path(__file__).resolve().parents[2]
RAG_BASELINE_DIR = BASE_DIR / "rag-baseline"
sys.path.insert(0, str(RAG_BASELINE_DIR))

from baseline import DATA_DIR, build_chunks, read_documents, retrieve  # noqa: E402


app = FastAPI(title="CodeContext Agent Service", version="0.1.0")


class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)
    use_ast: bool = True


class RetrievedChunk(BaseModel):
    rank: int
    score: float
    file_path: str
    content_preview: str
    symbol_name: str | None = None
    symbol_type: str | None = None
    start_line: int | None = None
    end_line: int | None = None


class RetrieveResponse(BaseModel):
    query: str
    top_k: int
    use_ast: bool
    latency_ms: float
    results: list[RetrievedChunk]


@lru_cache(maxsize=2)
def load_chunks(use_ast: bool) -> tuple[list[dict], int]:
    docs = read_documents(DATA_DIR)
    chunks = build_chunks(docs, use_ast=use_ast)
    return chunks, len(docs)


@app.get("/health")
def health() -> dict:
    ast_chunks, docs_count = load_chunks(True)
    token_chunks, _ = load_chunks(False)
    return {
        "status": "ok",
        "docs": docs_count,
        "ast_chunks": len(ast_chunks),
        "token_chunks": len(token_chunks),
    }


@app.post("/retrieve", response_model=RetrieveResponse)
def retrieve_endpoint(req: RetrieveRequest) -> RetrieveResponse:
    started = time.perf_counter()
    chunks, _ = load_chunks(req.use_ast)
    results = retrieve(req.query, chunks, top_k=req.top_k)
    latency_ms = (time.perf_counter() - started) * 1000

    return RetrieveResponse(
        query=req.query,
        top_k=req.top_k,
        use_ast=req.use_ast,
        latency_ms=round(latency_ms, 2),
        results=[
            RetrievedChunk(
                rank=index,
                score=round(float(chunk.get("score", 0.0)), 4),
                file_path=chunk["file_path"],
                symbol_name=chunk.get("symbol_name"),
                symbol_type=chunk.get("symbol_type"),
                start_line=chunk.get("start_line"),
                end_line=chunk.get("end_line"),
                content_preview=chunk.get("content", "")[:500],
            )
            for index, chunk in enumerate(results, start=1)
        ],
    )

