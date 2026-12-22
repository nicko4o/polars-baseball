from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from polars_baseball import (
    BaseballClient,
    CacheAdapter,
    FileCacheAdapter,
    HttpClient,
    InvalidParameterError,
    NullCacheAdapter,
)
from polars_baseball.bref import BRefClient
from polars_baseball.fangraphs import FanGraphsClient
from polars_baseball.lahman import LahmanClient
from polars_baseball.lookup import LookupClient
from polars_baseball.mlb import MlbClient
from polars_baseball.retrosheet import RetrosheetClient
from polars_baseball.savant import SavantClient


def test_baseball_client_defaults() -> None:
    client = BaseballClient()
    assert isinstance(client.http, HttpClient)
    assert isinstance(client.cache, CacheAdapter)
    assert isinstance(client.savant, SavantClient)
    assert isinstance(client.mlb, MlbClient)
    assert isinstance(client.bref, BRefClient)
    assert isinstance(client.fangraphs, FanGraphsClient)
    assert isinstance(client.retrosheet, RetrosheetClient)
    assert isinstance(client.lahman, LahmanClient)
    assert isinstance(client.lookup, LookupClient)


def test_baseball_client_with_file_cache(tmp_path: Path) -> None:
    cache_dir = tmp_path / "lazy_client_cache"
    client = BaseballClient.with_file_cache(cache_dir, github_token="ghp_test")
    assert isinstance(client.http, HttpClient)
    assert isinstance(client.cache, FileCacheAdapter)
    assert client.cache.cache_dir == cache_dir
    assert client.github_token == "ghp_test"
    assert not cache_dir.exists()


def test_baseball_client_with_null_cache() -> None:
    client = BaseballClient.with_null_cache(github_token="ghp_null")
    assert isinstance(client.http, HttpClient)
    assert isinstance(client.cache, NullCacheAdapter)
    assert client.github_token == "ghp_null"


def test_baseball_client_injection() -> None:
    mock_http = MagicMock(spec=HttpClient)
    mock_cache = MagicMock(spec=CacheAdapter)
    client = BaseballClient(http=mock_http, cache=mock_cache)
    assert client.http is mock_http
    assert client.cache is mock_cache


def test_baseball_client_inline_http_options(tmp_path: Path) -> None:
    client = BaseballClient(
        cache_dir=tmp_path,
        timeout=12.5,
        max_retries=2,
        bref_requests_per_minute=10,
        extra_headers={"X-Custom": "1"},
    )
    assert client.http._timeout == 12.5
    assert client.http._max_retries == 2
    assert client.http._bref_delay == pytest.approx(6.0)
    assert client.http.extra_headers == {"X-Custom": "1"}
    assert client.cache.cache_dir == tmp_path


def test_baseball_client_factory_methods_forward_inline_http_options(tmp_path: Path) -> None:
    file_client = BaseballClient.with_file_cache(tmp_path, timeout=8.0, max_retries=1, bref_requests_per_minute=15)
    assert file_client.http._timeout == 8.0
    assert file_client.http._max_retries == 1
    assert file_client.http._bref_delay == pytest.approx(4.0)

    null_client = BaseballClient.with_null_cache(timeout=5.0, max_retries=0, extra_headers={"X-Test": "ok"})
    assert null_client.http._timeout == 5.0
    assert null_client.http._max_retries == 0
    assert null_client.http.extra_headers == {"X-Test": "ok"}


def test_baseball_client_rejects_conflicting_constructor_arguments(tmp_path: Path) -> None:
    with pytest.raises(InvalidParameterError, match="Cannot combine 'http' with inline HTTP options"):
        BaseballClient(http=HttpClient(), timeout=5.0)

    with pytest.raises(InvalidParameterError, match="Cannot specify both 'cache' and 'cache_dir'"):
        BaseballClient(cache=NullCacheAdapter(), cache_dir=tmp_path)


@pytest.mark.asyncio
async def test_client_close_closes_http_client() -> None:
    mock_http = AsyncMock(spec=HttpClient)
    client = BaseballClient(http=mock_http)

    await client.close()

    mock_http.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_context_manager() -> None:
    mock_http = AsyncMock(spec=HttpClient)
    async with BaseballClient(http=mock_http) as client:
        assert client.http is mock_http

    mock_http.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_context_aexit_preserves_exception() -> None:
    client = BaseballClient()
    client.http = AsyncMock()
    client.http.close.side_effect = RuntimeError("Close failed")

    with pytest.raises(ValueError, match="Original error"):
        async with client:
            raise ValueError("Original error")


@pytest.mark.asyncio
async def test_context_aexit_does_not_swallow_keyboard_interrupt() -> None:
    client = BaseballClient()
    client.http = AsyncMock()
    client.http.close.side_effect = KeyboardInterrupt()

    with pytest.raises(KeyboardInterrupt):
        async with client:
            raise ValueError("Original error")
