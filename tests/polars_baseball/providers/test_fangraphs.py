import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import polars as pl
import pytest

from polars_baseball._client import HttpClient
from polars_baseball.client import BaseballClient
from polars_baseball.exceptions import InvalidParameterError
from polars_baseball.fangraphs import (
    FanGraphsFilter,
    FanGraphsFilterOp,
    _serialize_filters,
)
from polars_baseball.gateways.fangraphs import FanGraphsGateway
from polars_baseball.parsers.fangraphs import FangraphsHTMLParser


def _load_mock_fg_schedule() -> str:
    path = Path(__file__).parent.parent / "data" / "fangraphs_schedule_sample.json"
    return path.read_text(encoding="utf-8")


def _make_season_fg_html(rows: list[dict[str, object]], query_params: dict[str, object] | None = None) -> str:
    next_data = {
        "props": {
            "pageProps": {
                "dehydratedState": {
                    "queries": [
                        {
                            "queryKey": [
                                "leaders/major-league/data",
                                query_params if query_params is not None else {},
                            ],
                            "state": {"data": {"data": rows}},
                        }
                    ]
                }
            }
        }
    }
    return (
        f'<html><head><script id="__NEXT_DATA__" type="application/json">'
        f"{json.dumps(next_data)}</script></head><body></body></html>"
    )


def _make_mock_fg_html() -> str:
    return _make_season_fg_html(
        [
            {
                "Name": '<a href="/playerprofile.aspx?playerid=19755">Mike Trout</a>',
                "Team": "LAA",
                "playerid": 19755,
                "Season": 2019,
                "G": 134,
                "HR": 45,
                "WAR": 8.5,
                "OPS": 1.083,
            },
            {
                "Name": '<a href="/playerprofile.aspx?playerid=15640">Aaron Judge</a>',
                "Team": "NYY",
                "playerid": 15640,
                "Season": 2019,
                "G": 102,
                "HR": 27,
                "WAR": 5.2,
                "OPS": 0.921,
            },
        ],
        query_params={"pos": "all", "stats": "bat", "qual": "y", "season": 2019},
    )


@pytest.mark.asyncio
async def test_leaderboard_with_batting_request() -> None:
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text = AsyncMock(return_value=_make_mock_fg_html())
    client = BaseballClient(http=mock_http)

    df = await client.fangraphs.leaderboard(2019)

    assert isinstance(df, pl.DataFrame)
    assert df.height == 2
    assert df["Name"][0] == "Mike Trout"
    assert df["WAR"][0] == 8.5
    assert df["playerid"][0] == 19755

    mock_http.get_text.assert_called_once()


@pytest.mark.asyncio
async def test_fangraphs_batting_wrapper() -> None:
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text = AsyncMock(return_value=_make_mock_fg_html())
    client = BaseballClient(http=mock_http)

    df = await client.fangraphs.batting(start_season=2019, league="AL", max_results=20)

    assert df.height == 2
    mock_http.get_text.assert_called_once()
    _, kwargs = mock_http.get_text.call_args
    assert kwargs["params"]["lg"] == "al"
    assert kwargs["params"]["pageitems"] == "20"


@pytest.mark.asyncio
async def test_namespace_batting_wrapper() -> None:
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text = AsyncMock(return_value=_make_mock_fg_html())
    client = BaseballClient(http=mock_http)

    df = await client.fangraphs.batting(start_season=2019)

    assert df.height == 2
    mock_http.get_text.assert_called_once()


@pytest.mark.asyncio
async def test_fangraphs_team_starters_wrapper() -> None:
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text = AsyncMock(return_value=_make_mock_fg_html())
    client = BaseballClient(http=mock_http)

    df = await client.fangraphs.team_starters(start_season=2024, team="NYY")

    assert df.height == 2
    mock_http.get_text.assert_called_once()
    _, kwargs = mock_http.get_text.call_args
    assert kwargs["params"]["stats"] == "sta"
    assert kwargs["params"]["team"] == "NYY,ts"


@pytest.mark.asyncio
async def test_fangraphs_team_relievers_wrapper() -> None:
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text = AsyncMock(return_value=_make_mock_fg_html())
    client = BaseballClient(http=mock_http)

    df = await client.fangraphs.team_relievers(start_season=2024, team="LAD")

    assert df.height == 2
    mock_http.get_text.assert_called_once()
    _, kwargs = mock_http.get_text.call_args
    assert kwargs["params"]["stats"] == "rel"
    assert kwargs["params"]["team"] == "LAD,ts"


