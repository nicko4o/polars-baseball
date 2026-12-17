"""Side-by-side wall-time and OS memory benchmark: polars-baseball vs pybaseball.

Run with:
    uv run --with pybaseball python benchmarks/compare_pybaseball.py
    uv run --with pybaseball python benchmarks/compare_pybaseball.py --runs 3
"""

from __future__ import annotations

import argparse
import asyncio
import gc
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

LibraryName = Literal["polars-baseball", "pybaseball"]

BYTES_PER_MIB = 1024 * 1024
KIB_PER_MIB = 1024.0
DEFAULT_SUBPROCESS_TIMEOUT_SECONDS = 300
OHTANI_MLBAM_ID = 660271
STATCAST_7D_START = "2024-04-01"
STATCAST_7D_END = "2024-04-07"
STATCAST_14D_END = "2024-04-14"
SEASON_2024_START = "2024-03-20"
SEASON_2024_END = "2024-10-01"
WORKER_JSON_PREFIX = "__BENCH_RESULT__:"


@dataclass(frozen=True)
class ScenarioSpec:
    name: str
    label: str
    warm_cache: bool


@dataclass(frozen=True)
class WorkerResult:
    scenario: str
    library: LibraryName
    wall_seconds: float
    peak_rss_mib: float
    peak_delta_mib: float
    df_size_mib: float
    rows: int
    cols: int


SCENARIOS: dict[str, ScenarioSpec] = {
    "statcast_7d_cold": ScenarioSpec(
        name="statcast_7d_cold",
        label="Statcast 7d (cold)",
        warm_cache=False,
    ),
    "statcast_7d_warm": ScenarioSpec(
        name="statcast_7d_warm",
        label="Statcast 7d (warm cache)",
        warm_cache=True,
    ),
    "statcast_14d_cold": ScenarioSpec(
        name="statcast_14d_cold",
        label="Statcast 14d (cold)",
        warm_cache=False,
    ),
    "statcast_batter_season": ScenarioSpec(
        name="statcast_batter_season",
        label="Statcast Batter 2024 (Ohtani)",
        warm_cache=False,
    ),
    "chadwick_register": ScenarioSpec(
        name="chadwick_register",
        label="Chadwick Register (full)",
        warm_cache=False,
    ),
}


def _read_proc_status_mib(field: str) -> float | None:
    """Read a memory metric (e.g., VmRSS, VmHWM) in MiB from Linux /proc/self/status."""
    status_path = Path("/proc/self/status")
    if not status_path.exists():
        return None
    for line in status_path.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{field}:"):
            parts = line.split()
            return int(parts[1]) / KIB_PER_MIB
    return None


def _read_rusage_maxrss_mib() -> float:
    """Fallback peak RSS reader via POSIX resource.getrusage (macOS bytes, other POSIX KiB)."""
    try:
        import resource
    except ImportError as exc:
        raise RuntimeError(f"Unsupported platform for OS RSS measurement: {sys.platform}") from exc
    maxrss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    divisor = float(BYTES_PER_MIB) if sys.platform == "darwin" else KIB_PER_MIB
    return maxrss / divisor


def _read_rss_mib(*, peak: bool) -> float:
    field = "VmHWM" if peak else "VmRSS"
    proc_value = _read_proc_status_mib(field)
    if proc_value is not None:
        return proc_value
    return _read_rusage_maxrss_mib()


async def _run_polars_baseball(scenario: str, cache_dir: Path | None) -> tuple[int, int, float]:
    from polars_baseball import BaseballClient

    client = BaseballClient.with_file_cache(cache_dir) if cache_dir is not None else BaseballClient.with_null_cache()
    async with client:
        if scenario in ("statcast_7d_cold", "statcast_7d_warm"):
            df = await client.savant.statcast(STATCAST_7D_START, STATCAST_7D_END, verbose=False, parallel=True)
        elif scenario == "statcast_14d_cold":
            df = await client.savant.statcast(STATCAST_7D_START, STATCAST_14D_END, verbose=False, parallel=True)
        elif scenario == "statcast_batter_season":
            df = await client.savant.batter(SEASON_2024_START, SEASON_2024_END, OHTANI_MLBAM_ID)
        elif scenario == "chadwick_register":
            df = await client.lookup.chadwick_register(save=cache_dir is not None)
        else:
            raise ValueError(f"Unknown scenario: {scenario}")

    return df.height, df.width, float(df.estimated_size("mb"))


