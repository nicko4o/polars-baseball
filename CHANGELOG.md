# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.3.0] - 2027-01-03

### Added

- Added `client.savant.bat_tracking_summary(year, player_type="batter", min_swings="q")` to fetch Baseball Savant's primary Bat Tracking summary leaderboard (`/leaderboard/bat-tracking`), including `hard_swing_rate`, `blast_per_swing`, `blast_per_bat_contact`, `squared_up_per_swing`, `squared_up_per_bat_contact`, `swing_length`, and `swords` (#221).

### Fixed

- Fixed `client.savant.composite_percentile_ranks()` and `client.savant.player_percentile_profile()` populating batter `squared_up_rate_raw` / `squared_up_rate` from `ideal_attack_angle_rate` instead of `squared_up_per_swing` from the Bat Tracking summary leaderboard.

## [1.2.1] - 2027-01-02

### Fixed

- Fixed `client.savant.pitch_tempo(year, min_pitches=...)` returning the latest-season snapshot for every historical year and ignoring `min_pitches` by sending Baseball Savant's expected `season_start`, `season_end`, and `n` query parameters (#217).
- Fixed cross-season schema drift (`Null` / `Int64` / `Float64`) in FanGraphs leaderboard endpoints (`team_batting`, `team_pitching`, `batting`, `pitching`, and `fielding`) that broke multi-year Parquet scans with `SchemaError` (#218). String columns stay `String`, identifier/season/age columns stay `Int64`, and all other numeric or all-null columns are normalized to `Float64` (including when reading previously cached Parquet files). If downstream code strictly requires `Int64` for counting stats (such as `G`, `PA`, or `HR`), cast them explicitly.

## [1.2.0] - 2027-01-01

### Added

- Added nullable `isDrafted` and `isPass` boolean columns to `client.mlb.draft()`.

### Fixed

- Fixed `client.mlb.draft()`, `client.mlb.pitch_arsenal()`, and `client.mlb.transactions()` aborting the entire response when a single historical record omits non-identity fields (for example, the 2011 MLB Draft round 24 pick 724 lacking a `person` object). Incomplete rows are now preserved with `null` values for missing non-identity fields instead of raising `UpstreamParseError`.

## [1.1.0] - 2026-12-28

### Added

- Added `client.fangraphs.contracts(team=None, season=None)` to fetch multi-year MLB player contract summaries from FanGraphs RosterResource (including guaranteed, arbitration, pre-arbitration, non-40-man, and future extension deals, with `aav`, `cbt_hit`, `season_salary`, `has_ntc`, option flags, and `payroll_note`).
- Added `client.fangraphs.contract_years(team=None, season=None)` to fetch year-by-year salary, prorated signing bonus, CBT hit, option buyout, and arbitration projection breakdowns from the requested payroll sheet.
- Added `client.fangraphs.team_payroll(team=None, season=None, all_years=False)` to fetch team-level payroll and estimated CBT luxury tax totals (supporting both single-team and concurrent league-wide queries).

## [1.0.0] - 2026-12-23

### Added

- Exported `HttpClient`, `CacheAdapter`, `FileCacheAdapter`, `NullCacheAdapter`, and `BRefSplits` directly from the `polars_baseball` root package.
- Added inline HTTP configuration parameters (`timeout`, `max_retries`, `bref_requests_per_minute`, `extra_headers`) to `BaseballClient()`, `BaseballClient.with_file_cache()`, and `BaseballClient.with_null_cache()`, failing fast with `InvalidParameterError` on conflicting constructor options.
- Added PEP 561 `py.typed` marker so downstream type checkers recognize `polars-baseball` type annotations automatically.

### Changed

- **[Breaking]** Renamed `client.fangraphs.fg_data()` to `client.fangraphs.leaderboard()` and `client.lahman.download_lahman()` to `client.lahman.download()`.
- **[Breaking]** Unified `client.bref.game_logs()` and `client.bref.splits()` to accept `stat_type: Literal["batting", "pitching"] = "batting"` (replacing `log_type` and `pitching: bool`), and changed `client.bref.splits()` to return a structured `BRefSplits(main, player_info, by_level)` `NamedTuple`.
- `HttpClient` constructor parameter validation now raises `InvalidParameterError` (a subclass of `ValueError` and `ClientError`).

### Removed

- **[Breaking]** Removed the unused `[plot]` optional dependency extra (`hvplot`, `altair`); install plotting libraries directly if needed.

## [0.31.3] - 2026-12-19

### Changed

- Improved Statcast data ingestion throughput and reduced peak memory usage by streaming CSV responses as raw bytes, pushing schema overrides directly into Polars CSV parsing, and skipping redundant schema casts during `client.savant.sync_statcast()`.
- Parallelized multi-year queries in `client.savant.batter()` / `client.savant.pitcher()` and concurrent 25,000-row cap bisection in `client.savant.statcast()`, while respecting `concurrency_limit` and `parallel=False`.
- Accelerated Baseball Reference HTML table parsing (~2.8x faster) and Chadwick Register loading by reusing parsed DOM trees and reading CSV headers directly.
- Enabled concurrent file-cache writes across distinct keys and offloaded large response parsing and `client.lookup.player_name_suggestions()` to worker threads to avoid blocking the asyncio event loop.

## [0.31.2] - 2026-12-18

### Changed

- Reduced peak memory usage (~75% lower Peak RSS) when loading `client.lookup.chadwick_register()` and `client.lookup.playerid_lookup()` by projecting only required columns and filtering MLB records per archive shard before concatenation.

### Fixed

- Fixed `client.savant.statcast()` and `client.savant.sync_statcast()` silently truncating chunks at Baseball Savant's 25,000-row per-request limit by lowering the default chunk window from 7 days to 5 days and automatically bisecting any chunk that reaches 25,000 rows (users with existing local Statcast partitions can rebuild them with `sync_statcast(..., force_update=True)`).

## [0.31.1] - 2026-12-07

### Fixed

- Fixed `client.lookup.chadwick_register()` (and `playerid_lookup()`) reading only the first `people-*.csv` shard from `chadwick-register.zip` instead of concatenating all matching shards.
- Fixed `client.savant.pitcher_active_spin()` returning an empty DataFrame instead of falling back to `"observed"` when `"spin-based"` returns a header-only 0-row CSV (2017–2025).
- Fixed `client.savant.bat_tracking()` (and `pitcher_bat_tracking()`) returning 0 rows for 2023–2025 by including `seasonStart` and `seasonEnd` query parameters.
- Fixed `client.fangraphs.season_schedule()` failing with `InvalidSchemaError` when historical seasons return empty strings `""` for integer columns such as `home_score`, `win_team_id`, and `opp_runs`.

## [0.31.0] - 2026-12-03

### Added

- Added `client.mlb.game_context()` to retrieve single-row game-level weather, game info (`attendance`, `firstPitch`, `gameDurationMinutes`), and home/base umpire metadata.

## [0.30.0] - 2026-11-19

### Added

- Exported all public exception classes (`PolarsBaseballError`, `ClientError`, `ServerError`, `InvalidParameterError`, `PolarsBaseballHttpError`, `PolarsBaseballHttpClientError`, `PolarsBaseballHttpServerError`, `PolarsBaseballTransportError`, `UpstreamParseError`, `UpstreamStructureChangedError`, `UpstreamDataCorruptedError`, `UpstreamUnavailableError`, `InvalidSchemaError`, `CacheClearError`) directly from the `polars_baseball` root package.
- Added `github_token` forwarding to `BaseballClient.with_file_cache()` and `BaseballClient.with_null_cache()`.

### Changed

- **[Breaking]** Fixed exception hierarchy so `PolarsBaseballHttpClientError` (4xx) no longer inherits from `ServerError` (5xx); `PolarsBaseballHttpError` now inherits directly from `PolarsBaseballError`.

### Fixed

- Eliminated implicit disk I/O during `BaseballClient()` construction by deferring cache directory creation until the first cache write.
- Enforced Baseball Reference rate limiting across HTTP retry attempts and offloaded Parquet reads during `client.savant.sync_statcast()` and compiled dataset loading to worker threads.

### Security

- Scoped Cloudflare `Cookie` headers (`CF_COOKIE`, `CF_CLEARANCE`, and `extra_headers["Cookie"]`) strictly to Cloudflare-protected origins (Baseball Reference and FanGraphs) to prevent cross-origin cookie leakage to MLB, Savant, and GitHub endpoints.
- Added strict parameter validation for `client.mlb.prospect_rankings(list_type=...)` and `client.bref.splits()` / `client.bref.game_logs(player_id=...)`, and switched Baseball Reference queries to URL-encoded parameters.
- Hardened parsers and archive readers against oversized HTML `colspan` values, XPath injection, polynomial ReDoS in MLB Pipeline scouting grade parsing, Film Room DSL backslash escaping, and oversized ZIP member decompression.
- Raised minimum runtime dependency floor to `lxml>=4.9.1`.

## [0.29.1] - 2026-11-13

### Fixed

- Hardened `client.savant.sync_statcast()` and `scan_statcast()` incremental synchronization to prevent partition overwrite on read failure, align date calculations to US Eastern Time, introduce a 2-day lookback overlap window replacing only covered dates while preserving null-date rows, and automatically catch up and self-heal incomplete historical seasons (including updated `2026-10-28` season end date).
- Added unconditional `tzdata` dependency and fixed `UTC-5` fallback so baseball date utilities never fail with `ZoneInfoNotFoundError` on Windows or minimal container environments.
- Corrected `concurrency_limit` and single-day date resolution descriptions in `client.savant.statcast()` and `sync_statcast()` docstrings.

## [0.29.0] - 2026-11-12

### Added

- Added `force_update` and `max_age` parameters to `client.savant.scan_statcast()` for explicit cache invalidation and freshness controls.
- Added automatic incremental updates for in-season Statcast datasets during `client.savant.sync_statcast()` and `scan_statcast()`, avoiding redundant full-season re-downloads.
- Added support for HTTP 429 `Retry-After` header parsing and Full Jitter backoff during automatic HTTP retries.

### Changed

- Enhanced input validation in `client.savant.single_game()` to ensure `game_pk` is a positive integer before query construction.

### Removed

- **[Breaking]** Removed transitional `BaseballContext` alias from `polars_baseball.client`; use `BaseballClient`.

## [0.28.1] - 2026-11-11

### Fixed

- Hardened MLB Stats API parsers against malformed payloads and missing nested objects, preventing `AttributeError` and type conversion failures during boxscore, schedule, draft, and transaction parsing (#168).

## [0.28.0] - 2026-10-27

### Added

- Added `client.fangraphs.season_schedule()` to retrieve team season game-by-game schedules, boxscore scores, starting pitchers, and win probabilities (`team_win_prob` and `home_win_prob`). Supports team abbreviations (e.g. `'NYY'`), full slugs (e.g. `'yankees'`), and FanGraphs team IDs (1-30).

## [0.27.0] - 2026-10-24

### Removed

- **[Breaking]** Eradicated redundant stuttering method aliases across client namespaces (e.g., `client.mlb.mlb_schedule()`, `client.savant.statcast_batter()`, `client.bref.bref_game_logs()`); use canonical method names (`client.mlb.schedule()`, `client.savant.batter()`, `client.bref.game_logs()`).
- **[Breaking]** Removed deprecated module-level `__getattr__` migration tombstones from provider modules (`polars_baseball.mlb`, `polars_baseball.savant`, etc.); unexported attribute lookups now raise standard `AttributeError`.

### Fixed

- Resolved `RuntimeError` when reusing a single `BaseballClient` across multiple `asyncio` event loops.

## [0.26.0] - 2026-10-14

### Changed

- **[Breaking]** Pure Client Architecture: Transitioned to `BaseballClient` as the primary client instance. All data-fetching APIs must now be invoked through `BaseballClient` subclients (`client.savant.*`, `client.mlb.*`, `client.bref.*`, `client.fangraphs.*`, `client.retrosheet.*`, `client.lahman.*`, `client.lookup.*`). Top-level convenience facades on provider modules (`pb.savant.*`, `pb.mlb.*`, etc.) have been completely removed.
- **[Breaking]** Removed global singleton context pattern (`BaseballContext.default()`, `reset_default()`, `cleanup()`) in favor of instance-managed caching and HTTP sessions. `BaseballContext` is retained as an alias for `BaseballClient`.
- **[Breaking]** Unified API return types: all live network data queries consistently return eager `polars.DataFrame`.

## [0.25.0] - 2026-10-10

### Added

- `pb.lookup` namespace containing player and entity resolution endpoints (`playerid_lookup`, `playerid_reverse_lookup`, `chadwick_register`, etc.).
- `BaseballClient` class for explicit transport session and isolated cache management (`BaseballContext` is retained as an alias).
- `pb.bref.game_logs()` retrieves single-season game-by-game statistics from Baseball Reference.
- `pb.bref.splits()` retrieves platoon and situational splits from Baseball Reference.

### Changed

- **[Breaking]** Purified package root namespace: data-fetching functions must now be accessed through their respective provider namespaces (`pb.savant.*`, `pb.fangraphs.*`, `pb.bref.*`, `pb.mlb.*`, `pb.lahman.*`, `pb.retrosheet.*`, `pb.lookup.*`). Deprecated flat exports at package root (`pb.statcast`, `pb.schedule`, etc.) have been removed.
- **[Breaking]** Statcast pitch-level queries (`pb.savant.statcast`, `pb.savant.batter`, `pb.savant.pitcher`, `pb.savant.single_game`) and Retrosheet events (`pb.retrosheet.events`) now return `polars.LazyFrame` instead of eager `polars.DataFrame`. Call `.collect()` to trigger evaluation.
- **[Breaking]** Removed `FanGraphsRequest` DTO class; custom FanGraphs leaderboard queries now pass parameters directly to `pb.fangraphs.fg_data()`.
- Unified HTTP transport engine on `curl_cffi` across all endpoints with consistent browser impersonation and Cloudflare Turnstile detection.

## [0.24.0] - 2026-10-05

### Added

- `pb.savant.composite_percentile_ranks()` combines full-league Statcast percentile rankings with raw underlying metric values across expected statistics, exit velocity / barrels, pitch arsenals, bat tracking, and sprint speed into a unified wide DataFrame (#149).
- `pb.savant.player_percentile_profile()` generates a normalized long-form percentile card `[metric, label, percentile, raw_value, unit]` for a single player, supporting automatic fallback from batter to pitcher profile when `player_type=None` (#149).

## [0.23.0] - 2026-10-03

### Added

- `pb.mlb.transactions()` now supports filtering by `team_id` and `player_id`, allowing queries without requiring a date parameter (#146).
- `pb.mlb.transactions()` DataFrame schema now includes `effectiveDate` and `resolutionDate` columns (#146).

## [0.22.1] - 2026-10-03

### Changed

- Enhanced cache adapter concurrency by scoping lock synchronization to active event loops, eliminating potential race conditions across distinct event loops (#144).
- Hardened Retrosheet, Baseball Reference, and Savant data retrieval pipelines with unified error translation and direct schema-backed parsing (#144).

## [0.22.0] - 2026-09-30

### Added

- `pb.fg_data()` and all `pb.fangraphs.*` convenience endpoints (`batting`, `pitching`, `fielding`, `team_batting`, `team_pitching`, `team_fielding`, `team_starters`, `team_relievers`) now accept keyword-only `force_update: bool = False` and `cache_max_age: timedelta | None = None` parameters (#139).

### Changed

- `pb.savant.park_factors()` (and `savant_park_factors()`) now accepts a keyword-only `concurrency_limit: int = 3` parameter. Multi-year requests, along with `pb.retrosheet.events()` and `pb.retrosheet.rosters()`, now lazily admit worker tasks and eagerly cancel in-flight requests on the first unhandled error (fail-fast) (#140).

### Fixed

- Prevent FanGraphs leaderboard queries from caching indefinitely for ongoing seasons. Current and future season queries now default to a 24-hour cache TTL (`timedelta(days=1)`), while historical seasons remain permanently cached (#139).

## [0.21.4] - 2026-09-09

### Changed

- Default cache directory now adheres to the XDG Base Directory Specification (`$XDG_CACHE_HOME/polars_baseball` or `~/.cache/polars_baseball` on Linux/macOS, `%LOCALAPPDATA%/polars_baseball` on Windows) instead of writing to `~/.polars_baseball`. `POLARS_BASEBALL_CACHE_DIR` continues to take precedence (#136).

## [0.21.3] - 2026-09-07

### Added

- `pb.savant.gamefeed_exit_velocity_many()` and `pb.savant.gamefeed_pitch_data_many()` now accept a keyword-only `concurrency_limit: int = 5` parameter to configure maximum concurrent game fetches.

### Fixed

- Fix unbounded parallel request fan-out in `pb.savant.gamefeed_exit_velocity_many()` and `pb.savant.gamefeed_pitch_data_many()` by bounding concurrent requests to `concurrency_limit`, preventing socket exhaustion and remote rate-limiting (HTTP 429) when fetching large batches of games (#131).
- Fix eager coroutine scheduling in `pb.statcast()` parallel mode by bounding admitted tasks and lazily dispatching date chunks up to `concurrency_limit`, reducing memory footprint and event loop contention across wide date ranges (#132).

## [0.21.2] - 2026-09-03

### Added

- `pb.standings()` now accepts a keyword-only `force_update: bool = False` parameter. Pass `True` to bypass the file cache and re-fetch fresh standings from the MLB Stats API — useful when calling across multiple seasons in long-running processes.

### Fixed

- Fix FanGraphs leaderboards (`pb.fg_data()`, `pb.fangraphs.*`) raising `UpstreamStructureChangedError` when queries match zero players; now safely returns an empty DataFrame.
- Fix `pb.mlb.schedule()` and `pb.mlb.game_boxscore()` returning schema-less DataFrames when no records are found; now consistently preserves typed empty schemas.
- Fix Statcast multi-query schema alignment for unrecognized columns with mixed string and numeric values to safely fall back to `pl.String`, preventing silent data loss.
- `pb.mlb.game_boxscore_stats()` now includes seven previously missing per-pitcher columns: `pitching_wins`, `pitching_losses`, `pitching_saves`, `pitching_holds`, `pitching_blownSaves`, `pitching_inheritedRunners`, and `pitching_inheritedRunnersScored`. These columns were returned by the MLB Stats API but were not propagated to the output DataFrame.

## [0.21.1] - 2026-08-24

### Fixed
- Fix `pb.mlb.game_highlights()` (and `mlb_game_highlights()`) producing `null` in `playId` column by reading `guid` from upstream highlight items (#125).
- Fix `pb.mlb.game_feed_live()` (and `mlb_game_feed_live()`) producing `null` in `playId` column by reading `playId` from individual pitch events.

## [0.21.0] - 2026-08-23

### Added
- Add `play_id`, `inning`, `half_inning`, `batter_id`, `pitcher_id`, `description`, and `des` columns to `pb.savant.gamefeed_exit_velocity()` (and `savant_gamefeed_exit_velocity()`) output DataFrame for play-level identification and context matching.
- Add `description` column to `pb.mlb.game_highlights()` (and `mlb_game_highlights()`) output DataFrame for detailed highlight context and scenario descriptions.

## [0.20.2] - 2026-08-18

### Added
- `reset_lookup_table()` to discard the in-memory player lookup table, forcing the next player lookup to reload it from upstream.

### Fixed
- Raise `UpstreamDataCorruptedError` instead of uncaught `zipfile.BadZipFile` when validating corrupted ZIP archives in compiled datasets (such as Lahman database and Chadwick register).

## [0.20.1] - 2026-08-18

### Fixed
- Fix BRef HTML table parsing when table contains multi-tier `<thead>` headers or subheader rows.

## [0.20.0] - 2026-08-17

### Added
- `sync_statcast()` (and `pb.savant.sync_statcast()`) to scrape and persist full-season Statcast pitch data as Hive-partitioned Parquet files in the local compiled dataset (`{cache_dir}/compiled-datasets/statcast/year={year}/statcast.parquet`), with atomic writes and optional `force_update`.
- `scan_statcast()` (and `pb.savant.scan_statcast()`) to lazily scan the local Statcast compiled dataset as a `polars.LazyFrame`, with predicate and projection pushdown, `auto_download` for missing seasons, and cross-year schema normalization.

## [0.19.1] - 2026-08-14

### Added
- Add `best_mp4_url` column to `pb.mlb.game_highlights()` output DataFrame as an alias of `url` for cross-API naming consistency with `film_room_search`.

### Fixed
- Fix `pb.mlb.film_room_search()` returning empty DataFrame when `limit > 20` by aligning pagination chunk size with upstream constraints and handling empty page early termination.
- Fix `pb.mlb.film_room_search()` producing missing MP4 video URLs by generating fallback MLB Cuts CDN URLs from media playback IDs.
- Allow `pb.mlb.film_room_search()` `date_range` parameter to accept Python `datetime.date`, `datetime.datetime` objects, and ISO 8601 timestamp strings in addition to `YYYY-MM-DD` strings.

## [0.19.0] - 2026-08-14

### Added
- `mlb_film_room_search()` (and `pb.mlb.film_room_search()`) to search MLB Film Room video clips across players, teams, seasons, date ranges, pitch types, hit results, exit velocity, and hit distance, returning a flattened `polars.DataFrame` with high-bitrate MP4 URLs and HLS streams.

## [0.18.0] - 2026-08-11

### Added
- `mlb_game_highlights()` (and `pb.mlb.game_highlights()`) to fetch single-game video highlight metadata and MP4 playback URLs from the MLB Stats API as a `polars.DataFrame`.

## [0.17.0] - 2026-08-11

### Added
- `pb.savant.park_factors()` to fetch Statcast Park Factors from Baseball Savant with support for single years, multi-year lists, year range tuples `(start_year, end_year)`, and venue filtering.
- Register `SavantEmbeddedJSONStrategy` into the global Savant leaderboard parsing chain, enabling extraction of embedded `var data = [...]` payloads across all Savant leaderboard endpoints.
- `HttpClient` and `BaseballContext` automatically detect and pass `CF_COOKIE`, `CF_CLEARANCE`, and `USER_AGENT` environment variables in HTTP request headers for Cloudflare-protected providers (FanGraphs, BRef).

## [0.16.1] - 2026-08-04

### Fixed
- Importing `polars_baseball` no longer creates the default cache directory. The directory is initialized only when a cached request is made.
- Concurrent cache reads, writes, and clearing are synchronized to prevent cache entries from reappearing after a clear operation.
- Savant leaderboard responses with malformed HTML now raise an upstream structure error instead of silently returning an empty table.

## [0.16.0] - 2026-08-03

### Removed
- **Breaking**: Remove the deprecated batter-specific Savant leaderboard functions (`pb.savant.batter_exitvelo_barrels`, `pb.savant.batter_expected_stats`, `pb.savant.batter_pitch_arsenal`, `pb.savant.batter_bat_tracking`, `pb.savant.batter_run_value`). Use the unified `player_type` APIs (`pb.savant.exitvelo_barrels`, etc.) instead.
- **Breaking**: Remove the deprecated camelCase minimum-threshold parameters on Savant leaderboard functions (`minBBE`, `minPA`, `minSwings`, `minP`, `min_count`). Use the snake_case forms instead.

## [0.15.0] - 2026-08-03

### Deprecated
- The legacy batter-specific Savant leaderboard functions (`pb.savant.batter_exitvelo_barrels`, `pb.savant.batter_expected_stats`, `pb.savant.batter_pitch_arsenal`, `pb.savant.batter_bat_tracking`, `pb.savant.batter_run_value`) and the camelCase minimum-threshold parameters (`minBBE`, `minPA`, `minSwings`, `minP`, `min_count`) are scheduled for removal in `v0.16.0`. Deprecation warnings now state the removal version. Migrate to the unified `player_type` APIs and snake_case parameters before then.

## [0.14.0] - 2026-08-03

### Added
- Accept `datetime.date` objects (in addition to `YYYY-MM-DD` strings) for date parameters on `pb.statcast`, `pb.statcast_batter`, `pb.statcast_pitcher`, `pb.mlb.schedule`, `pb.mlb.player_stats`, and `pb.mlb.transactions`.
- Export `Position`, `FangraphsStatsCategory`, `FangraphsMonth`, `FangraphsLeague`, `FangraphsPositions`, and `FangraphsStatColumn` from the package root (`pb.*`) for typed parameter discovery.
- Emit a `UserWarning` pointing to `pb.player_name_suggestions` when `pb.playerid_lookup` finds no matching player.
- Export `MlbStatsGroup` and `MlbRosterType` enums from the package root (`pb.*`) for typed parameter discovery.

### Changed
- `pb.savant.*` leaderboard functions accept snake_case thresholds (`min_bbe`, `min_pa`, `min_swings`, `min_pitches`) instead of camelCase; `pb.mlb.player_stats`, `pb.mlb.team_stats`, and `pb.mlb.stat_leaders` accept `MlbStatsGroup`; `pb.mlb.roster` accepts `MlbRosterType`.
- `pb.mlb.schedule` rejects a combination of `season` and `date`; `pb.mlb.transactions` rejects combining `date` with `start_date`/`end_date`. Pass only one filter at a time.
- `pb.player_name_suggestions` now ignores unrelated names instead of returning arbitrary rows for garbage input.

### Deprecated
- Legacy batter-specific Savant leaderboard functions (`pb.savant.batter_exitvelo_barrels`, `pb.savant.batter_expected_stats`, `pb.savant.batter_pitch_arsenal`, `pb.savant.batter_bat_tracking`, `pb.savant.batter_run_value`). Use the unified `player_type` APIs (`pb.savant.exitvelo_barrels`, etc.) instead.
- CamelCase minimum-threshold parameters on Savant leaderboard functions (`minBBE`, `minPA`, `minSwings`, `minP`, `min_count`). Use the snake_case forms instead.

### Fixed
- Fix broken code examples in the error-handling guide, Retrosheet reference, and player-lookup reference that referenced removed or renamed parameters.

## [0.13.1] - 2026-07-29

### Fixed
- Fix client-side filtering behavior for `pb.fangraphs.*` endpoints so passed `filters` (e.g., `filters=[("HR", ">", 30)]`) correctly filter rows on the returned DataFrame.
- Fix Polars schema inference errors across MLB Stats API endpoints by passing `infer_schema_length=None` for sparse optional response fields.




## [0.13.0] - 2026-07-28

### Added
- Add `FanGraphsFilter` / `FanGraphsFilterOp` typed filter API and tuple shorthand (`filters=[("HR", ">", 40)]`) for stat-level leaderboard filtering on FanGraphs.
- Add `filters`, `on_active_roster`, `minimum_age`, `maximum_age`, `players` parameters to all `pb.fangraphs.*` convenience functions.
- `FanGraphsRequest` factory methods now use explicit parameter signatures instead of `Unpack[TypedDict]` — IDE autocomplete now works.

## [0.12.0] - 2026-07-28

### Removed
- **Breaking**: Remove flat provider dataset exports (`batting`, `pitching`, `fielding`, `events`, `bwar_bat`, `bwar_pitch`, etc.) from root package namespace (`polars_baseball.__all__`). Use explicit provider namespaces instead (`pb.lahman.*`, `pb.retrosheet.*`, `pb.bref.*`).
- **Breaking**: Remove deprecated `start_dt` and `end_dt` parameter aliases from `statcast()`, `statcast_batter()`, and `statcast_pitcher()`. Use `start_date` and `end_date` instead.
- **Breaking**: Remove deprecated `return_all` parameter from `bwar_bat()` and `bwar_pitch()`. Use `all_columns` instead.
- **Breaking**: Remove deprecated `type` parameter alias from `retrosheet.events()`. Use `game_type` instead.
- **Breaking**: Remove deprecated `fuzzy` parameter from `playerid_lookup()` and `PlayerLookupService.search()`. Use `player_name_suggestions()` for fuzzy name matching.

## [0.11.0] - 2026-07-28

### Added
- Add `polars_baseball.lahman`, `polars_baseball.retrosheet`, and `polars_baseball.bref` provider namespace modules to unify provider-based API routing across all data sources (`pb.savant`, `pb.mlb`, `pb.fangraphs`, `pb.lahman`, `pb.retrosheet`, `pb.bref`).

## [0.10.0] - 2026-07-27

### Added
- Add `position` and `stat_columns` parameters to `pb.fangraphs.team_batting()`, `team_pitching()`, `team_fielding()`, `team_starters()`, and `team_relievers()`.

## [0.9.0] - 2026-07-27

### Added
- Add `pb.fangraphs.team_starters()` and `pb.fangraphs.team_relievers()` convenience wrappers for team-level starter and reliever pitching splits.
- Add Output DataFrame Schema tables across provider reference docs with links to internal schema modules.
- Add Error Handling & Production Resilience guide (`docs/guides/error_handling.md`).

## [0.8.1] - 2026-07-24

### Fixed
- Remove unused `pyarrow` dependency from `pyproject.toml`.

## [0.8.0] - 2026-07-23

### Added
- Add `context` parameter to `playerid_lookup`, `player_name_suggestions`, `player_search_list`, and `playerid_reverse_lookup` for lifecycle control.
- Add `all_columns` parameter to `bwar_bat` and `bwar_pitch` (replaces deprecated `return_all`).

### Changed
- **Breaking**: Rename `events(type=)` parameter to `events(game_type=)`. The `type` keyword still works with a deprecation warning.
- **Breaking**: Remove internal infrastructure classes from `polars_baseball.__all__` (`HttpClient`, `CacheAdapter`, `FileCacheAdapter`, `NullCacheAdapter`). `FanGraphsRequest` and `fg_data` remain exposed at top-level.
- **Breaking**: `bwar_bat` and `bwar_pitch` `return_all` parameter renamed to `all_columns`. The old name emits a deprecation warning.
- Unify Statcast date parameters: `start_date`/`end_date` are the canonical names. `start_dt`/`end_dt` now emit deprecation warnings.
- Update documentation examples to import `FanGraphsRequest`/`fg_data` from `polars_baseball.apis.fangraphs`.

## [0.7.6] - 2026-07-23

### Added
- Add `notebooks/` directory with interactive Jupyter demos for Statcast, FanGraphs, and MLB Stats API workflows.

### Changed
- Update all documentation examples and CLI defaults from 2024 to 2026 season.
- Add player ID lookup guidance in Statcast and MLB API reference docs.

### Fixed
- Fix Statcast API `ReadTimeout` for large queries by increasing default timeout from 30s to 60s.
- Fix broken API calls and column names in `mlb_schedule_demo.ipynb` — schedule/roster/standings schemas use camelCase, not snake_case.
- Fix `BaseballContext.__aexit__` swallowing critical system exceptions (`KeyboardInterrupt`, `SystemExit`) during context manager cleanup.
- Fix `playerid_reverse_lookup` to accept string-formatted player IDs for `MLBAM` and `FanGraphs` key types.
- Fix non-UTF-8 character parsing in Retrosheet datasets by adding fallback to Latin-1 decoding.
- Fix string parsing for missing and NaN values in Savant gamefeed data.

## [0.7.5] - 2026-07-22

### Fixed
- Prevent silent swallowing of critical system exceptions (e.g. `MemoryError`) during cache reads and schema validation.
- Harden error boundary handling during data parsing to ensure unexpected exceptions fail fast instead of resulting in corrupt state.

## [0.7.4] - 2026-07-21

### Fixed
- Fix potential deadlock in `SharedExclusiveLock` caused by signal interruptions during asynchronous lock waiting.
- Fix table rendering and data extraction in `BRefCSVExportStrategy` when processing tables with nested `<th>` tags or escaped commas.
- Optimize hot cache retrieval performance by bypassing lock contention on pre-cached responses.
- Update internal dependencies (`pillow`, `pytest`) to remediate known security vulnerabilities.
- Fix version synchronization between `pyproject.toml` and `polars_baseball.__version__`.

### Changed
- Update PyPI maturity classifier to `Beta` (`Development Status :: 4 - Beta`).

## [0.7.3] - 2026-07-20

### Fixed
- Gracefully handle read-only filesystems or permission errors in `FileCacheAdapter` by failing safe to a disabled cache state without raising unhandled `OSError` exceptions.

## [0.7.2] - 2026-07-20

### Added
- Expose `team_ids` helper in root public API (`polars_baseball.team_ids`).
- Add comprehensive `benchmarks` suite and CLI runner for historical baseline tracking.

### Changed
- Standardize full asynchronous context management via `BaseballContext.default()` and `reset_default()`.
- Refactor and standardize docstring formats across all gateway and parser modules.

### Fixed
- Fix HTTP 403 Forbidden errors when fetching FanGraphs endpoints under active browser impersonation.

## [0.7.0] - 2026-07-19

### Added
- Add `UpstreamUnavailableError` exception to distinguish empty upstream data responses from valid empty result sets.
- Add `player_name_suggestions()` public API for fuzzy name matching.
- Add `concurrency_limit` parameter to `statcast()`, `events()`, and `rosters()`.
- Add configurable options for HTTP client timeouts, retries, and rate limits.

### Changed
- **Default cache changed to NullCacheAdapter**: `GlobalCache` no longer implicitly creates cache files on import. Explicit configuration via `configure_cache()` or `BaseballContext(cache=...)` is required.
- Deprecate fuzzy matching in `playerid_lookup()`; use `player_name_suggestions()` instead.
- Deprecate legacy `default_context()`; prefer `async with BaseballContext() as ctx:`.

### Fixed
- Fix race conditions during initial player lookup initialization.
- Retain accented characters in original player names during lookup operations.
- Support string-based player IDs in reverse lookup functions.

## [0.6.0] - 2026-07-17

### Changed
- Refactor core providers into dedicated gateways (`BRefGateway`, `SavantGateway`) with central HTTP routing policy.
- **BREAKING CHANGE**: Refactor internal caching decorator (`@cached`) to use explicit `CacheCallArgs` typing.

## [0.5.0] - 2026-07-16

### Changed
- **BREAKING CHANGE**: Remove legacy FanGraphs root aliases (`fg_batting`, `fg_pitching`, etc.). Use `polars_baseball.fangraphs.*` instead.

## [0.4.0] - 2026-07-16

### Changed
- **BREAKING CHANGE**: Remove provider-prefixed root aliases for MLB Stats API and Savant APIs. Use `polars_baseball.mlb.*` and `polars_baseball.savant.*` instead.

## [0.3.0] - 2026-07-15

### Added
- Add sub-namespace modules `polars_baseball.fangraphs`, `polars_baseball.savant`, and `polars_baseball.mlb`.
- Add `start_date` and `end_date` aliases for Statcast functions.

## [0.2.0] - 2026-07-15

### Added
- Expose BRef (`bwar_bat`, `bwar_pitch`), Lahman database tables, and Retrosheet datasets directly from root package.

### Changed
- **BREAKING CHANGE**: Change `standings()` return type from `list[polars.DataFrame]` to a single unified `polars.DataFrame`.
- **BREAKING CHANGE**: Change `retrosheet.events()` return type to a single unified `polars.DataFrame`.

## [0.1.1] - 2026-07-15

### Fixed
- Fix `SchemaError` crash when fetching Statcast data across dates with inconsistent columns.
- Ensure Statcast tracking metrics (`bat_speed`, `swing_length`) parse cleanly as `Float64`.

## [0.1.0] - 2026-07-14

### Added
- Initial Release: Asynchronous baseball data library for Python built on Polars.
