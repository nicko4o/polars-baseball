from typing import cast
from unittest.mock import AsyncMock, MagicMock

import polars as pl
import pytest

from polars_baseball._client import HttpClient
from polars_baseball.client import BaseballClient
from polars_baseball.enums.savant import ArsenalType
from polars_baseball.exceptions import InvalidParameterError, UpstreamParseError, UpstreamUnavailableError

_default_client = BaseballClient()


async def statcast_arm_strength(
    *args: object, context: BaseballClient | None = None, client: BaseballClient | None = None, **kwargs: object
) -> pl.DataFrame:
    c = client or context or _default_client
    return await c.savant.arm_strength(*args, **kwargs)  # type: ignore[arg-type]


async def statcast_baserunning_run_value(
    *args: object, context: BaseballClient | None = None, client: BaseballClient | None = None, **kwargs: object
) -> pl.DataFrame:
    c = client or context or _default_client
    return await c.savant.baserunning_run_value(*args, **kwargs)  # type: ignore[arg-type]


async def statcast_catcher_stance(
    *args: object, context: BaseballClient | None = None, client: BaseballClient | None = None, **kwargs: object
) -> pl.DataFrame:
    c = client or context or _default_client
    return await c.savant.catcher_stance(*args, **kwargs)  # type: ignore[arg-type]


async def statcast_catcher_throwing(
    *args: object, context: BaseballClient | None = None, client: BaseballClient | None = None, **kwargs: object
) -> pl.DataFrame:
    c = client or context or _default_client
    return await c.savant.catcher_throwing(*args, **kwargs)  # type: ignore[arg-type]


async def statcast_bat_tracking(
    *args: object, context: BaseballClient | None = None, client: BaseballClient | None = None, **kwargs: object
) -> pl.DataFrame:
    c = client or context or _default_client
    return await c.savant.bat_tracking(*args, **kwargs)  # type: ignore[arg-type]


async def statcast_batter_percentile_ranks(
    *args: object, context: BaseballClient | None = None, client: BaseballClient | None = None, **kwargs: object
) -> pl.DataFrame:
    c = client or context or _default_client
    return await c.savant.batter_percentile_ranks(*args, **kwargs)  # type: ignore[arg-type]


async def statcast_exitvelo_barrels(
    *args: object, context: BaseballClient | None = None, client: BaseballClient | None = None, **kwargs: object
) -> pl.DataFrame:
    c = client or context or _default_client
    return await c.savant.exitvelo_barrels(*args, **kwargs)  # type: ignore[arg-type]


async def statcast_expected_stats(
    *args: object, context: BaseballClient | None = None, client: BaseballClient | None = None, **kwargs: object
) -> pl.DataFrame:
    c = client or context or _default_client
    return await c.savant.expected_stats(*args, **kwargs)  # type: ignore[arg-type]


async def statcast_pitch_arsenal_stats(
    *args: object, context: BaseballClient | None = None, client: BaseballClient | None = None, **kwargs: object
) -> pl.DataFrame:
    c = client or context or _default_client
    return await c.savant.pitch_arsenal_stats(*args, **kwargs)  # type: ignore[arg-type]


async def statcast_pitch_tempo(
    *args: object, context: BaseballClient | None = None, client: BaseballClient | None = None, **kwargs: object
) -> pl.DataFrame:
    c = client or context or _default_client
    return await c.savant.pitch_tempo(*args, **kwargs)  # type: ignore[arg-type]


async def statcast_pitcher_active_spin(
    *args: object, context: BaseballClient | None = None, client: BaseballClient | None = None, **kwargs: object
) -> pl.DataFrame:
    c = client or context or _default_client
    return await c.savant.pitcher_active_spin(*args, **kwargs)  # type: ignore[arg-type]


async def statcast_pitcher_pitch_arsenal(
    *args: object, context: BaseballClient | None = None, client: BaseballClient | None = None, **kwargs: object
) -> pl.DataFrame:
    c = client or context or _default_client
    return await c.savant.pitcher_pitch_arsenal(*args, **kwargs)  # type: ignore[arg-type]


async def statcast_pitcher_spin_dir_comp(
    *args: object, context: BaseballClient | None = None, client: BaseballClient | None = None, **kwargs: object
) -> pl.DataFrame:
    c = client or context or _default_client
    return await c.savant.pitcher_spin_dir_comp(*args, **kwargs)  # type: ignore[arg-type]