def _run_pybaseball(scenario: str, cache_dir: Path | None) -> tuple[int, int, float]:
    import warnings

    import pybaseball

    warnings.filterwarnings("ignore", category=FutureWarning)
    if cache_dir is not None:
        pybaseball.cache.config.cache_directory = str(cache_dir)
        pybaseball.cache.enable()
    else:
        pybaseball.cache.disable()

    if scenario in ("statcast_7d_cold", "statcast_7d_warm"):
        df = pybaseball.statcast(STATCAST_7D_START, STATCAST_7D_END, verbose=False, parallel=True)
    elif scenario == "statcast_14d_cold":
        df = pybaseball.statcast(STATCAST_7D_START, STATCAST_14D_END, verbose=False, parallel=True)
    elif scenario == "statcast_batter_season":
        df = pybaseball.statcast_batter(SEASON_2024_START, SEASON_2024_END, OHTANI_MLBAM_ID)
    elif scenario == "chadwick_register":
        df = pybaseball.chadwick_register(save=cache_dir is not None)
    else:
        raise ValueError(f"Unknown scenario: {scenario}")

    mem_mib = float(df.memory_usage(deep=True).sum()) / BYTES_PER_MIB
    return int(df.shape[0]), int(df.shape[1]), mem_mib


def _execute_worker(scenario: str, library: LibraryName, cache_dir: Path | None) -> WorkerResult:
    # Pre-import target library before measuring baseline RSS so delta isolates the API call.
    if library == "polars-baseball":
        import polars_baseball  # noqa: F401
    else:
        import pybaseball  # noqa: F401

    gc.collect()
    baseline_rss_mib = _read_rss_mib(peak=False)
    start = time.perf_counter()

    if library == "polars-baseball":
        rows, cols, df_size_mib = asyncio.run(_run_polars_baseball(scenario, cache_dir))
    else:
        rows, cols, df_size_mib = _run_pybaseball(scenario, cache_dir)

    wall_seconds = time.perf_counter() - start
    peak_rss_mib = _read_rss_mib(peak=True)
    peak_delta_mib = max(0.0, peak_rss_mib - baseline_rss_mib)

    return WorkerResult(
        scenario=scenario,
        library=library,
        wall_seconds=wall_seconds,
        peak_rss_mib=peak_rss_mib,
        peak_delta_mib=peak_delta_mib,
        df_size_mib=df_size_mib,
        rows=rows,
        cols=cols,
    )


def _invoke_worker(scenario: str, library: LibraryName, cache_dir: Path | None) -> WorkerResult:
    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--worker",
        "--scenario",
        scenario,
        "--library",
        library,
    ]
    if cache_dir is not None:
        cmd.extend(["--cache-dir", str(cache_dir)])

    env = dict(os.environ)
    if cache_dir is not None:
        env["POLARS_BASEBALL_CACHE_DIR"] = str(cache_dir)

    completed = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        env=env,
        timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"Worker failed ({library} / {scenario}, exit={completed.returncode}):\n"
            f"STDOUT:\n{completed.stdout}\nSTDERR:\n{completed.stderr}"
        )

    for line in reversed(completed.stdout.splitlines()):
        if line.startswith(WORKER_JSON_PREFIX):
            payload = json.loads(line[len(WORKER_JSON_PREFIX) :])
            return WorkerResult(**payload)

    raise RuntimeError(f"No benchmark result payload in worker stdout:\n{completed.stdout}")


def _aggregate_runs(results: list[WorkerResult]) -> WorkerResult:
    first = results[0]
    return WorkerResult(
        scenario=first.scenario,
        library=first.library,
        wall_seconds=statistics.median(r.wall_seconds for r in results),
        peak_rss_mib=statistics.median(r.peak_rss_mib for r in results),
        peak_delta_mib=statistics.median(r.peak_delta_mib for r in results),
        df_size_mib=statistics.median(r.df_size_mib for r in results),
        rows=first.rows,
        cols=first.cols,
    )


