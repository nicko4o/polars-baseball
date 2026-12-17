import asyncio
import io
import warnings
import zipfile
from pathlib import Path
from typing import cast
from unittest.mock import AsyncMock, MagicMock, patch

import polars as pl
import pytest

from polars_baseball._cache import FileCacheAdapter, NullCacheAdapter
from polars_baseball.client import BaseballClient
from polars_baseball.enums.player import KeyType
from polars_baseball.exceptions import InvalidParameterError, UpstreamParseError


def _register_zip(csv_text: str, filename: str = "register-master/data/people.csv") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(filename, csv_text)
    return buffer.getvalue()


_REGISTER_CSV = (
    "name_last,name_first,key_mlbam,key_retro,key_bbref,key_fangraphs,mlb_played_first,mlb_played_last\n"
    "trout,mike,545361,troum001,troutmi01,10155,2011,2026\n"
)


@pytest.fixture
def mock_player_table() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "name_last": ["trout", "judge", "valenzuela"],
            "name_first": ["mike", "aaron", "fernando"],
            "key_mlbam": [545361, 592450, 123617],
            "key_retro": ["troum001", "judga001", "valef001"],
            "key_bbref": ["troutmi01", "judgeaa01", "valenfe01"],
            "key_fangraphs": [10155, 15640, 1011],
            "mlb_played_first": [2011, 2016, 1980],
            "mlb_played_last": [2026, 2026, 1997],
        }
    )


@pytest.mark.asyncio
async def test_chadwick_register_uses_injected_context_cache(tmp_path: Path) -> None:
    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=_register_zip(_REGISTER_CSV))
    client = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))

    first = await client.lookup.chadwick_register()
    second = await client.lookup.chadwick_register()

    assert first.equals(second)
    assert mock_http.get_bytes.await_count == 1


@pytest.mark.asyncio
async def test_chadwick_register_coalesces_concurrent_cache_misses(tmp_path: Path) -> None:
    async def get_bytes(url: str) -> bytes:
        await asyncio.sleep(0)
        return _register_zip(_REGISTER_CSV)

    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(side_effect=get_bytes)
    client = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))

    results = await asyncio.gather(
        client.lookup.chadwick_register(),
        client.lookup.chadwick_register(),
        client.lookup.chadwick_register(),
    )

    assert mock_http.get_bytes.await_count == 1
    assert all(result.equals(results[0]) for result in results)


@pytest.mark.asyncio
async def test_chadwick_register_save_false_skips_cache(tmp_path: Path) -> None:
    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=_register_zip(_REGISTER_CSV))
    client = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))

    await client.lookup.chadwick_register(save=False)
    await client.lookup.chadwick_register(save=False)

    assert mock_http.get_bytes.await_count == 2
    assert not list(tmp_path.glob("*.parquet"))


@pytest.mark.asyncio
async def test_chadwick_register_null_cache_fetches_without_file_cache() -> None:
    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=_register_zip(_REGISTER_CSV))
    client = BaseballClient(http=mock_http, cache=NullCacheAdapter())

    first = await client.lookup.chadwick_register()
    second = await client.lookup.chadwick_register()

    assert first.equals(second)
    assert mock_http.get_bytes.await_count == 2


@pytest.mark.asyncio
async def test_chadwick_register_fails_when_archive_has_no_people_csv(tmp_path: Path) -> None:
    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=_register_zip("unused\n", filename="register-master/README.md"))
    client = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))

    with pytest.raises(UpstreamParseError, match="people"):
        await client.lookup.chadwick_register()


