"""Bounded offline extraction from the pinned existing PBF into a new external directory."""

import argparse
import time
from datetime import UTC, datetime
from pathlib import Path

from harden import peak_working_set
from run import save
from travel_data.core import external_workspace
from travel_data.coverage import extract_coverage


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    workspace = external_workspace(args.workspace)
    output = (workspace / args.output).resolve()
    if output == workspace or not output.is_relative_to(workspace):
        raise ValueError("A fresh child directory in the external workspace is required")
    output.mkdir(exist_ok=False)
    started = time.perf_counter()
    rows, metadata = extract_coverage(
        workspace / "pilot-20261126-c/raw/vietnam.osm.pbf",
        datetime.now(UTC).isoformat(),
        output / "all-geometry-envelopes.json",
    )
    metadata["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    metadata["peak_process_working_set_bytes"] = peak_working_set()
    metadata["additional_network_bytes"] = 0
    save(output / "geometry-envelopes.json", rows)
    save(output / "geometry-metrics.json", metadata)
    print(f"Selected {len(rows)} bounded geometry records; output: {output}")


if __name__ == "__main__":
    main()
