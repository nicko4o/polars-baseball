import io
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import polars as pl
import pytest

from polars_baseball._cache import FileCacheAdapter
from polars_baseball.client import BaseballClient
from polars_baseball.exceptions import UpstreamParseError
from polars_baseball.gateways.compiled import CompiledDatasetGateway, CompiledTable

ARCHIVE_URL = "https://example.test/archive.zip"


def _archive(csv_text: str, filename: str = "source/data/table.csv") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(filename, csv_text)
    return buffer.getvalue()


@pytest.mark.asyncio
async def test_compiled_gateway_writes_table_parquet_once(tmp_path: Path) -> None:
    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=_archive("id,name\n1,Ada\n"))
    ctx = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))
    table = CompiledTable(
        dataset="demo",
        table_name="data/table",
        archive_url=ARCHIVE_URL,
        archive_member="source/data/table.csv",
    )

    gateway = CompiledDatasetGateway(ctx)
    first = await gateway.read_table(table)
    second = await gateway.read_table(table)

    assert first.equals(second)
    assert first["name"][0] == "Ada"
    assert (tmp_path / "compiled-datasets" / "demo" / "data" / "table.parquet").exists()
    assert mock_http.get_bytes.await_count == 1


@pytest.mark.asyncio
async def test_compiled_gateway_supports_uncached_reads(tmp_path: Path) -> None:
    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=_archive("id,name\n1,Ada\n"))
    ctx = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))
    table = CompiledTable(
        dataset="demo",
        table_name="data/table",
        archive_url=ARCHIVE_URL,
        archive_member="source/data/table.csv",
    )

    gateway = CompiledDatasetGateway(ctx)
    await gateway.read_table(table, use_cache=False)
    await gateway.read_table(table, use_cache=False)

    assert not (tmp_path / "compiled-datasets").exists()
    assert mock_http.get_bytes.await_count == 2


@pytest.mark.asyncio
async def test_compiled_gateway_fails_when_archive_member_missing(tmp_path: Path) -> None:
    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=_archive("id,name\n1,Ada\n", filename="README.md"))
    ctx = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))
    table = CompiledTable(
        dataset="demo",
        table_name="data/table",
        archive_url=ARCHIVE_URL,
        archive_member="source/data/table.csv",
    )

    gateway = CompiledDatasetGateway(ctx)

    with pytest.raises(UpstreamParseError, match="source/data/table.csv"):
        await gateway.read_table(table)


@pytest.mark.asyncio
async def test_compiled_gateway_can_match_archive_member_pattern(tmp_path: Path) -> None:
    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=_archive("id,name\n1,Ada\n", filename="source/data/people.csv"))
    ctx = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))
    table = CompiledTable(
        dataset="demo",
        table_name="people",
        archive_url=ARCHIVE_URL,
        archive_member_pattern=r"/people\.csv$",
    )

    gateway = CompiledDatasetGateway(ctx)
    df = await gateway.read_table(table)

    assert df["name"][0] == "Ada"


@pytest.mark.asyncio
async def test_compiled_gateway_concatenates_all_matching_archive_shards(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("source/data/people-0.csv", "id,name,score\n1,Ada,5.0\n")
        archive.writestr("source/data/people-1.csv", "id,name,score\n2,Grace,10.5\n")
        archive.writestr("source/data/notes.txt", "ignore\n")

    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=buffer.getvalue())
    ctx = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))
    table = CompiledTable(
        dataset="demo",
        table_name="people",
        archive_url=ARCHIVE_URL,
        archive_member_pattern=r"/people.*\.csv$",
    )

    gateway = CompiledDatasetGateway(ctx)
    df = await gateway.read_table(table)

    assert df["name"].to_list() == ["Ada", "Grace"]
    assert df["score"].to_list() == [5.0, 10.5]


def test_write_bytes_atomic_cleanup_on_error(tmp_path: Path) -> None:
    from unittest.mock import patch

    from polars_baseball._storage_primitives import atomic_write_bytes

    target_file = tmp_path / "target.txt"

    with patch.object(Path, "write_bytes", side_effect=OSError("Disk full")):
        with pytest.raises(OSError, match="Disk full"):
            atomic_write_bytes(target_file, b"some raw bytes")

    assert not target_file.exists()
    tmp_files = list(tmp_path.glob("*.tmp"))
    assert len(tmp_files) == 0


