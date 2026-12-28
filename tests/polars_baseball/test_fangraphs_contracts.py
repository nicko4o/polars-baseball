from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock

import polars as pl
import pytest

from polars_baseball import BaseballClient
from polars_baseball._schemas.fangraphs import (
    FANGRAPHS_CONTRACT_YEARS_SCHEMA,
    FANGRAPHS_CONTRACTS_SCHEMA,
    FANGRAPHS_TEAM_PAYROLL_SCHEMA,
)
from polars_baseball.exceptions import InvalidParameterError, UpstreamStructureChangedError, UpstreamUnavailableError
from polars_baseball.parsers.fangraphs import (
    parse_fangraphs_contract_years,
    parse_fangraphs_contracts,
    parse_fangraphs_team_payroll,
)
from tests._async_utils import run_async

_FIXTURE_PATH = Path(__file__).parent / "data" / "fangraphs_payroll_sample.html"


def _load_fixture() -> str:
    return _FIXTURE_PATH.read_text(encoding="utf-8")


def _wrap_next_data(data_block: dict[str, object]) -> str:
    payload = {
        "props": {
            "pageProps": {
                "dehydratedState": {
                    "queries": [
                        {
                            "queryKey": ["roster-resource/payroll2020/data", {"teamid": 22, "season": 2026}],
                            "state": {"data": data_block},
                        }
                    ]
                }
            }
        }
    }
    return (
        f'<html><body><script id="__NEXT_DATA__" type="application/json">{json.dumps(payload)}</script></body></html>'
    )


def test_parse_contracts_fixture_schema_and_values() -> None:
    html = _load_fixture()
    df = parse_fangraphs_contracts(html, team_id=22, team_abbrev="LAD", season=2026)

    assert dict(df.schema) == FANGRAPHS_CONTRACTS_SCHEMA
    assert df.height == 7

    # Upstream typo "gauranteed" must be normalized to "guaranteed"
    assert "gauranteed" not in df["payroll_type"].drop_nulls().to_list()
    assert "guaranteed" in df["payroll_type"].drop_nulls().to_list()

    # Verify Ohtani deferral, CBT hit vs nominal salary, and full NTC
    ohtani = df.filter(pl.col("player_name") == "Shohei Ohtani").row(0, named=True)
    assert ohtani["key_mlbam"] == 660271
    assert ohtani["fangraphs_id"] == "19755"
    assert ohtani["total_value"] == 700_000_000.0
    assert ohtani["season_salary"] == 70_000_000.0
    assert ohtani["aav"] == pytest.approx(46_078_769.0)
    assert ohtani["cbt_hit"] == pytest.approx(46_078_769.0)
    assert ohtani["years_total"] == 10
    assert ohtani["years_remaining"] == 8
    assert ohtani["has_ntc"] is True
    assert ohtani["no_trade_notes"] == "Full no-trade clause"
    assert ohtani["payroll_note"] is not None
    assert "deferred" in ohtani["payroll_note"].lower()
    assert ohtani["service_status"] == "GUARANTEED"

    # Verify future extension has null season_salary and null cbt_hit for 2026
    future_rows = df.filter(pl.col("is_future_contract"))
    assert future_rows.height == 1
    future = future_rows.row(0, named=True)
    assert future["season_salary"] is None
    assert future["cbt_hit"] is None
    assert future["years_remaining"] == (future["end_season"] - future["start_season"] + 1)

    # Verify arb, pre-arb, and non-40-man are all retained
    assert df.filter(pl.col("payroll_type") == "arbeligible").height == 1
    assert df.filter(pl.col("payroll_type") == "arbineligible").height == 1
    assert df.filter(pl.col("payroll_type") == "not40man").height == 1

    # Verify negative NoTradeNotes string does not trigger has_ntc=True
    neg_html = _wrap_next_data(
        {
            "dataContract": [
                {
                    "contractSummary": {
                        "ContractId": 1,
                        "MLBAMID": 123,
                        "playerId": "1",
                        "playerName": "Test Player",
                        "NoTradeNotes": "None",
                        "startSeason": 2026,
                        "endSeason": 2028,
                        "YearsTotal": 4,
                    },
                    "contractYears": [],
                }
            ],
            "dataOverall": [],
        }
    )
    neg_df = parse_fangraphs_contracts(neg_html, team_id=22, team_abbrev="LAD", season=2025)
    assert neg_df["has_ntc"][0] is False
    # Future deal years_remaining uses guaranteed span (2028 - 2026 + 1 = 3), not YearsTotal (4)
    assert neg_df["years_remaining"][0] == 3

    # Verify Club & Player option detection
    assert df.filter(pl.col("has_club_option")).height >= 1
    assert df.filter(pl.col("has_player_option")).height >= 1
    player_opt_rows = df.filter(pl.col("option_type") == "Player")
    assert player_opt_rows.height >= 1
    assert player_opt_rows["option_year"][0] is not None