async def statcast_run_value(
    *args: object, context: BaseballClient | None = None, client: BaseballClient | None = None, **kwargs: object
) -> pl.DataFrame:
    c = client or context or _default_client
    return await c.savant.run_value(*args, **kwargs)  # type: ignore[arg-type]


_MOCK_CSV = "player_name,player_id,year,stat_value\nOhtani Shohei,660271,2026,99.9\nTrout Mike,545361,2026,95.5\n"


async def _get_or_fetch(key: str, fetcher: object, **kwargs: object) -> pl.DataFrame:
    return await fetcher()  # type: ignore[misc]


@pytest.mark.asyncio
async def test_batter_leaderboards() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.return_value = _MOCK_CSV
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    df1 = await statcast_exitvelo_barrels(2026, player_type="batter", context=ctx)
    df2 = await statcast_expected_stats(2026, player_type="batter", context=ctx)
    df3 = await statcast_pitch_arsenal_stats(2026, player_type="batter", context=ctx)
    df4 = await statcast_bat_tracking(2026, player_type="batter", context=ctx)

    assert isinstance(df1, pl.DataFrame)
    assert "player_name" in df1.columns
    assert df2.height == 2
    assert df3.height == 2
    assert df4.height == 2


@pytest.mark.asyncio
async def test_savant_leaderboard_empty_response_fails_fast() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.return_value = ""
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    with pytest.raises(UpstreamUnavailableError, match="empty"):
        await statcast_exitvelo_barrels(2026, player_type="batter", context=ctx)


@pytest.mark.asyncio
async def test_legacy_batter_wrappers_removed() -> None:
    """The legacy batter wrappers were removed."""
    client = BaseballClient()
    removed = (
        "statcast_batter_exitvelo_barrels",
        "statcast_batter_expected_stats",
        "statcast_batter_pitch_arsenal",
        "statcast_batter_bat_tracking",
        "statcast_batter_run_value",
    )
    for name in removed:
        assert not hasattr(client.savant, name), f"{name} should have been removed"


@pytest.mark.asyncio
async def test_camel_case_min_param_removed() -> None:
    """The camelCase alias parameters were removed in v0.16.0."""
    with pytest.raises(TypeError):
        await statcast_exitvelo_barrels(2026, player_type="batter", minBBE=100)


@pytest.mark.asyncio
async def test_snake_case_min_params() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.return_value = _MOCK_CSV
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    df1 = await statcast_exitvelo_barrels(2026, player_type="batter", min_bbe=100, context=ctx)
    df2 = await statcast_expected_stats(2026, player_type="batter", min_pa=100, context=ctx)
    df3 = await statcast_pitch_arsenal_stats(2026, player_type="batter", min_pitches=50, context=ctx)
    df4 = await statcast_bat_tracking(2026, player_type="batter", min_swings=100, context=ctx)

    assert isinstance(df1, pl.DataFrame)
    assert df1.height == 2
    assert df2.height == 2
    assert df3.height == 2
    assert df4.height == 2


@pytest.mark.asyncio
async def test_percentile_ranks_filtering() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.return_value = "player_name,player_id,year\nOhtani Shohei,660271,2026\n,999999,2026\n"
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    df = await statcast_batter_percentile_ranks(2026, context=ctx)

    assert df.height == 1
    assert df["player_id"][0] == 660271


@pytest.mark.asyncio
async def test_run_values() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.return_value = _MOCK_CSV
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    df_bat = await statcast_run_value(2026, player_type="batter", context=ctx)
    df_pit = await statcast_run_value(2026, player_type="pitcher", context=ctx)

    assert isinstance(df_bat, pl.DataFrame)
    assert df_bat.height == 2
    assert isinstance(df_pit, pl.DataFrame)
    assert df_pit.height == 2


@pytest.mark.asyncio
async def test_active_spin_fallback() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.side_effect = [
        "<html><body>Redirecting...</body></html>",
        _MOCK_CSV,
    ]
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    with pytest.warns(UserWarning, match="spin-based"):
        df = await statcast_pitcher_active_spin(2020, context=ctx)

    assert isinstance(df, pl.DataFrame)
    assert df.height == 2
    assert mock_http.get_text.call_count == 2


