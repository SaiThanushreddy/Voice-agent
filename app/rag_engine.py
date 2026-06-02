import logging
import time

import pandas as pd
import chromadb
from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction
from openai import OpenAI
from functools import lru_cache

from app.config import settings
from app.models import RAGResult, RAGHit

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _get_chroma_client() -> chromadb.PersistentClient:
    return chromadb.PersistentClient(path=str(settings.chroma_dir))


@lru_cache(maxsize=1)
def _get_embedding_function() -> OpenAIEmbeddingFunction:
    return OpenAIEmbeddingFunction(
        model_name=settings.embedding_model,
        api_key=settings.openai_api_key,
        dimensions=settings.embedding_dimensions,
    )


def get_collection() -> chromadb.Collection:
    client = _get_chroma_client()
    embedding_fn = _get_embedding_function()
    return client.get_or_create_collection(
        name=settings.chroma_collection_name,
        embedding_function=embedding_fn,
    )


def ingest(force: bool = False) -> None:
    collection = get_collection()
    existing = collection.count()
    if existing > 0 and not force:
        logger.info("[rag] Collection already has %s docs. Skipping ingest.", existing)
        return

    csv_path = settings.medicines_csv_path
    if not csv_path.exists():
        logger.warning("[rag] CSV not found: %s", csv_path)
        return

    df = pd.read_csv(csv_path)
    documents = []
    metadatas = []
    ids = []

    for idx, row in df.iterrows():
        row_dict = row.to_dict()
        text_parts = []
        for col, val in row_dict.items():
            if pd.notna(val) and col.lower() not in ("id",):
                text_parts.append(f"{col}: {val}")

        text = " | ".join(text_parts)
        documents.append(text)
        metadatas.append({k: str(v) for k, v in row_dict.items() if pd.notna(v)})
        ids.append(f"med_{idx}")

    batch_size = 200
    for i in range(0, len(documents), batch_size):
        end = min(i + batch_size, len(documents))
        collection.add(
            documents=documents[i:end],
            metadatas=metadatas[i:end],
            ids=ids[i:end],
        )

    logger.info("[rag] Ingested %s medicine documents into ChromaDB.", len(documents))


ingest_medicines = ingest


def search(query: str, top_k: int = 3) -> RAGResult:
    try:
        collection = get_collection()
    except Exception as e:
        logger.error("[rag] Failed to open ChromaDB collection: %s", e)
        return RAGResult(query=query, hits=[], found=False, total_hits=0)

    try:
        results = collection.query(query_texts=[query], n_results=top_k)
    except Exception as e:
        logger.error("[rag] ChromaDB query failed: %s", e)
        return RAGResult(query=query, hits=[], found=False, total_hits=0)

    hits: list[RAGHit] = []

    if results and results.get("documents"):
        for i, doc in enumerate(results["documents"][0]):
            metadata = (
                results["metadatas"][0][i]
                if results.get("metadatas")
                else {}
            )
            distance = (
                results["distances"][0][i]
                if results.get("distances") and results["distances"][0][i] is not None
                else None
            )
            score = (
                1.0 - float(distance)
                if distance is not None
                else 0.0
            )

            hits.append(RAGHit(
                content=doc,
                metadata=metadata,
                score=round(float(score), 4),
            ))

    found = len(hits) > 0
    return RAGResult(query=query, hits=hits, found=found, total_hits=len(hits))


def format_for_user(result: RAGResult) -> str:
    if not result.hits:
        return (
            "[Source: Drug Reference Database] I searched our drug reference "
            "database but found no matching documents for your query."
        )

    try:
        client = OpenAI(api_key=settings.openai_api_key)
    except Exception as e:
        logger.error("[rag] Failed to create OpenAI client: %s", e)
        return "[Source: Drug Reference Database] Unable to process results at this time."

    documents_text = "\n".join(
        f"Document {i}:\n{hit.content}"
        for i, hit in enumerate(result.hits, 1)
    )

    prompt = (
        "Convert these drug reference search results into a natural, "
        "spoken-language answer for TTS.\n\n"
        f"Query: {result.query}\n"
        f"Top {len(result.hits)} Results:{documents_text}\n"
        "RULES:\n"
        "- Speak naturally, as if answering a question out loud\n"
        "- Cite drug names clearly\n"
        "- Use words for numbers when appropriate\n"
        "- Be concise but complete\n"
        "- Do NOT use markdown, bullet points, or tables\n"
        '- Start with "[Source: Drug Reference Database]"\n'
        "- If results are empty say so clearly"
    )

    try:
        response = client.chat.completions.create(
            model=settings.openai_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=500,
            timeout=10.0,
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logger.error("[rag] LLM call failed during format_for_user: %s", e)
        return (
            "[Source: Drug Reference Database] I found some results "
            "but was unable to format them clearly."
        )


class RAGEngine:
    def __init__(self, top_k: int | None = None):
        self.top_k = top_k or settings.rag_top_k

    def search(self, query: str) -> RAGResult:
        return search(query, top_k=self.top_k)

    @staticmethod
    def format_for_user(result: RAGResult) -> str:
        return format_for_user(result)
