"""Base class for external data source gateways."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from datetime import timedelta
from typing import TYPE_CHECKING, Final, TypeVar

import polars as pl

from polars_baseball._cache import generate_cache_key
from polars_baseball.exceptions import UpstreamUnavailableError

if TYPE_CHECKING:
    from polars_baseball.client import BaseballClient

# Payload length (bytes for raw bytes, characters for str) above which parsing offloads to a worker thread.
_PARSER_OFFLOAD_THRESHOLD: Final[int] = 64 * 1024

_RawT = TypeVar("_RawT", str, bytes)


async def _run_parser(parser: Callable[[_RawT], pl.DataFrame], raw: _RawT) -> pl.DataFrame:
    if len(raw) >= _PARSER_OFFLOAD_THRESHOLD:
        return await asyncio.to_thread(parser, raw)
    return parser(raw)


class BaseGateway:
    """Base gateway handling common HTTP fetch, caching, and parsing lifecycles."""

    def __init__(self, client: BaseballClient) -> None:
        self._client = client

    @property
    def _context(self) -> BaseballClient:
        return self._client

    async def _fetch_cached_parsed(
        self,
        url: str,
        params: Mapping[str, object] | None,
        fetcher: Callable[..., Awaitable[_RawT]],
        parser: Callable[[_RawT], pl.DataFrame],
        *,
        headers: Mapping[str, str] | None = None,
        use_cache: bool = True,
        max_age: timedelta | None = None,
        force_update: bool = False,
        error_msg: str = "Upstream service returned empty response.",
        cache_key: str | None = None,
    ) -> pl.DataFrame:
        key = cache_key or generate_cache_key(url, params)

        async def _fetch_and_parse() -> pl.DataFrame:
            kwargs = {"headers": headers} if headers is not None else {}
            raw = await fetcher(url, params=params, **kwargs)
            if not raw:
                raise UpstreamUnavailableError(error_msg)
            return await _run_parser(parser, raw)

        if not use_cache:
            return await _fetch_and_parse()

        return await self._client.cache.get_or_fetch(
            key,
            _fetch_and_parse,
            max_age=max_age,
            force_update=force_update,
        )

    async def _fetch_cached_df(
        self,
        url: str,
        params: Mapping[str, object] | None,
        parser: Callable[[str], pl.DataFrame],
        *,
        headers: Mapping[str, str] | None = None,
        use_cache: bool = True,
        max_age: timedelta | None = None,
        force_update: bool = False,
        error_msg: str = "Upstream service returned empty response.",
        cache_key: str | None = None,
    ) -> pl.DataFrame:
        return await self._fetch_cached_parsed(
            url,
            params,
            self._client.http.get_text,
            parser,
            headers=headers,
            use_cache=use_cache,
            max_age=max_age,
            force_update=force_update,
            error_msg=error_msg,
            cache_key=cache_key,
        )

    async def _fetch_cached_bytes_df(
        self,
        url: str,
        params: Mapping[str, object] | None,
        parser: Callable[[bytes], pl.DataFrame],
        *,
        headers: Mapping[str, str] | None = None,
        use_cache: bool = True,
        max_age: timedelta | None = None,
        force_update: bool = False,
        error_msg: str = "Upstream service returned empty response.",
        cache_key: str | None = None,
    ) -> pl.DataFrame:
        return await self._fetch_cached_parsed(
            url,
            params,
            self._client.http.get_bytes,
            parser,
            headers=headers,
            use_cache=use_cache,
            max_age=max_age,
            force_update=force_update,
            error_msg=error_msg,
            cache_key=cache_key,
        )

    async def _fetch_cached_raw(
        self,
        url: str,
        params: Mapping[str, object] | None = None,
        *,
        headers: Mapping[str, str] | None = None,
        use_cache: bool = True,
        max_age: timedelta | None = None,
        force_update: bool = False,
        error_msg: str = "Upstream service returned empty response.",
        cache_key: str | None = None,
    ) -> str:
        key = cache_key or generate_cache_key(url, params)

        async def _fetch() -> str:
            kwargs = {"headers": headers} if headers is not None else {}
            raw_text = await self._client.http.get_text(url, params=params, **kwargs)
            if not raw_text:
                raise UpstreamUnavailableError(error_msg)
            return raw_text

        if not use_cache:
            return await _fetch()

        raw_bytes = await self._client.cache.get_or_fetch_raw(
            key,
            _fetch,
            max_age=max_age,
            force_update=force_update,
        )
        result = raw_bytes.decode("utf-8") if isinstance(raw_bytes, bytes) else str(raw_bytes)
        if not result:
            raise UpstreamUnavailableError(error_msg)
        return result
