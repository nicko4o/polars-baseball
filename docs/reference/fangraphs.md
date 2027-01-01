---
description: "Fetch FanGraphs batting, pitching, fielding, team leaderboards, and RosterResource contract/payroll data into Polars DataFrames."
---

# FanGraphs

!!! note
    All public data-fetching APIs are asynchronous. Use `await` inside an async environment, or `asyncio.run()` in scripts.

Retrieves player and team leaderboards (`batting`, `pitching`, `fielding`, `team_*`, `season_schedule`, `leaderboard`) and RosterResource contract/payroll data (`contracts`, `contract_years`, `team_payroll`) from FanGraphs.

## Leaderboard Filtering (`filters`)

Pass conditions as 3-tuples or `FanGraphsFilter` objects (`>`, `>=`, `<`, `<=`, `==`/`=`, `!=`):

```python
import polars_baseball as pb

filters_tuple = [("HR", ">", 40), ("AVG", ">=", 0.300)]
filters_factory = [pb.fangraphs.FanGraphsFilter.gt("HR", 40)]
filters_enum = [pb.fangraphs.FanGraphsFilter("HR", pb.fangraphs.FanGraphsFilterOp.GT, 40)]
```

## Example

```python
import asyncio
from polars_baseball import BaseballClient


async def main() -> None:
    async with BaseballClient() as client:
        df = await client.fangraphs.batting(
            start_season=2024,
            filters=[("HR", ">", 40), ("AVG", ">=", 0.300)],
        )
        print(df.head())


if __name__ == "__main__":
    asyncio.run(main())
```

## Contracts and Payroll (`contracts`, `contract_years`, `team_payroll`)

All three methods share the cached FanGraphs RosterResource payroll page per `(team, season)` (available from `2020` onward) and return monetary fields as `Float64` to preserve decimal AAV and CBT figures:

- **Nominal cash salary (`season_salary`, `salary`, `base_salary`)**: Scheduled face-value compensation for the season (including deferred portions).
- **AAV / CBT hit (`aav`, `cbt_hit`)**: Average annual value used for Competitive Balance Tax (luxury tax) accounting. For contracts with deferred payments, FanGraphs reports the present-value (deferred-adjusted) figure rather than the nominal salary (for example, Shohei Ohtani's `$70M` nominal salary vs. `~$46.1M` AAV / CBT hit). Deferral details are preserved in `payroll_note`.
- **Future contracts & `contract_years` scope**: All roster entries (guaranteed, arbitration, pre-arbitration, non-40-man, and future extensions) are retained with explicit `payroll_type`, `contract_type`, and `is_future_contract` columns. For future contracts without a row for the requested `season`, `season_salary` and `cbt_hit` are `null`. `contract_years()` returns all contract years embedded on the fetched sheet, and `team_payroll()` filters to `season` unless `all_years=True`.

## Available Methods

| Category | Methods |
| --- | --- |
| Player leaderboards | `batting`, `pitching`, `fielding`, `leaderboard` |
| Team leaderboards | `team_batting`, `team_pitching`, `team_fielding`, `team_starters`, `team_relievers` |
| Contracts & payroll | `contracts`, `contract_years`, `team_payroll` |
| Schedule | `season_schedule` |

## API Reference

::: polars_baseball.fangraphs.FanGraphsClient