@pytest.mark.asyncio
async def test_fangraphs_team_wrapper_accepts_position() -> None:
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text = AsyncMock(return_value=_make_mock_fg_html())
    client = BaseballClient(http=mock_http)

    df = await client.fangraphs.team_batting(start_season=2024, position="1B")

    assert df.height == 2
    mock_http.get_text.assert_called_once()
    _, kwargs = mock_http.get_text.call_args
    assert kwargs["params"]["pos"] == "1b"


@pytest.mark.asyncio
async def test_fangraphs_team_wrapper_accepts_stat_columns() -> None:
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text = AsyncMock(return_value=_make_mock_fg_html())
    client = BaseballClient(http=mock_http)

    df = await client.fangraphs.team_pitching(start_season=2024, stat_columns=["ERA", "FIP"])

    assert df.height == 2
    mock_http.get_text.assert_called_once()
    _, kwargs = mock_http.get_text.call_args
    assert kwargs["params"]["pos"] == "all"
    assert kwargs["params"]["type"] is not None


class TestLeaderboardValidation:
    @pytest.mark.asyncio
    async def test_direct_invalid_type_raises_type_error(self) -> None:
        client = BaseballClient()
        with pytest.raises(TypeError, match="league must be a FangraphsLeague"):
            await client.fangraphs.leaderboard(start_season=2019, league=123)  # type: ignore[arg-type]

    @pytest.mark.asyncio
    async def test_invalid_string_raises_value_error(self) -> None:
        client = BaseballClient()
        with pytest.raises(InvalidParameterError, match="Invalid value"):
            await client.fangraphs.leaderboard(start_season=2019, league="INVALID")


class TestFanGraphsFilter:
    def test_filter_op_enum_values(self) -> None:
        assert FanGraphsFilterOp.GT.value == "gt"
        assert FanGraphsFilterOp.LT.value == "lt"
        assert FanGraphsFilterOp.GTE.value == "gte"
        assert FanGraphsFilterOp.LTE.value == "lte"
        assert FanGraphsFilterOp.EQ.value == "eq"
        assert FanGraphsFilterOp.NE.value == "ne"

    def test_filter_creation_with_math_symbols(self) -> None:
        assert FanGraphsFilter(column="HR", operator=">", value=40).operator == "gt"
        assert FanGraphsFilter(column="AVG", operator=">=", value=0.3).operator == "gte"
        assert FanGraphsFilter(column="ERA", operator="<", value=3.0).operator == "lt"
        assert FanGraphsFilter(column="WHIP", operator="<=", value=1.1).operator == "lte"
        assert FanGraphsFilter(column="Team", operator="==", value="NYY").operator == "eq"
        assert FanGraphsFilter(column="Team", operator="=", value="NYY").operator == "eq"
        assert FanGraphsFilter(column="Team", operator="!=", value="BOS").operator == "ne"

    def test_filter_factory_methods(self) -> None:
        assert FanGraphsFilter.gt("HR", 40) == FanGraphsFilter("HR", "gt", 40)
        assert FanGraphsFilter.gte("AVG", 0.3) == FanGraphsFilter("AVG", "gte", 0.3)
        assert FanGraphsFilter.lt("ERA", 3.0) == FanGraphsFilter("ERA", "lt", 3.0)
        assert FanGraphsFilter.lte("WHIP", 1.1) == FanGraphsFilter("WHIP", "lte", 1.1)
        assert FanGraphsFilter.eq("Team", "NYY") == FanGraphsFilter("Team", "eq", "NYY")
        assert FanGraphsFilter.ne("Team", "BOS") == FanGraphsFilter("Team", "ne", "BOS")

    def test_filter_tuple_coercion(self) -> None:
        f = FanGraphsFilter.coerce(("HR", ">", 40))
        assert f.column == "HR"
        assert f.operator == "gt"
        assert f.value == 40

    def test_filter_coerce_invalid_type_raises_error(self) -> None:
        with pytest.raises(TypeError, match="Expected FanGraphsFilter or 3-tuple"):
            FanGraphsFilter.coerce("invalid")  # type: ignore[arg-type]

    def test_invalid_operator_raises_error(self) -> None:
        with pytest.raises(InvalidParameterError, match="Invalid operator 'invalid'"):
            FanGraphsFilter(column="HR", operator="invalid", value=40)


