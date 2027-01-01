---
description: "Load Lahman historical MLB batting, pitching, fielding, teams, awards, and Hall of Fame tables as Polars DataFrames."
---

# Lahman

!!! note
    All public data-fetching APIs are asynchronous. Use `await` inside an async environment, or `asyncio.run()` in scripts.

Retrieves compiled Parquet tables from local cache or `POLARS_BASEBALL_DATASETS_URL`. When no compiled dataset root is configured, the gateway downloads and compiles the requested table from the upstream ZIP archive.

## Example

```python
import asyncio
from polars_baseball import BaseballClient


async def main() -> None:
    async with BaseballClient() as client:
        batting_df = await client.lahman.batting()
        print(batting_df.head())


if __name__ == "__main__":
    asyncio.run(main())
```

## Available Methods

| Category | Methods |
| --- | --- |
| Player & team stats | `batting`, `batting_post`, `pitching`, `pitching_post`, `fielding`, `fielding_of`, `fielding_of_split`, `fielding_post`, `appearances` |
| Teams & parks | `teams_core`, `teams_franchises`, `teams_half`, `teams_upstream`, `home_games`, `parks`, `series_post` |
| People & management | `people`, `managers`, `managers_half`, `college_playing`, `schools`, `salaries` |
| Awards & honors | `all_star_full`, `awards_managers`, `awards_players`, `awards_share_managers`, `awards_share_players`, `hall_of_fame` |
| Dataset archive | `download` |

## API Reference

::: polars_baseball.lahman.LahmanClient
