import polars as pl
import pytest

from polars_baseball import BaseballClient
from polars_baseball.exceptions import PolarsBaseballHttpError
from tests._async_utils import run_async


@pytest.mark.live
def test_live_mlb_standings() -> None:
    # Fetch historical standings for 2023 season
    async def run() -> pl.DataFrame:
        async with BaseballClient() as client:
            return await client.mlb.standings(season=2023)

    df = run_async(run())
    assert isinstance(df, pl.DataFrame)
    assert df.height > 0
    assert "Tm" in df.columns
    assert "W" in df.columns
    assert "L" in df.columns


@pytest.mark.live
def test_live_savant_statcast_single_game() -> None:
    # Fetch a single real game from 2024 (game_pk=747046)
    async def run() -> pl.DataFrame:
        async with BaseballClient() as client:
            return await client.savant.single_game(game_pk=747046)

    df = run_async(run())
    assert isinstance(df, pl.DataFrame)
    assert df.height > 0
    assert "pitch_type" in df.columns
    assert ("player_name" in df.columns) or ("last_name, first_name" in df.columns)


@pytest.mark.live
def test_live_savant_exit_velo_barrels() -> None:
    # Fetch batter exit velocity leaderboard for 2023 season
    async def run() -> pl.DataFrame:
        async with BaseballClient() as client:
            return await client.savant.exitvelo_barrels(year=2023, player_type="batter")

    df = run_async(run())
    assert isinstance(df, pl.DataFrame)
    assert df.height > 0
    assert ("player_name" in df.columns) or ("last_name, first_name" in df.columns)
    assert "player_id" in df.columns


@pytest.mark.live
def test_live_fangraphs_batting() -> None:
    async def run() -> pl.DataFrame:
        async with BaseballClient() as client:
            return await client.fangraphs.batting(start_season=2023, stat_columns=["WAR", "OPS"])

    try:
        df = run_async(run())
    except PolarsBaseballHttpError as e:
        if e.status_code == 403 or "Cloudflare" in str(e):
            pytest.skip(f"FanGraphs live test skipped due to Cloudflare protection (HTTP 403): {e}")
        raise

    assert isinstance(df, pl.DataFrame)
    assert df.height > 0
    # Confirm contract: must contain standard columns + requested columns
    assert "Name" in df.columns
    assert "WAR" in df.columns
    assert "OPS" in df.columns


@pytest.mark.live
def test_live_statcast_benchmark_range_does_not_schema_error() -> None:
    # Benchmark date range from 2024 to verify alignment and guard against upstream schema drift
    async def run() -> pl.DataFrame:
        async with BaseballClient() as client:
            return await client.savant.statcast(
                start_date="2024-04-01",
                end_date="2024-04-02",
                verbose=False,
            )

    df = run_async(run())
    assert isinstance(df, pl.DataFrame)
    assert df.height > 0


@pytest.mark.live
def test_live_fangraphs_contracts_and_payroll() -> None:
    async def run() -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
        async with BaseballClient() as client:
            contracts = await client.fangraphs.contracts(team="LAD", season=2026)
            years = await client.fangraphs.contract_years(team="LAD", season=2026)
            payroll = await client.fangraphs.team_payroll(team="LAD", season=2026)
            return contracts, years, payroll

    try:
        contracts, years, payroll = run_async(run())
    except PolarsBaseballHttpError as e:
        if e.status_code == 403 or "Cloudflare" in str(e):
            pytest.skip(f"FanGraphs live test skipped due to Cloudflare protection (HTTP 403): {e}")
        raise

    assert contracts.height > 0
    assert "key_mlbam" in contracts.columns
    assert "cbt_hit" in contracts.columns
    assert years.height > 0
    assert "year_type" in years.columns
    assert payroll.height == 1
    assert "est_luxury_tax_payroll" in payroll.columns
