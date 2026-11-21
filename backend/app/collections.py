"""Collection identities and immutable ingestion settings for the private team store."""

import hashlib
import json
from typing import Annotated

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

CollectionId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
DocumentId = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class IngestionConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: int = Field(default=1, ge=1, le=1)
    chunk_size: int = Field(default=900, ge=64, le=8000)
    chunk_overlap: int = Field(default=120, ge=0, le=4000)
    splitter: str = Field(default="recursive-character-v1", pattern="^recursive-character-v1$")
    embedding: str = Field(default="all-MiniLM-L6-v2", pattern="^all-MiniLM-L6-v2$")

    @model_validator(mode="after")
    def valid_overlap(self):
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return self

    @property
    def version(self):
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()


class CollectionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: CollectionId
    config: IngestionConfig = Field(default_factory=IngestionConfig)


def store_name(collection_id):
    # Validate even when called outside the HTTP layer. Names never become paths.
    from pydantic import TypeAdapter

    TypeAdapter(CollectionId).validate_python(collection_id)
    return "medrag_documents" if collection_id == "default" else f"medrag_scope_{collection_id}"


def metadata(collection_id, config):
    return {"collection_id": collection_id, "ingestion_config": config.model_dump_json(),
            "config_version": config.version}


def config_of(store):
    raw = (store.metadata or {}).get("ingestion_config")
    # Legacy medrag_documents used these exact fixed chunking parameters.
    if raw is None:
        return IngestionConfig()
    config = IngestionConfig.model_validate_json(raw)
    if (store.metadata or {}).get("config_version") != config.version:
        raise HTTPException(409, "Collection configuration integrity check failed")
    return config


def describe(store, collection_id):
    config = config_of(store)
    ids = sorted(store.get(include=[])["ids"])
    version = hashlib.sha256(json.dumps([collection_id, config.version, ids]).encode()).hexdigest()
    return {"id": collection_id, "config": config.model_dump(), "config_version": config.version,
            "collection_version": version, "chunks": len(ids)}
