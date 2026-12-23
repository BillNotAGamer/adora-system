"""Explicit bounded re-acquisition of the reviewed COD-AB release, never Wikidata diagnostics."""

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from harden import BOUNDARY_HASH
from run import save
from travel_data.acquire import UA
from travel_data.core import external_workspace

METADATA = "https://data.humdata.org/api/3/action/package_show?id=cod-ab-vnm"
RESOURCE_ID = "048a6012-a8c2-4fa9-be87-cb6c01e9afbf"
RESOURCE = (
    "https://data.humdata.org/dataset/3cb544a9-9d04-4f54-94e2-93230efd8ceb/"
    "resource/048a6012-a8c2-4fa9-be87-cb6c01e9afbf/download/vnm_admin_boundaries.geojson.zip"
)


def bounded_get(client: httpx.Client, url: str, path: Path, cap: int) -> dict[str, Any]:
    if url not in (METADATA, RESOURCE):
        raise ValueError("Only the reviewed public COD-AB endpoints are allowed")
    size, digest = 0, hashlib.sha256()
    with client.stream("GET", url) as response:
        response.raise_for_status()
        if int(response.headers.get("content-length", "0")) > cap:
            raise ValueError("Announced transfer cap exceeded")
        with path.open("xb") as output:
            for part in response.iter_bytes():
                size += len(part)
                if size > cap:
                    raise ValueError("Transfer cap exceeded; partial evidence retained")
                digest.update(part)
                output.write(part)
    return {
        "url": url,
        "bytes": size,
        "sha256": digest.hexdigest(),
        "retrieved_at": datetime.now(UTC).isoformat(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    workspace = external_workspace(args.workspace)
    output = (workspace / args.output).resolve()
    if output == workspace or not output.is_relative_to(workspace):
        raise ValueError("Fresh external child directory required")
    output.mkdir(exist_ok=False)
    with httpx.Client(
        timeout=30,
        follow_redirects=False,
        headers={"User-Agent": UA, "Accept-Encoding": "identity"},
    ) as client:
        metadata = bounded_get(client, METADATA, output / "metadata.json", 100_000)
        source = json.loads((output / "metadata.json").read_bytes())["result"]
        resource = next(r for r in source["resources"] if r["id"] == RESOURCE_ID)
        if source["license_id"] != "cc-by-igo" or resource["url"] != RESOURCE:
            raise ValueError("Source identity/license/resource changed; new review required")
        save(
            output / "transfer-plan.json",
            {"resource": RESOURCE, "announced_bytes": resource["size"], "cap": 32 * 1024 * 1024},
        )
        archive = bounded_get(client, RESOURCE, output / "boundaries.zip", 32 * 1024 * 1024)
        if archive["sha256"] != BOUNDARY_HASH:
            raise ValueError("Boundary release changed; retain raw evidence, do not classify")
        save(output / "acquisition.json", {"metadata": metadata, "archive": archive})


if __name__ == "__main__":
    main()