class TestSerializeFilters:
    def test_single_filter(self) -> None:
        filters = [FanGraphsFilter(column="HR", operator=FanGraphsFilterOp.GT, value=40)]
        result = _serialize_filters(filters)
        assert result == "HR,gt,40"

    def test_multiple_filters_joined_by_pipe(self) -> None:
        filters = [
            FanGraphsFilter(column="AVG", operator=FanGraphsFilterOp.GT, value=0.300),
            FanGraphsFilter(column="HR", operator="gte", value=20),
        ]
        result = _serialize_filters(filters)
        assert result == "AVG,gt,0.3|HR,gte,20"

    def test_empty_filters(self) -> None:
        result = _serialize_filters([])
        assert result == ""

    def test_string_op_serialization(self) -> None:
        filters = [FanGraphsFilter(column="Team", operator="eq", value="NYY")]
        result = _serialize_filters(filters)
        assert result == "Team,eq,NYY"


class TestFanGraphsUrlWithFilters:
    @pytest.mark.asyncio
    async def test_filter_param_in_url(self) -> None:
        mock_http = AsyncMock(spec=HttpClient)
        mock_http.get_text = AsyncMock(return_value=_make_mock_fg_html())
        client = BaseballClient(http=mock_http)

        filters = [FanGraphsFilter(column="HR", operator=FanGraphsFilterOp.GT, value=40)]
        await client.fangraphs.leaderboard(start_season=2024, filters=filters)

        mock_http.get_text.assert_called_once()
        _, kwargs = mock_http.get_text.call_args
        assert kwargs["params"]["filter"] == "HR,gt,40"

    @pytest.mark.asyncio
    async def test_no_filter_param_when_empty(self) -> None:
        mock_http = AsyncMock(spec=HttpClient)
        mock_http.get_text = AsyncMock(return_value=_make_mock_fg_html())
        client = BaseballClient(http=mock_http)

        await client.fangraphs.leaderboard(start_season=2024)

        mock_http.get_text.assert_called_once()
        _, kwargs = mock_http.get_text.call_args
        assert kwargs["params"]["filter"] == ""


