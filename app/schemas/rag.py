"""Pydantic schemas for Milestone 05 Agentic RAG API."""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class RAGQueryRequest(BaseModel):
    """Request schema for Agentic RAG question answering."""

    query: str = Field(..., min_length=1, description="User question in Vietnamese or English")
    top_k: Optional[int] = Field(
        default=None,
        ge=1,
        le=20,
        description="Maximum chunks fetched per retrieval sub-query (default: RAG_DEFAULT_TOP_K setting)",
    )
    candidate_limit: Optional[int] = Field(
        default=None,
        ge=2,
        le=100,
        description="Candidate pool per retriever branch before fusion/reranking (default: RAG_CANDIDATE_LIMIT setting)",
    )
    document_id: Optional[str] = Field(
        default=None,
        description="Optional document_id filter restricting retrieval to a single document",
    )
    enable_reranking: Optional[bool] = Field(
        default=None,
        description="Enable Cross-Encoder reranking during hybrid retrieval (default: RAG_ENABLE_RERANKING setting)",
    )
    max_iterations: Optional[int] = Field(
        default=None,
        ge=1,
        le=5,
        description="Optional cap on multi-hop retrieval iterations",
    )


class RAGCitation(BaseModel):
    """Source citation pointing to a verified retrieved document chunk."""

    chunk_id: str = Field(..., description="Unique retrieved chunk ID")
    document_id: str = Field(..., description="Parent document ID")
    filename: str = Field(..., description="Source document filename")
    page: Optional[int] = Field(default=None, description="1-based source page number if available")
    content_type: str = Field(default="paragraph", description="Chunk content type")
    score: float = Field(..., description="Retrieval relevance score")
    excerpt: str = Field(..., description="Relevant excerpt from the cited chunk")


class RAGExecutionMetadata(BaseModel):
    """Execution telemetry returned for an Agentic RAG query without internal chain-of-thought."""

    route: Literal["simple", "multi_hop"] = Field(..., description="Selected query execution route")
    sub_queries: List[str] = Field(default_factory=list, description="Sub-queries executed")
    iterations: int = Field(..., ge=0, description="Number of retrieval iterations executed")
    tool_calls: int = Field(..., ge=0, description="Total hybrid retrieval tool invocations")
    total_retrieved_chunks: int = Field(..., ge=0, description="Raw chunks returned across tool calls")
    unique_evidence_chunks: int = Field(..., ge=0, description="Deduplicated chunks retained as evidence")
    model: str = Field(..., description="Configured LLM model identifier")
    insufficient_evidence: bool = Field(..., description="Whether evidence was insufficient")
    validation_passed: bool = Field(..., description="Whether grounding & citation validation passed")
    execution_time_ms: float = Field(..., ge=0.0, description="End-to-end latency in milliseconds")
    llm_calls: int = Field(default=0, ge=0, description="LLM chat completions made for this query")
    prompt_tokens: Optional[int] = Field(
        default=None, ge=0, description="Prompt tokens reported by the LLM provider (None if not reported)"
    )
    completion_tokens: Optional[int] = Field(
        default=None, ge=0, description="Completion tokens reported by the LLM provider (None if not reported)"
    )
    total_tokens: Optional[int] = Field(
        default=None, ge=0, description="Total tokens reported by the LLM provider (None if not reported)"
    )
    evidence_chars: Optional[int] = Field(
        default=None, ge=0, description="Characters of evidence text retrieved for generation"
    )
    compressed_evidence_chars: Optional[int] = Field(
        default=None, ge=0, description="Characters of evidence sent to the LLM after compression (None if off)"
    )
    unsupported_numbers: Optional[List[str]] = Field(
        default=None,
        description="Numbers in the answer not found in the cited evidence (None if the guardrail is off "
        "or no answer was checked)",
    )


class RAGQueryResponse(BaseModel):
    """Response schema for Agentic RAG question answering."""

    query: str = Field(..., description="Original user query")
    answer: str = Field(..., description="Grounded answer based strictly on retrieved evidence")
    citations: List[RAGCitation] = Field(default_factory=list, description="Verified source citations")
    insufficient_evidence: bool = Field(
        ...,
        description="True when retrieved documents do not contain enough evidence to answer",
    )
    status: Literal["answered", "insufficient_evidence"] = Field(
        ...,
        description="Outcome classification of the RAG pipeline",
    )
    metadata: RAGExecutionMetadata = Field(..., description="Structured pipeline execution metadata")
