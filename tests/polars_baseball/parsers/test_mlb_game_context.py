import json
from pathlib import Path

import polars as pl
import pytest

from polars_baseball._schemas.mlb import MLB_GAME_CONTEXT_TYPES
from polars_baseball.parsers.mlb import parse_mlb_game_context

_FIXTURE_PATH = Path(__file__).resolve().parent.parent / "data" / "mlb_game_feed_live_sample.json"


def test_parse_mlb_game_context_extracts_full_metadata_from_fixture() -> None:
    payload = json.loads(_FIXTURE_PATH.read_text(encoding="utf-8"))

    df = parse_mlb_game_context(payload, game_pk=745726)

    assert df.height == 1
    assert df.schema == pl.Schema(MLB_GAME_CONTEXT_TYPES)
    row = df.row(0, named=True)
    assert row == {
        "gamePk": 745726,
        "weatherCondition": "Partly Cloudy",
        "weatherTemp": 74,
        "weatherWind": "10 mph, Out To CF",
        "attendance": 41234,
        "firstPitch": "2024-06-15T23:10:00Z",
        "gameDurationMinutes": 162,
        "hpUmpireId": 427361,
        "hpUmpireName": "Dan Bellino",
        "firstBaseUmpireId": 427192,
        "firstBaseUmpireName": "Phil Cuzzi",
        "secondBaseUmpireId": 482610,
        "secondBaseUmpireName": "Mark Ripperger",
        "thirdBaseUmpireId": 427044,
        "thirdBaseUmpireName": "Tony Randazzo",
    }


@pytest.mark.parametrize(
    ("raw_temp", "expected_temp"),
    [
        ("72", 72),
        (68, 68),
        ("N/A", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_mlb_game_context_handles_weather_temp_variants(
    raw_temp: object,
    expected_temp: int | None,
) -> None:
    payload: dict[str, object] = {
        "gameData": {
            "weather": {
                "condition": "Clear",
                "temp": raw_temp,
                "wind": "Calm",
            }
        }
    }

    df = parse_mlb_game_context(payload, game_pk=745726)

    assert df.height == 1
    assert df["weatherTemp"][0] == expected_temp


def test_parse_mlb_game_context_returns_single_null_row_when_sections_missing() -> None:
    df = parse_mlb_game_context({}, game_pk=745726)

    assert df.height == 1
    assert df.schema == pl.Schema(MLB_GAME_CONTEXT_TYPES)
    assert df["gamePk"][0] == 745726
    for col in df.columns:
        if col != "gamePk":
            assert df[col][0] is None


def test_parse_mlb_game_context_handles_partial_and_malformed_officials() -> None:
    payload: dict[str, object] = {
        "gameData": {
            "weather": None,
            "gameInfo": None,
        },
        "liveData": {
            "boxscore": {
                "officials": [
                    "not-a-dict",
                    {"officialType": "Home Plate", "official": {"fullName": "Dan Bellino"}},
                    {"officialType": "Third Base", "official": {"id": "427044", "fullName": "  "}},
                    {"officialType": "Right Field", "official": {"id": 999999, "fullName": "Extra Ump"}},
                ]
            }
        },
    }

    df = parse_mlb_game_context(payload, game_pk=745726)

    assert df.height == 1
    row = df.row(0, named=True)
    assert row["hpUmpireId"] is None
    assert row["hpUmpireName"] == "Dan Bellino"
    assert row["firstBaseUmpireId"] is None
    assert row["firstBaseUmpireName"] is None
    assert row["thirdBaseUmpireId"] == 427044
    assert row["thirdBaseUmpireName"] is None