def _run_scenario(spec: ScenarioSpec, runs: int) -> tuple[WorkerResult, WorkerResult]:
    pb_runs: list[WorkerResult] = []
    py_runs: list[WorkerResult] = []

    with tempfile.TemporaryDirectory(prefix=f"bench_{spec.name}_") as tmp:
        tmp_path = Path(tmp)
        pb_cache = tmp_path / "polars_baseball" if spec.warm_cache else None
        py_cache = tmp_path / "pybaseball" if spec.warm_cache else None

        if spec.warm_cache:
            assert pb_cache is not None and py_cache is not None
            pb_cache.mkdir(parents=True, exist_ok=True)
            py_cache.mkdir(parents=True, exist_ok=True)
            _invoke_worker(spec.name, "polars-baseball", pb_cache)
            _invoke_worker(spec.name, "pybaseball", py_cache)

        for _ in range(runs):
            pb_runs.append(_invoke_worker(spec.name, "polars-baseball", pb_cache))
            py_runs.append(_invoke_worker(spec.name, "pybaseball", py_cache))

    return _aggregate_runs(pb_runs), _aggregate_runs(py_runs)


def _format_markdown_table(pairs: list[tuple[ScenarioSpec, WorkerResult, WorkerResult]]) -> str:
    header = (
        "| Scenario | Rows | polars-baseball Time | pybaseball Time | Speedup | "
        "polars-baseball Peak RSS (Δ) | pybaseball Peak RSS (Δ) | "
        "polars-baseball DF | pybaseball DF |"
    )
    sep = "|---|---:|---:|---:|---:|---:|---:|---:|---:|"
    lines = [header, sep]
    for spec, pb, py in pairs:
        speedup = py.wall_seconds / pb.wall_seconds if pb.wall_seconds > 0 else 0.0
        rows_str = f"{pb.rows:,}" if pb.rows == py.rows else f"{pb.rows:,} / {py.rows:,}"
        lines.append(
            f"| {spec.label} | {rows_str} | {pb.wall_seconds:.2f}s | {py.wall_seconds:.2f}s | "
            f"**{speedup:.2f}x** | {pb.peak_rss_mib:.1f} MiB (+{pb.peak_delta_mib:.1f}) | "
            f"{py.peak_rss_mib:.1f} MiB (+{py.peak_delta_mib:.1f}) | "
            f"{pb.df_size_mib:.1f} MiB | {py.df_size_mib:.1f} MiB |"
        )
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Benchmark polars-baseball vs pybaseball (wall time & OS RSS memory).")
    parser.add_argument(
        "--scenarios",
        nargs="+",
        choices=list(SCENARIOS),
        default=list(SCENARIOS),
        help="Scenarios to run (default: all)",
    )
    parser.add_argument("--runs", type=int, default=1, help="Number of timed runs per scenario (median reported)")
    parser.add_argument("--json", action="store_true", help="Print JSON output instead of Markdown table")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--scenario", type=str, default=None, help=argparse.SUPPRESS)
    parser.add_argument("--library", choices=["polars-baseball", "pybaseball"], default=None, help=argparse.SUPPRESS)
    parser.add_argument("--cache-dir", type=str, default=None, help=argparse.SUPPRESS)
    return parser


def main() -> int:
    args = _build_parser().parse_args()

    if args.worker:
        cache_dir = Path(args.cache_dir) if args.cache_dir else None
        result = _execute_worker(args.scenario, args.library, cache_dir)
        print(f"{WORKER_JSON_PREFIX}{json.dumps(asdict(result))}")
        return 0

    pairs: list[tuple[ScenarioSpec, WorkerResult, WorkerResult]] = []
    for name in args.scenarios:
        spec = SCENARIOS[name]
        print(f"Running {spec.label}...", file=sys.stderr, flush=True)
        pb_res, py_res = _run_scenario(spec, runs=args.runs)
        pairs.append((spec, pb_res, py_res))

    if args.json:
        payload = [
            {
                "scenario": spec.name,
                "label": spec.label,
                "polars_baseball": asdict(pb),
                "pybaseball": asdict(py),
            }
            for spec, pb, py in pairs
        ]
        print(json.dumps(payload, indent=2))
    else:
        print(_format_markdown_table(pairs))

    return 0


if __name__ == "__main__":
    sys.exit(main())
