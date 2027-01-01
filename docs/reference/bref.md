---
description: "Retrieve Baseball Reference daily bWAR, single-season game logs, and splits (BRefSplits) with configurable rate limiting."
---

# Baseball Reference

!!! note
    All public data-fetching APIs are asynchronous. Use `await` inside an async environment, or `asyncio.run()` in scripts.

Retrieves daily WAR (`bwar_bat`, `bwar_pitch`), single-season `game_logs`, and structured `splits` (`BRefSplits`) from Baseball Reference.

!!! warning
    Baseball Reference enforces strict rate limits and Cloudflare Turnstile anti-bot protection. Configure `bref_requests_per_minute` and `extra_headers` on `BaseballClient` (or `HttpClient`), or rely on local Parquet caching.

## Example

```python
import asyncio
from polars_baseball import BaseballClient


async def main() -> None:
    async with BaseballClient(bref_requests_per_minute=10) as client:
        batting_war = await client.bref.bwar_bat(all_columns=False)
        print(batting_war.head())


if __name__ == "__main__":
    asyncio.run(main())
```

## Available Methods

| Category | Methods |
| --- | --- |
| Daily WAR | `bwar_bat`, `bwar_pitch` |
| Player game logs & splits | `game_logs`, `splits` (returns `BRefSplits`) |

## API Reference

::: polars_baseball.bref.BRefClient

::: polars_baseball.bref.BRefSplits