class TestConvenienceFunctionsWithFilters:
    @pytest.mark.asyncio
    async def test_batting_wrapper_passes_filters(self) -> None:
        mock_http = AsyncMock(spec=HttpClient)
        mock_http.get_text = AsyncMock(return_value=_make_mock_fg_html())
        client = BaseballClient(http=mock_http)

        filters = [FanGraphsFilter(column="HR", operator=FanGraphsFilterOp.GT, value=40)]
        df = await client.fangraphs.batting(start_season=2024, filters=filters)

        assert df.height == 1
        assert df["Name"][0] == "Mike Trout"
        mock_http.get_text.assert_called_once()
        _, kwargs = mock_http.get_text.call_args
        assert kwargs["params"]["filter"] == "HR,gt,40"

    @pytest.mark.asyncio
    async def test_batting_filters_nonexistent_column_raises_error(self) -> None:
        mock_http = AsyncMock(spec=HttpClient)
        mock_http.get_text = AsyncMock(return_value=_make_mock_fg_html())
        client = BaseballClient(http=mock_http)

        filters = [FanGraphsFilter(column="INVALID_COL", operator=FanGraphsFilterOp.GT, value=40)]
        with pytest.raises(InvalidParameterError, match="Filter column 'INVALID_COL' not found"):
            await client.fangraphs.batting(start_season=2024, filters=filters)

    @pytest.mark.asyncio
    async def test_batting_filters_multiple_criteria(self) -> None:
        mock_http = AsyncMock(spec=HttpClient)
        mock_http.get_text = AsyncMock(return_value=_make_mock_fg_html())
        client = BaseballClient(http=mock_http)

        filters = [
            FanGraphsFilter(column="HR", operator=">", value=20),
            FanGraphsFilter(column="Team", operator="==", value="NYY"),
        ]
        df = await client.fangraphs.batting(start_season=2024, filters=filters)

        assert df.height == 1
        assert df["Name"][0] == "Aaron Judge"

    @pytest.mark.asyncio
    async def test_leaderboard_empty_data_returns_empty_dataframe(self) -> None:
        empty_next_data = {
            "props": {
                "pageProps": {
                    "dehydratedState": {
                        "queries": [
                            {
                                "queryKey": ["leaders/major-league/data", {}],
                                "state": {"data": {"data": []}},
                            }
                        ]
                    }
                }
            }
        }
        empty_html = (
            f'<html><head><script id="__NEXT_DATA__" type="application/json">'
            f"{json.dumps(empty_next_data)}</script></head><body></body></html>"
        )
        mock_http = AsyncMock(spec=HttpClient)
        mock_http.get_text = AsyncMock(return_value=empty_html)
        client = BaseballClient(http=mock_http)

        df = await client.fangraphs.leaderboard(start_season=2019)
        assert isinstance(df, pl.DataFrame)
        assert df.is_empty()

    @pytest.mark.asyncio
    async def test_fangraphs_gateway_passes_cache_options(self) -> None:
        mock_cache = MagicMock()
        mock_cache.get_or_fetch = AsyncMock(return_value=pl.DataFrame({"a": [1]}))
        client = BaseballClient(cache=mock_cache)
        from polars_baseball.gateways.fangraphs import FanGraphsGateway

        gateway = FanGraphsGateway(client)
        df = await gateway.get_leaderboard(
            "https://example.com",
            {"pos": "all"},
            max_age=timedelta(days=1),
            force_update=True,
        )

        assert df.height == 1
        mock_cache.get_or_fetch.assert_awaited_once()
        _, kwargs = mock_cache.get_or_fetch.call_args
        assert kwargs["max_age"] == timedelta(days=1)
        assert kwargs["force_update"] is True

    @pytest.mark.asyncio
    async def test_leaderboard_default_ttl_and_force_update(self) -> None:
        from polars_baseball._season import most_recent_season

        mock_cache = MagicMock()
        mock_cache.get_or_fetch = AsyncMock(return_value=pl.DataFrame({"Name": ["Mike Trout"], "HR": [45]}))
        client = BaseballClient(cache=mock_cache)

        curr_season = most_recent_season()

        # 1. Historical season -> default TTL is None
        await client.fangraphs.leaderboard(start_season=2019, end_season=2019)
        _, kwargs1 = mock_cache.get_or_fetch.call_args
        assert kwargs1["max_age"] is None
        assert kwargs1["force_update"] is False

        # 2. Current season -> default TTL is 24 hours
        await client.fangraphs.leaderboard(start_season=curr_season)
        _, kwargs2 = mock_cache.get_or_fetch.call_args
        assert kwargs2["max_age"] == timedelta(days=1)
        assert kwargs2["force_update"] is False

        # 3. Custom cache_max_age overrides default
        await client.fangraphs.leaderboard(
            start_season=curr_season,
            cache_max_age=timedelta(hours=2),
        )
        _, kwargs3 = mock_cache.get_or_fetch.call_args
        assert kwargs3["max_age"] == timedelta(hours=2)

        # 4. force_update=True is propagated
        await client.fangraphs.leaderboard(
            start_season=curr_season,
            force_update=True,
        )
        _, kwargs4 = mock_cache.get_or_fetch.call_args
        assert kwargs4["force_update"] is True

    @pytest.mark.asyncio
    async def test_fangraphs_batting_and_pitching_convenience_cache_params(self) -> None:
        mock_cache = MagicMock()
        mock_cache.get_or_fetch = AsyncMock(return_value=pl.DataFrame({"Name": ["Shohei Ohtani"], "HR": [54]}))
        client = BaseballClient(cache=mock_cache)

        await client.fangraphs.batting(
            start_season=2024,
            force_update=True,
            cache_max_age=timedelta(minutes=30),
        )
        _, kwargs_bat = mock_cache.get_or_fetch.call_args
        assert kwargs_bat["force_update"] is True
        assert kwargs_bat["max_age"] == timedelta(minutes=30)

        await client.fangraphs.pitching(
            start_season=2024,
            force_update=True,
            cache_max_age=timedelta(minutes=45),
        )
        _, kwargs_pitch = mock_cache.get_or_fetch.call_args
        assert kwargs_pitch["force_update"] is True
        assert kwargs_pitch["max_age"] == timedelta(minutes=45)

    @pytest.mark.asyncio
    async def test_fangraphs_season_schedule(self) -> None:
        mock_http = AsyncMock(spec=HttpClient)
        mock_http.get_text = AsyncMock(return_value=_load_mock_fg_schedule())
        client = BaseballClient(http=mock_http)
        df = await client.fangraphs.season_schedule(team="yankees", season=2024)
        assert isinstance(df, pl.DataFrame)
        assert not df.is_empty()
        assert "team_win_prob" in df.columns
        assert "home_win_prob" in df.columns
        # Verify null conversion for -99.0 (the 4th item in mock json)
        assert df["team_win_prob"][-1] is None
        assert df["home_win_prob"][-1] is None
        assert df["team_win_prob"][0] == 0.3947
        assert df["home_win_prob"][0] == 0.6053

    @pytest.mark.asyncio
    async def test_fangraphs_season_schedule_team_resolution(self) -> None:
        mock_gateway = MagicMock()
        mock_gateway.get_season_schedule = AsyncMock(return_value=pl.DataFrame({"game_id": [1]}))
        client = BaseballClient()
        client.fangraphs._gateway = mock_gateway

        # Test abbreviations, slugs, integer ids
        for t in ("NYY", "yankees", "new york yankees", 9, "9"):
            await client.fangraphs.season_schedule(team=t, season=2024)
            mock_gateway.get_season_schedule.assert_awaited_with(
                2024,
                9,
                max_age=None,
                force_update=False,
            )

        # Red Sox (teamid 3)
        await client.fangraphs.season_schedule(team="BOS", season=2024)
        mock_gateway.get_season_schedule.assert_awaited_with(
            2024,
            3,
            max_age=None,
            force_update=False,
        )

        # Invalid team
        with pytest.raises(InvalidParameterError, match="Unknown team identifier"):
            await client.fangraphs.season_schedule(team="INVALID_TEAM", season=2024)

        # Invalid season (< 2002)
        with pytest.raises(InvalidParameterError, match="Minimum available season"):
            await client.fangraphs.season_schedule(team="NYY", season=2000)

    @pytest.mark.asyncio
    async def test_fangraphs_season_schedule_cache_controls(self) -> None:
        mock_cache = MagicMock()
        mock_cache.get_or_fetch = AsyncMock(return_value=pl.DataFrame({"game_id": [1]}))
        client = BaseballClient(cache=mock_cache)

        await client.fangraphs.season_schedule(
            team="NYY",
            season=2024,
            force_update=True,
            cache_max_age=timedelta(hours=1),
        )
        _, kwargs = mock_cache.get_or_fetch.call_args
        assert kwargs["force_update"] is True
        assert kwargs["max_age"] == timedelta(hours=1)


