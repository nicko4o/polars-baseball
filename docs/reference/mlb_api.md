---
description: "Async Python wrapper for the official MLB Stats API and Film Room: schedules, rosters, boxscores, play-by-play, standings, and draft data."
---

# MLB Stats API

!!! note
    All public data-fetching APIs are asynchronous. Use `await` inside an async environment, or `asyncio.run()` in scripts.

Access official MLB Stats API endpoints (`statsapi.mlb.com`) and MLB Film Room video search via `client.mlb`.

!!! tip
    Player endpoints require numeric MLBAM `person_id` values. Use `await client.lookup.playerid_lookup("Ohtani", "Shohei")` to find `key_mlbam`.

All endpoints enforce strict Polars schemas defined in [`polars_baseball/_schemas/mlb.py`](https://github.com/nicko4o/polars-baseball/blob/main/polars_baseball/_schemas/mlb.py).

## Example

```python
import asyncio
import polars_baseball as pb


async def main() -> None:
    async with pb.BaseballClient() as client:
        schedule = await client.mlb.schedule(date="2026-06-01")
        leaders = await client.mlb.stat_leaders(["homeRuns"], season=2026, stat_group="hitting")
        print(schedule.select(["gamePk", "awayTeamName", "homeTeamName"]).head())
        print(leaders.head())


if __name__ == "__main__":
    asyncio.run(main())
```

## Available Methods

| Category | Methods |
| --- | --- |
| Schedules & standings | `schedule`, `postseason_schedule`, `standings` |
| Games & live feeds | `game_boxscore`, `game_boxscore_stats`, `game_context`, `game_feed_live`, `game_highlights`, `game_linescore`, `game_play_by_play`, `game_win_probability` |
| Players & stats | `people`, `people_awards`, `player_stats`, `pitch_arsenal`, `stat_leaders`, `team_stats` |
| Teams & taxonomy | `teams`, `resolve_team_id`, `roster`, `leagues`, `divisions`, `venues` |
| Draft, transactions & video | `draft`, `transactions`, `prospect_rankings`, `top_prospects`, `film_room_search` |

## API Reference

::: polars_baseball.mlb.MlbClient
