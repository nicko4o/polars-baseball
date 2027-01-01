from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import timedelta
from typing import TYPE_CHECKING

import polars as pl

from polars_baseball._config import FG_PAYROLL_URL_TEMPLATE, FG_SEASON_SCHEDULE_URL
from polars_baseball.gateways.base import BaseGateway, _run_parser
from polars_baseball.parsers.fangraphs import (
    FangraphsHTMLParser,
    normalize_fangraphs_leaderboard_schema,
    parse_fangraphs_contract_years,
    parse_fangraphs_contracts,
    parse_fangraphs_season_schedule,
    parse_fangraphs_team_payroll,
)

if TYPE_CHECKING:
    from polars_baseball.client import BaseballClient


class FanGraphsGateway(BaseGateway):
    """Fetch, cache, and parse FanGraphs leaderboard and RosterResource responses."""

    def __init__(self, client: BaseballClient, *, parser: FangraphsHTMLParser | None = None) -> None:
        super().__init__(client)
        self._parser = parser or FangraphsHTMLParser()

    async def get_leaderboard(
        self,
        url: str,
        params: Mapping[str, object],
        *,
        use_cache: bool = True,
        max_age: timedelta | None = None,
        force_update: bool = False,
        parser: FangraphsHTMLParser | None = None,
    ) -> pl.DataFrame:
        active_parser = parser or self._parser
        df = await self._fetch_cached_df(
            url,
            params,
            parser=active_parser.parse,
            use_cache=use_cache,
            max_age=max_age,
            force_update=force_update,
            error_msg="FanGraphs returned empty response.",
        )
        # Re-normalize after cache lookup so legacy unnormalized Parquet caches align automatically.
        return normalize_fangraphs_leaderboard_schema(df)

    async def get_season_schedule(
        self,
        season: int,
        team_id: int,
        *,
        use_cache: bool = True,
        max_age: timedelta | None = None,
        force_update: bool = False,
    ) -> pl.DataFrame:
        params = {"season": str(season), "teamid": str(team_id)}
        return await self._fetch_cached_df(
            FG_SEASON_SCHEDULE_URL,
            params,
            parser=parse_fangraphs_season_schedule,
            use_cache=use_cache,
            max_age=max_age,
            force_update=force_update,
            error_msg=f"FanGraphs schedule returned empty response for season={season}, team_id={team_id}.",
        )

    async def _fetch_and_parse_payroll(
        self,
        team_slug: str,
        season: int,
        parser: Callable[[str], pl.DataFrame],
        *,
        max_age: timedelta | None = None,
        force_update: bool = False,
    ) -> pl.DataFrame:
        url = FG_PAYROLL_URL_TEMPLATE.format(team_slug=team_slug)
        params = {"season": str(season)}
        raw = await self._fetch_cached_raw(
            url,
            params,
            max_age=max_age,
            force_update=force_update,
            error_msg=f"FanGraphs payroll returned empty response for team='{team_slug}', season={season}.",
        )
        return await _run_parser(parser, raw)

    async def get_contracts(
        self,
        team_id: int,
        team_slug: str,
        team_abbrev: str,
        season: int,
        *,
        max_age: timedelta | None = None,
        force_update: bool = False,
    ) -> pl.DataFrame:
        return await self._fetch_and_parse_payroll(
            team_slug,
            season,
            lambda raw: parse_fangraphs_contracts(raw, team_id=team_id, team_abbrev=team_abbrev, season=season),
            max_age=max_age,
            force_update=force_update,
        )

    async def get_contract_years(
        self,
        team_id: int,
        team_slug: str,
        team_abbrev: str,
        season: int,
        *,
        max_age: timedelta | None = None,
        force_update: bool = False,
    ) -> pl.DataFrame:
        return await self._fetch_and_parse_payroll(
            team_slug,
            season,
            lambda raw: parse_fangraphs_contract_years(raw, team_id=team_id, team_abbrev=team_abbrev),
            max_age=max_age,
            force_update=force_update,
        )

    async def get_team_payroll(
        self,
        team_id: int,
        team_slug: str,
        team_abbrev: str,
        season: int,
        *,
        all_years: bool = False,
        max_age: timedelta | None = None,
        force_update: bool = False,
    ) -> pl.DataFrame:
        return await self._fetch_and_parse_payroll(
            team_slug,
            season,
            lambda raw: parse_fangraphs_team_payroll(
                raw,
                team_id=team_id,
                team_abbrev=team_abbrev,
                season=season,
                all_years=all_years,
            ),
            max_age=max_age,
            force_update=force_update,
        )
