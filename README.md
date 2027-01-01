# polars-baseball

[![PyPI version](https://img.shields.io/pypi/v/polars-baseball.svg)](https://pypi.org/project/polars-baseball/)
[![Python versions](https://img.shields.io/pypi/pyversions/polars-baseball.svg)](https://pypi.org/project/polars-baseball/)
[![CI](https://github.com/nicko4o/polars-baseball/actions/workflows/pytest.yml/badge.svg)](https://github.com/nicko4o/polars-baseball/actions)
[![Codecov](https://img.shields.io/codecov/c/github/nicko4o/polars-baseball)](https://codecov.io/gh/nicko4o/polars-baseball)
[![License](https://img.shields.io/pypi/l/polars-baseball.svg)](https://github.com/nicko4o/polars-baseball/blob/main/LICENSE)
[![Downloads](https://img.shields.io/pypi/dm/polars-baseball.svg)](https://pypi.org/project/polars-baseball/)

Languages: [English](https://github.com/nicko4o/polars-baseball/blob/main/README.md) | [Traditional Chinese](https://github.com/nicko4o/polars-baseball/blob/main/README.zh-TW.md)

`polars-baseball` is a typed, async-first Python library for retrieving baseball analytics data from Statcast, Baseball Savant, FanGraphs, Baseball Reference, Lahman, Retrosheet, and the MLB Stats API directly into `polars.DataFrame`.

## Key Features

- **Polars-native & Async-first**: Every network data-fetching API is `async def` and returns `polars.DataFrame` (or `BRefSplits` / `pl.LazyFrame` where documented).
- **Unified Client**: `BaseballClient` manages HTTP connection pooling, retries, rate limiting (`HttpClient`), and optional local Parquet caching across 7 providers (`savant`, `fangraphs`, `bref`, `mlb`, `retrosheet`, `lahman`, `lookup`).

## Supported Data Sources

| Provider | Client Namespace | Coverage |
| --- | --- | --- |
| Baseball Savant / Statcast | `client.savant` | Pitch-level data, leaderboards, park factors, partitioned Parquet sync |
| MLB Stats API | `client.mlb` | Schedules, rosters, boxscores, play-by-play, standings, draft, Film Room |
| FanGraphs | `client.fangraphs` | Batting, pitching, fielding, team leaderboards, contracts & payroll |
| Baseball Reference | `client.bref` | Daily bWAR, game logs, splits (`BRefSplits`) |
| Lahman | `client.lahman` | Historical MLB batting, pitching, fielding, teams, awards tables |
| Retrosheet | `client.retrosheet` | Event files, game logs, postseason logs, rosters, schedules |
| Player & Team Lookups | `client.lookup` | Chadwick register ID mapping (MLBAM, FanGraphs, BRef, Retrosheet) |

## Installation

```bash
pip install polars-baseball
```

For local development:

```bash
git clone https://github.com/nicko4o/polars-baseball
cd polars-baseball
uv sync --all-extras
```

## Quick Start

```python
import asyncio
import polars as pl
from polars_baseball import BaseballClient


async def main() -> None:
    async with BaseballClient() as client:
        df = await client.savant.pitcher(
            start_date="2026-06-01",
            end_date="2026-06-01",
            # Use await client.lookup.playerid_lookup("Judge", "Aaron") to find player IDs
            player_id=506433,
        )
        summary = df.group_by("pitch_type").agg(
            pl.col("release_speed").mean().alias("mean_speed"),
            pl.len().alias("pitch_count"),
        )
        print(summary.sort("pitch_count", descending=True))


if __name__ == "__main__":
    asyncio.run(main())
```

Runnable scripts live in [`examples/`](https://github.com/nicko4o/polars-baseball/tree/main/examples) and interactive notebooks in [`notebooks/`](https://github.com/nicko4o/polars-baseball/tree/main/notebooks):

- [`examples/statcast_pitch_mix.py`](https://github.com/nicko4o/polars-baseball/blob/main/examples/statcast_pitch_mix.py) / [`notebooks/statcast_pitch_mix_demo.ipynb`](https://github.com/nicko4o/polars-baseball/blob/main/notebooks/statcast_pitch_mix_demo.ipynb)
- [`examples/fangraphs_leaderboard.py`](https://github.com/nicko4o/polars-baseball/blob/main/examples/fangraphs_leaderboard.py) / [`notebooks/fangraphs_leaderboard_demo.ipynb`](https://github.com/nicko4o/polars-baseball/blob/main/notebooks/fangraphs_leaderboard_demo.ipynb)
- [`examples/mlb_schedule.py`](https://github.com/nicko4o/polars-baseball/blob/main/examples/mlb_schedule.py) / [`notebooks/mlb_schedule_demo.ipynb`](https://github.com/nicko4o/polars-baseball/blob/main/notebooks/mlb_schedule_demo.ipynb)

## Web Services & Concurrency

Long-running services should manage one `BaseballClient` per application lifespan:

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
import polars_baseball as pb


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with pb.BaseballClient() as client:
        app.state.pb_client = client
        yield


app = FastAPI(lifespan=lifespan)


@app.get("/statcast")
async def get_statcast() -> dict[str, int]:
    client: pb.BaseballClient = app.state.pb_client
    df = await client.savant.statcast(start_date="2026-06-01", end_date="2026-06-02")
    return {"rows": df.height}
```

## Benchmarking

Median of 3 runs comparing `polars-baseball 0.31.3` (`polars 1.42.1`) against `pybaseball 2.2.7` on Python 3.11.15 (Linux x86_64):

| Scenario | Rows | polars-baseball Time | pybaseball Time | Speedup | polars-baseball Peak RSS (Δ) | pybaseball Peak RSS (Δ) | polars-baseball DF | pybaseball DF |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Statcast 7d (cold) | 26,073 | 2.64s | 2.54s | **0.96x** | 258.5 MiB (+197.7) | 447.0 MiB (+272.0) | 21.2 MiB | 28.8 MiB |
| Statcast 7d (warm cache) | 26,073 | 0.04s | 0.15s | **4.33x** | 174.1 MiB (+113.3) | 399.4 MiB (+224.4) | 21.2 MiB | 28.8 MiB |
| Statcast 14d (cold) | 53,646 | 5.08s | 5.06s | **1.00x** | 381.6 MiB (+320.8) | 788.0 MiB (+612.8) | 43.7 MiB | 59.3 MiB |
| Statcast Batter 2024 (Ohtani) | 2,914 | 0.38s | 0.34s | **0.90x** | 135.9 MiB (+75.0) | 198.0 MiB (+22.5) | 2.4 MiB | 2.9 MiB |
| Chadwick Register (full) | 26,185 | 5.11s | 6.48s | **1.27x** | 158.4 MiB (+97.5) | 587.2 MiB (+411.8) | 1.5 MiB | 2.3 MiB |

Cold network fetches are bound by upstream Baseball Savant latency, while `polars-baseball` cuts peak OS memory by **42%–73%** on multi-day Statcast and Chadwick Register workloads and delivers **4.3x faster** warm Parquet cache reads.

Reproduce the comparison or run internal regression profiles:

```bash
uv run --with pybaseball python benchmarks/compare_pybaseball.py --runs 3
python -m benchmarks run list
python -m benchmarks run statcast_7day_cold [--baseline] [--fail-if-regression]
```

## Documentation & Governance

- [Documentation Home & API Index](https://nicko4o.github.io/polars-baseball/)
- [Maintaining Guide](https://github.com/nicko4o/polars-baseball/blob/main/docs/MAINTAINING.md)
- [Contributing](https://github.com/nicko4o/polars-baseball/blob/main/.github/CONTRIBUTING.md) · [Security Policy](https://github.com/nicko4o/polars-baseball/blob/main/.github/SECURITY.md)

## Data Attribution & Best-Effort Notice

`polars-baseball` does not claim ownership of upstream datasets:

- **Retrosheet**: The information used here was obtained free of charge from and is copyrighted by Retrosheet ([www.retrosheet.org](https://www.retrosheet.org)).
- **Statcast & MLB Stats API**: Major League Baseball / Baseball Savant.
- **FanGraphs & Baseball Reference**: Rely on web scraping behind Cloudflare Turnstile and strict rate limits; access is **best-effort**. Configure `BaseballClient(bref_requests_per_minute=10, extra_headers={"Cookie": "..."})` (or set `CF_CLEARANCE`/`CF_COOKIE` env vars), or use local Parquet caching.
- **Lahman**: Lahman's Baseball Database by Sean Lahman.

## Citation & License

Cite via [`CITATION.cff`](https://github.com/nicko4o/polars-baseball/blob/main/CITATION.cff). Licensed under the [MIT License](https://github.com/nicko4o/polars-baseball/blob/main/LICENSE) by Nick.