def test_parse_contract_years_fixture_schema() -> None:
    html = _load_fixture()
    df = parse_fangraphs_contract_years(html, team_id=22, team_abbrev="LAD")

    assert dict(df.schema) == FANGRAPHS_CONTRACT_YEARS_SCHEMA
    assert df.height > 0

    ohtani_2026 = df.filter((pl.col("player_name") == "Shohei Ohtani") & (pl.col("season") == 2026))
    assert ohtani_2026.height == 1
    row = ohtani_2026.row(0, named=True)
    assert row["base_salary"] == 70_000_000.0
    assert row["cbt_hit"] == pytest.approx(46_078_769.0)
    assert row["team_abbrev"] == "LAD"


def test_parse_team_payroll_single_and_all_years() -> None:
    html = _load_fixture()

    single_df = parse_fangraphs_team_payroll(html, team_id=22, team_abbrev="LAD", season=2026, all_years=False)
    assert dict(single_df.schema) == FANGRAPHS_TEAM_PAYROLL_SCHEMA
    assert single_df.height == 1
    assert single_df["season"][0] == 2026
    assert single_df["team_abbrev"][0] == "LAD"

    all_df = parse_fangraphs_team_payroll(html, team_id=22, team_abbrev="LAD", season=2026, all_years=True)
    assert dict(all_df.schema) == FANGRAPHS_TEAM_PAYROLL_SCHEMA
    assert all_df["season"].to_list() == [2025, 2026, 2027]


def test_parse_empty_payload_returns_typed_empty_frames() -> None:
    html = _wrap_next_data({"dataContract": [], "dataOverall": []})

    c_df = parse_fangraphs_contracts(html, team_id=22, team_abbrev="LAD", season=2026)
    cy_df = parse_fangraphs_contract_years(html, team_id=22, team_abbrev="LAD")
    tp_df = parse_fangraphs_team_payroll(html, team_id=22, team_abbrev="LAD", season=2026)

    assert c_df.is_empty() and dict(c_df.schema) == FANGRAPHS_CONTRACTS_SCHEMA
    assert cy_df.is_empty() and dict(cy_df.schema) == FANGRAPHS_CONTRACT_YEARS_SCHEMA
    assert tp_df.is_empty() and dict(tp_df.schema) == FANGRAPHS_TEAM_PAYROLL_SCHEMA


def test_parse_invalid_html_raises_structure_changed() -> None:
    with pytest.raises(UpstreamStructureChangedError):
        parse_fangraphs_contracts("<html>no next data</html>", team_id=22, team_abbrev="LAD", season=2026)

    bad_query = '<html><script id="__NEXT_DATA__" type="application/json">{"props":{"pageProps":{"dehydratedState":{"queries":[]}}}}</script></html>'
    with pytest.raises(UpstreamStructureChangedError):
        parse_fangraphs_contracts(bad_query, team_id=22, team_abbrev="LAD", season=2026)


def test_client_shares_cached_html_across_all_three_methods(tmp_path: Path) -> None:
    fixture = _load_fixture()

    async def run() -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame, int]:
        async with BaseballClient.with_file_cache(tmp_path) as client:
            mock_get_text = AsyncMock(return_value=fixture)
            client.http.get_text = mock_get_text  # type: ignore[method-assign]

            c_df = await client.fangraphs.contracts("LAD", 2026)
            cy_df = await client.fangraphs.contract_years("LAD", 2026)
            tp_df = await client.fangraphs.team_payroll("LAD", 2026)
            return c_df, cy_df, tp_df, mock_get_text.await_count

    c_df, cy_df, tp_df, call_count = run_async(run())
    assert call_count == 1
    assert c_df.height == 7
    assert cy_df.height > 0
    assert tp_df.height == 1


def test_client_validates_season_and_team(tmp_path: Path) -> None:
    async def run_bad_season() -> None:
        async with BaseballClient.with_file_cache(tmp_path) as client:
            await client.fangraphs.contracts("NYY", 2019)

    async def run_bad_team() -> None:
        async with BaseballClient.with_file_cache(tmp_path) as client:
            await client.fangraphs.team_payroll("NOT_A_TEAM", 2026)

    with pytest.raises(InvalidParameterError, match="2020"):
        run_async(run_bad_season())

    with pytest.raises(InvalidParameterError, match="Unknown team identifier"):
        run_async(run_bad_team())


def test_client_league_wide_fetches_all_30_teams_and_fails_fast(tmp_path: Path) -> None:
    fixture = _load_fixture()

    async def run_ok() -> tuple[pl.DataFrame, int]:
        async with BaseballClient.with_file_cache(tmp_path) as client:
            mock_get_text = AsyncMock(return_value=fixture)
            client.http.get_text = mock_get_text  # type: ignore[method-assign]

            df = await client.fangraphs.team_payroll(season=2026)
            return df, mock_get_text.await_count

    df, calls = run_async(run_ok())
    assert calls == 30
    assert df.height == 30
    assert df["team_abbrev"].n_unique() == 30

    async def run_fail() -> None:
        async with BaseballClient.with_null_cache() as client:
            client.http.get_text = AsyncMock(side_effect=UpstreamUnavailableError("boom"))  # type: ignore[method-assign]
            await client.fangraphs.contracts(season=2026)

    with pytest.raises(UpstreamUnavailableError, match="boom"):
        run_async(run_fail())
