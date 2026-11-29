"""Small SDK-1.75 transfer schemas; internal DTOs remain the strict authority."""

from google.genai import types


def provider_schema(operation: str) -> types.Schema:
    def scalar(
        kind: types.Type,
        nullable: bool = False,
        minimum: int | None = None,
        maximum: int | None = None,
    ) -> types.Schema:
        return types.Schema(type=kind, nullable=nullable, minimum=minimum, maximum=maximum)

    if operation == "adora-intent-interpretation-v1":
        from app.modules.demo_planning.smart import INTENTS

        return types.Schema(
            type=types.Type.OBJECT,
            required=["ranked", "pace", "comfort", "explanation"],
            properties={
                "ranked": types.Schema(
                    type=types.Type.ARRAY,
                    min_items=1,
                    max_items=5,
                    items=types.Schema(
                        type=types.Type.OBJECT,
                        required=["intent", "weight"],
                        properties={
                            "intent": types.Schema(type=types.Type.STRING, enum=list(INTENTS)),
                            "weight": scalar(types.Type.INTEGER, minimum=1, maximum=100),
                        },
                    ),
                ),
                "pace": types.Schema(type=types.Type.STRING, enum=["slow", "balanced", "active"]),
                "comfort": types.Schema(
                    type=types.Type.STRING, enum=["rest", "time", "cost", "balanced"]
                ),
                "explanation": types.Schema(
                    type=types.Type.STRING,
                    enum=["interest-match", "rest-priority", "time-priority", "cost-priority"],
                ),
            },
        )
    if operation == "extract":
        # SDK-supported minimal transfer subset, independently revalidated by Extraction.
        fields = {
            name: scalar(types.Type.STRING, True)
            for name in ("destination_id", "start_date", "intention", "companions")
        }
        for name, lower, upper in (("days", 1, 7), ("travelers", 1, 12), ("budget_vnd", 0, 10**15)):
            fields[name] = scalar(types.Type.INTEGER, True, lower, upper)
        fields["require_accessible"] = scalar(types.Type.BOOLEAN, True)
        for name, values in (
            ("tier", ["lean", "balanced", "curated"]),
            ("pace", ["slow", "balanced", "active"]),
        ):
            fields[name] = types.Schema(type=types.Type.STRING, nullable=True, enum=values)
        return types.Schema(
            type=types.Type.OBJECT,
            properties={"inferred": types.Schema(type=types.Type.OBJECT, properties=fields)},
            required=["inferred"],
        )
    if operation == "reference_plan_v1":
        return types.Schema(
            type=types.Type.OBJECT,
            properties={
                "stops": types.Schema(
                    type=types.Type.ARRAY,
                    min_items=1,
                    max_items=28,
                    items=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "reference_id": scalar(types.Type.STRING),
                            "day": scalar(types.Type.INTEGER, False, 1, 7),
                        },
                        required=["reference_id", "day"],
                    ),
                )
            },
            required=["stops"],
        )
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