@pytest.mark.asyncio
async def test_active_spin_raises_when_all_fetches_fail() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.return_value = "<html><body>Redirecting...</body></html>"
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    with pytest.warns(UserWarning, match="spin-based"):
        with pytest.raises(UpstreamParseError, match="active spin"):
            await statcast_pitcher_active_spin(2020, context=ctx)

    assert mock_http.get_text.call_count == 2


@pytest.mark.asyncio
async def test_active_spin_falls_back_when_spin_based_returns_empty_csv() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.side_effect = [
        "last_name, first_name,player_id,year\n",
        _MOCK_CSV,
    ]
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    with pytest.warns(UserWarning, match="spin-based"):
        df = await statcast_pitcher_active_spin(2024, context=ctx)

    assert isinstance(df, pl.DataFrame)
    assert df.height == 2
    assert mock_http.get_text.call_count == 2


@pytest.mark.asyncio
async def test_bat_tracking_sends_season_start_and_end_params() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.return_value = _MOCK_CSV
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    await statcast_bat_tracking(2024, player_type="batter", context=ctx)

    params = mock_http.get_text.call_args.kwargs["params"]
    assert params["seasonStart"] == "2024"
    assert params["seasonEnd"] == "2024"


@pytest.mark.asyncio
async def test_pitch_arsenal_accepts_enum() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.return_value = _MOCK_CSV
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    df = await statcast_pitcher_pitch_arsenal(2026, arsenal_type=ArsenalType.AVG_SPEED, context=ctx)

    assert isinstance(df, pl.DataFrame)
    assert df.height == 2


@pytest.mark.asyncio
async def test_pitch_arsenal_rejects_raw_string() -> None:
    with pytest.raises(InvalidParameterError, match="arsenal_type must be an ArsenalType"):
        await statcast_pitcher_pitch_arsenal(2026, arsenal_type=cast(ArsenalType, "avg_speed"))


@pytest.mark.asyncio
async def test_spin_dir_comp_uses_params_dict() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.return_value = _MOCK_CSV
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    await statcast_pitcher_spin_dir_comp(2024, pitch_a="FF", pitch_b="CH", context=ctx)

    called_url = mock_http.get_text.call_args.args[0]
    called_params = mock_http.get_text.call_args.kwargs["params"]
    assert " " not in called_url
    assert called_params["type"] == "4-Seamer / Changeup"


@pytest.mark.asyncio
async def test_savant_leaderboard_robust_parsing() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    # Return messy CSV with spaces in header and string values, and mixed formats
    mock_http.get_text.return_value = "player_name , player_id , year , stat \n Ohtani Shohei , 660271 , 2026 , 12.3 \n"
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    df = await statcast_exitvelo_barrels(2026, player_type="batter", context=ctx)
    assert "player_id" in df.columns  # Header stripped
    assert df["player_id"].dtype == pl.Int64  # Cast to Int64
    assert df["year"].dtype == pl.Int64  # Cast to Int64
    assert df["player_name"][0] == "Ohtani Shohei"  # Whitespace stripped from string values


@pytest.mark.asyncio
async def test_pitch_tempo() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.return_value = _MOCK_CSV
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    df = await statcast_pitch_tempo(2026, context=ctx)
    called_url = mock_http.get_text.call_args.args[0]
    called_params = mock_http.get_text.call_args.kwargs["params"]
    assert "/leaderboard/pitch-tempo" in called_url
    assert called_params["season_start"] == "2026"
    assert called_params["season_end"] == "2026"
    assert called_params["n"] == "250"
    assert called_params["csv"] == "true"
    assert "year" not in called_params
    assert "min" not in called_params
    assert isinstance(df, pl.DataFrame)
    assert df.height == 2

    await statcast_pitch_tempo(2021, min_pitches=500, context=ctx)
    custom_params = mock_http.get_text.call_args.kwargs["params"]
    assert custom_params["season_start"] == "2021"
    assert custom_params["season_end"] == "2021"
    assert custom_params["n"] == "500"


@pytest.mark.asyncio
async def test_arm_strength() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.return_value = _MOCK_CSV
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    df = await statcast_arm_strength(2026, context=ctx)

    called_url = mock_http.get_text.call_args.args[0]
    called_params = mock_http.get_text.call_args.kwargs["params"]
    assert "/leaderboard/arm-strength" in called_url
    assert called_params["csv"] == "true"
    assert called_params["type"] == "player"
    assert called_params["year"] == "2026"
    assert called_params["min"] == "50"
    assert isinstance(df, pl.DataFrame)
    assert df.height == 2