@pytest.mark.asyncio
async def test_chadwick_register_reads_all_people_shards(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "register-master/data/people-0.csv",
            "name_last,name_first,key_mlbam,key_retro,key_bbref,key_fangraphs,mlb_played_first,mlb_played_last\n"
            "aaron,hank,110001,aaroh101,aaronha01,1000001,1954,1976\n",
        )
        archive.writestr(
            "register-master/data/people-1.csv",
            "name_last,name_first,key_mlbam,key_retro,key_bbref,key_fangraphs,mlb_played_first,mlb_played_last\n"
            "trout,mike,545361,troum001,troutmi01,10155,2011,2026\n",
        )

    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=buffer.getvalue())
    client = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))

    df = await client.lookup.chadwick_register()

    assert df["name_last"].to_list() == ["aaron", "trout"]
    assert df["key_mlbam"].to_list() == [110001, 545361]


@pytest.mark.asyncio
async def test_chadwick_register_projects_and_filters_per_shard_in_cached_parquet(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "register-master/data/people-0.csv",
            "key_person,extra_col,name_last,name_first,key_mlbam,key_retro,key_bbref,key_fangraphs,mlb_played_first,mlb_played_last\n"
            "p1,unused,minor,player,999999,,,,,\n",
        )
        archive.writestr(
            "register-master/data/people-1.csv",
            "key_person,extra_col,name_last,name_first,key_mlbam,key_retro,key_bbref,key_fangraphs,mlb_played_first,mlb_played_last\n"
            "p2,unused,trout,mike,545361,troum001,troutmi01,10155,2011,2026\n"
            "p3,unused,nonmlb,guy,888888,,,,,\n",
        )

    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=buffer.getvalue())
    client = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))

    df = await client.lookup.chadwick_register()

    assert df.height == 1
    assert df["name_last"].to_list() == ["trout"]
    cached_parquet = tmp_path / "compiled-datasets" / "chadwick-register" / "people.parquet"
    cached_df = pl.read_parquet(cached_parquet)
    assert cached_df.height == 1
    assert "extra_col" not in cached_df.columns
    assert "key_person" not in cached_df.columns


@pytest.mark.asyncio
async def test_chadwick_register_handles_shard_missing_optional_columns(tmp_path: Path) -> None:
    csv_text = "name_last,name_first,key_mlbam,key_retro,key_bbref,mlb_played_first\ntrout,mike,545361,troum001,troutmi01,2011\n"
    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=_register_zip(csv_text))
    client = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))

    df = await client.lookup.chadwick_register()

    assert df.height == 1
    assert df["key_fangraphs"].to_list() == [-1]
    assert df["mlb_played_last"].to_list() == [None]


@pytest.mark.asyncio
@patch("polars_baseball.lookup.LookupClient.get_lookup_table", new_callable=AsyncMock)
async def test_playerid_lookup_exact(mock_get_table: AsyncMock, mock_player_table: pl.DataFrame) -> None:
    mock_get_table.return_value = mock_player_table
    client = BaseballClient()

    df = await client.lookup.playerid_lookup(last="Trout", first="Mike")
    assert isinstance(df, pl.DataFrame)
    assert df.height == 1
    assert df["key_mlbam"][0] == 545361

    df_judge = await client.lookup.playerid_lookup(last="Judge")
    assert df_judge.height == 1
    assert df_judge["key_mlbam"][0] == 592450


@pytest.mark.asyncio
@patch("polars_baseball.lookup.LookupClient.get_lookup_table", new_callable=AsyncMock)
async def test_player_name_suggestions_returns_fuzzy_matches(
    mock_get_table: AsyncMock, mock_player_table: pl.DataFrame
) -> None:
    mock_get_table.return_value = mock_player_table
    client = BaseballClient()

    df = await client.lookup.player_name_suggestions(last="Trut", first="Mike")

    assert df.height == 1
    assert df["key_mlbam"].to_list() == [545361]


@pytest.mark.asyncio
@patch("polars_baseball.lookup.LookupClient.get_lookup_table", new_callable=AsyncMock)
async def test_player_name_suggestions_rejects_unrelated_names(
    mock_get_table: AsyncMock, mock_player_table: pl.DataFrame
) -> None:
    mock_get_table.return_value = mock_player_table
    client = BaseballClient()

    df = await client.lookup.player_name_suggestions(last="Xjqwz", first="Qwe")

    assert df.height == 0