@pytest.mark.asyncio
async def test_compiled_gateway_corrupted_archive_raises_upstream_data_corrupted_error(tmp_path: Path) -> None:
    from polars_baseball.exceptions import UpstreamDataCorruptedError

    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=b"not a valid zip file binary stream")
    ctx = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))
    table = CompiledTable(
        dataset="demo",
        table_name="data/table",
        archive_url=ARCHIVE_URL,
        archive_member="source/data/table.csv",
    )

    gateway = CompiledDatasetGateway(ctx)
    with pytest.raises(UpstreamDataCorruptedError, match="Bad zip file"):
        await gateway.read_table(table)


@pytest.mark.asyncio
async def test_compiled_gateway_rejects_oversized_zip_member(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import polars_baseball.gateways.compiled as compiled_mod
    from polars_baseball.exceptions import UpstreamDataCorruptedError

    monkeypatch.setattr(compiled_mod, "MAX_ZIP_MEMBER_BYTES", 32)
    payload = "id,name\n" + ("1,Ada\n" * 20)
    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=_archive(payload))
    ctx = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))
    table = CompiledTable(
        dataset="demo",
        table_name="data/table",
        archive_url=ARCHIVE_URL,
        archive_member="source/data/table.csv",
    )

    gateway = CompiledDatasetGateway(ctx)
    with pytest.raises(UpstreamDataCorruptedError, match="exceeds maximum allowed uncompressed size"):
        await gateway.read_table(table)


@pytest.mark.asyncio
async def test_compiled_gateway_projects_requested_columns_with_header_intersection(tmp_path: Path) -> None:
    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=_archive("id,name,extra_a,extra_b\n1,Ada,x,y\n"))
    ctx = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))
    table = CompiledTable(
        dataset="demo",
        table_name="data/projected",
        archive_url=ARCHIVE_URL,
        archive_member="source/data/table.csv",
        columns=("name", "missing_col"),
    )

    gateway = CompiledDatasetGateway(ctx)
    df = await gateway.read_table(table)

    assert df.columns == ["name"]
    assert df["name"].to_list() == ["Ada"]


@pytest.mark.asyncio
async def test_compiled_gateway_returns_empty_df_when_no_requested_columns_match(tmp_path: Path) -> None:
    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=_archive("id,name\n1,Ada\n"))
    ctx = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))
    table = CompiledTable(
        dataset="demo",
        table_name="data/empty_proj",
        archive_url=ARCHIVE_URL,
        archive_member="source/data/table.csv",
        columns=("nonexistent_a", "nonexistent_b"),
    )

    gateway = CompiledDatasetGateway(ctx)
    df = await gateway.read_table(table)

    assert df.is_empty()


@pytest.mark.asyncio
async def test_compiled_gateway_applies_shard_filter_and_handles_empty_shards(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("source/data/people-0.csv", "id,name,keep\n1,Minor,0\n")
        archive.writestr("source/data/people-1.csv", "id,name,keep\n2,Major,1\n3,Other,0\n")

    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=buffer.getvalue())
    ctx = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))
    table = CompiledTable(
        dataset="demo",
        table_name="people_filtered",
        archive_url=ARCHIVE_URL,
        archive_member_pattern=r"/people.*\.csv$",
        columns=("name", "keep"),
        shard_filter=lambda frame: frame.filter(pl.col("keep") == 1),
    )

    gateway = CompiledDatasetGateway(ctx)
    df = await gateway.read_table(table)

    assert df.columns == ["name", "keep"]
    assert df["name"].to_list() == ["Major"]


@pytest.mark.asyncio
async def test_compiled_gateway_returns_empty_df_when_all_shards_filtered_out(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("source/data/people-0.csv", "id,keep\n1,0\n")
        archive.writestr("source/data/people-1.csv", "id,keep\n2,0\n")

    mock_http = MagicMock()
    mock_http.get_bytes = AsyncMock(return_value=buffer.getvalue())
    ctx = BaseballClient(http=mock_http, cache=FileCacheAdapter(tmp_path))
    table = CompiledTable(
        dataset="demo",
        table_name="people_all_filtered",
        archive_url=ARCHIVE_URL,
        archive_member_pattern=r"/people.*\.csv$",
        shard_filter=lambda frame: frame.filter(pl.col("keep") == 1),
    )

    gateway = CompiledDatasetGateway(ctx)
    df = await gateway.read_table(table)

    assert df.is_empty()
    assert df.columns == ["id", "keep"]