@pytest.mark.asyncio
async def test_baserunning_run_value() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.return_value = _MOCK_CSV
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    df = await statcast_baserunning_run_value(2026, context=ctx)

    called_url = mock_http.get_text.call_args.args[0]
    called_params = mock_http.get_text.call_args.kwargs["params"]
    assert "/leaderboard/baserunning-run-value" in called_url
    assert called_params["csv"] == "true"
    assert called_params["year"] == "2026"
    assert called_params["min"] == "5"
    assert isinstance(df, pl.DataFrame)
    assert df.height == 2


@pytest.mark.asyncio
async def test_catcher_throwing() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.return_value = _MOCK_CSV
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    df = await statcast_catcher_throwing(2026, context=ctx)

    called_url = mock_http.get_text.call_args.args[0]
    called_params = mock_http.get_text.call_args.kwargs["params"]
    assert "/leaderboard/catcher-throwing" in called_url
    assert called_params["csv"] == "true"
    assert called_params["year"] == "2026"
    assert called_params["min_att"] == "5"
    assert isinstance(df, pl.DataFrame)
    assert df.height == 2


@pytest.mark.asyncio
async def test_catcher_stance() -> None:
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.return_value = _MOCK_CSV
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    df = await statcast_catcher_stance(2026, context=ctx)

    called_url = mock_http.get_text.call_args.args[0]
    called_params = mock_http.get_text.call_args.kwargs["params"]
    assert "/leaderboard/catcher-stance" in called_url
    assert called_params["csv"] == "true"
    assert called_params["year"] == "2026"
    assert isinstance(df, pl.DataFrame)
    assert df.height == 2


@pytest.mark.asyncio
async def test_bat_tracking_summary() -> None:
    mock_csv = (
        '"id","name","swings_competitive","percent_swings_competitive","contact","avg_bat_speed","hard_swing_rate",'
        '"squared_up_per_bat_contact","squared_up_per_swing","blast_per_bat_contact","blast_per_swing",'
        '"swing_length","swords","batter_run_value","whiffs","whiff_per_swing","batted_ball_events",'
        '"batted_ball_event_per_swing"\n'
        '665833,"Cruz, Oneil",821,0.9072,556,"78.7603",0.7820,0.3273,0.2217,0.2518,0.1705,"7.7588",19,-15.0,265,0.3228,275,0.3350\n'
        '691406,"Caminero, Junior",1096,0.9095,842,"78.4932",0.8075,0.2922,0.2245,0.2257,0.1734,"8.4186",21,2.9,254,0.2318,429,0.3914\n'
    )
    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.get_or_fetch = AsyncMock(side_effect=_get_or_fetch)
    mock_http = AsyncMock(spec=HttpClient)
    mock_http.get_text.return_value = mock_csv
    ctx = BaseballClient(http=mock_http, cache=mock_cache)

    df = await ctx.savant.bat_tracking_summary(2025, player_type="pitcher", min_swings=100)

    called_url = mock_http.get_text.call_args.args[0]
    called_params = mock_http.get_text.call_args.kwargs["params"]
    assert called_url.endswith("/leaderboard/bat-tracking")
    assert called_params["dateStart"] == "2025-01-01"
    assert called_params["dateEnd"] == "2025-12-31"
    assert called_params["gameType"] == "Regular"
    assert called_params["minSwings"] == "100"
    assert called_params["minGroupSwings"] == "1"
    assert called_params["seasonStart"] == "2025"
    assert called_params["seasonEnd"] == "2025"
    assert called_params["type"] == "pitcher"
    assert called_params["csv"] == "true"
    assert isinstance(df, pl.DataFrame)
    assert df.height == 2
    assert "hard_swing_rate" in df.columns
    assert "blast_per_swing" in df.columns
    assert "squared_up_per_swing" in df.columns
    assert "swing_length" in df.columns
    assert "swords" in df.columns
    assert df.schema["avg_bat_speed"] == pl.Float64
    assert df.schema["swing_length"] == pl.Float64
    assert df["avg_bat_speed"][0] == pytest.approx(78.7603)
    assert df["swing_length"][0] == pytest.approx(7.7588)