@pytest.mark.asyncio
@patch("polars_baseball.lookup.LookupClient.get_lookup_table", new_callable=AsyncMock)
async def test_playerid_lookup_accents(mock_get_table: AsyncMock, mock_player_table: pl.DataFrame) -> None:
    mock_get_table.return_value = mock_player_table
    client = BaseballClient()

    df = await client.lookup.playerid_lookup(last="Valenzuéla", first="Fernando", ignore_accents=True)
    assert df.height == 1
    assert df["key_mlbam"][0] == 123617


@pytest.mark.asyncio
@patch("polars_baseball.lookup.LookupClient.get_lookup_table", new_callable=AsyncMock)
async def test_player_search_list(mock_get_table: AsyncMock, mock_player_table: pl.DataFrame) -> None:
    mock_get_table.return_value = mock_player_table
    client = BaseballClient()

    df = await client.lookup.player_search_list([("Trout", "Mike"), ("Judge", "Aaron")])
    assert df.height == 2
    assert set(df["key_mlbam"].to_list()) == {545361, 592450}


@pytest.mark.asyncio
@patch("polars_baseball.lookup.LookupClient.get_lookup_table", new_callable=AsyncMock)
async def test_playerid_lookup_empty_emits_hint_warning(
    mock_get_table: AsyncMock, mock_player_table: pl.DataFrame
) -> None:
    mock_get_table.return_value = mock_player_table
    client = BaseballClient()

    with pytest.warns(UserWarning, match="player_name_suggestions"):
        df = await client.lookup.playerid_lookup(last="Nope")

    assert df.is_empty()


@pytest.mark.asyncio
@patch("polars_baseball.lookup.LookupClient.get_lookup_table", new_callable=AsyncMock)
async def test_player_search_list_does_not_warn_on_misses(
    mock_get_table: AsyncMock, mock_player_table: pl.DataFrame
) -> None:
    mock_get_table.return_value = mock_player_table
    client = BaseballClient()

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        df = await client.lookup.player_search_list([("Nope", "Nobody")])

    assert df.is_empty()


@pytest.mark.asyncio
@patch("polars_baseball.lookup.LookupClient.get_lookup_table", new_callable=AsyncMock)
async def test_playerid_reverse_lookup(mock_get_table: AsyncMock, mock_player_table: pl.DataFrame) -> None:
    mock_get_table.return_value = mock_player_table
    client = BaseballClient()

    df = await client.lookup.playerid_reverse_lookup([545361, 592450], key_type=KeyType.MLBAM)
    assert df.height == 2
    assert set(df["name_last"].to_list()) == {"trout", "judge"}


# ── KeyType Enum Tests ────────────────────────────────────────────────────────


def test_key_type_enum_values() -> None:
    assert KeyType.MLBAM.value == "mlbam"
    assert KeyType.RETRO.value == "retro"
    assert KeyType.BBREF.value == "bbref"
    assert KeyType.FANGRAPHS.value == "fangraphs"


@pytest.mark.asyncio
@patch("polars_baseball.lookup.LookupClient.get_lookup_table", new_callable=AsyncMock)
async def test_reverse_lookup_accepts_enum(mock_get_table: AsyncMock, mock_player_table: pl.DataFrame) -> None:
    mock_get_table.return_value = mock_player_table
    client = BaseballClient()

    df = await client.lookup.playerid_reverse_lookup([545361], key_type=KeyType.MLBAM)
    assert df.height == 1
    assert df["name_last"][0] == "trout"


@pytest.mark.asyncio
async def test_reverse_lookup_invalid_key_type_raises() -> None:
    client = BaseballClient()
    with pytest.raises(InvalidParameterError, match="key_type must be a KeyType"):
        await client.lookup.playerid_reverse_lookup([545361], key_type=cast(KeyType, "invalid_key"))
