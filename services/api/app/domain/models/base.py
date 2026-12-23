"""Shared SQLAlchemy metadata for the authoritative ADORA schema."""

from typing import Any

from sqlalchemy import MetaData
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase

SCHEMA_NAME = "adora"


class Base(DeclarativeBase):
    """One registry: 24 baseline tables plus six additive PE-01 tables."""

    metadata = MetaData(schema=SCHEMA_NAME)
    type_annotation_map = {dict[str, Any]: JSONB}