class TestFanGraphsLeaderboardSchemaNormalization:
    def test_cross_season_parquet_scan_no_schema_error(self, tmp_path: Path) -> None:
        parser = FangraphsHTMLParser()
        seasons = {
            2017: [{"Team": "NYY", "Season": 2017, "playerid": 9, "HR": 241, "rFTeamV": None, "AvgBatSpeed": None}],
            2018: [{"Team": "NYY", "Season": 2018, "playerid": 9, "HR": 267, "rFTeamV": 0, "AvgBatSpeed": None}],
            2023: [{"Team": "NYY", "Season": 2023, "playerid": 9, "HR": 219, "rFTeamV": 1.5, "AvgBatSpeed": 72.3}],
        }
        for season, rows in seasons.items():
            df = parser.parse(_make_season_fg_html(rows))
            assert df.schema["Team"] == pl.String
            assert df.schema["Season"] == pl.Int64
            assert df.schema["playerid"] == pl.Int64
            assert df.schema["HR"] == pl.Float64
            assert df.schema["rFTeamV"] == pl.Float64
            assert df.schema["AvgBatSpeed"] == pl.Float64
            part_dir = tmp_path / f"season={season}"
            part_dir.mkdir(parents=True)
            df.write_parquet(part_dir / "data.parquet")

        merged = pl.read_parquet(str(tmp_path / "season=*" / "*.parquet"), hive_partitioning=True)
        scanned = pl.scan_parquet(str(tmp_path / "season=*" / "*.parquet"), hive_partitioning=True).collect()
        assert merged.height == 3
        assert scanned.height == 3
        assert merged.schema["rFTeamV"] == pl.Float64
        assert merged.schema["AvgBatSpeed"] == pl.Float64

    @pytest.mark.asyncio
    async def test_gateway_normalizes_legacy_cached_df(self) -> None:
        legacy_cached = pl.DataFrame(
            {
                "Name": ["Mike Trout"],
                "Team": [None],
                "playerid": [19755],
                "Season": [2017],
                "HR": [33],
                "rFTeamV": [None],
            }
        )
        mock_cache = MagicMock()
        mock_cache.get_or_fetch = AsyncMock(return_value=legacy_cached)
        client = BaseballClient(cache=mock_cache)
        gateway = FanGraphsGateway(client)

        df = await gateway.get_leaderboard("https://example.com", {"stats": "bat"})

        assert df.schema["Name"] == pl.String
        assert df.schema["Team"] == pl.String
        assert df.schema["playerid"] == pl.Int64
        assert df.schema["Season"] == pl.Int64
        assert df.schema["HR"] == pl.Float64
        assert df.schema["rFTeamV"] == pl.Float64
