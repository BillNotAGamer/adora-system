"""Small SDK-1.75 transfer schemas; internal DTOs remain the strict authority."""

from google.genai import types
from pydantic import BaseModel

from app.modules.atelier.schemas import Extraction


def provider_schema(operation: str) -> types.Schema | type[BaseModel]:
    def scalar(
        kind: types.Type,
        nullable: bool = False,
        minimum: int | None = None,
        maximum: int | None = None,
    ) -> types.Schema:
        return types.Schema(type=kind, nullable=nullable, minimum=minimum, maximum=maximum)

    if operation == "extract":
        # FAST already serializes successfully. Do not guess at its historical HTTP 400.
        return Extraction
    if operation not in {"plan", "repair"}:
        raise ValueError("Unsupported provider operation")
    stop = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "place_id": scalar(types.Type.STRING),
            "day": scalar(types.Type.INTEGER, False, 1, 7),
            "start_minute": scalar(types.Type.INTEGER, False, 0, 1439),
            "end_minute": scalar(types.Type.INTEGER, False, 1, 1440),
        },
        required=["place_id", "day", "start_minute", "end_minute"],
    )
    return types.Schema(
        type=types.Type.OBJECT,
        properties={
            "stops": types.Schema(type=types.Type.ARRAY, items=stop, min_items=1, max_items=49)
        },
        required=["stops"],
    )
