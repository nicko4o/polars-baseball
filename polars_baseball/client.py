from __future__ import annotations

import logging
from collections.abc import Mapping
from pathlib import Path

from polars_baseball._cache import CacheAdapter, FileCacheAdapter, NullCacheAdapter
from polars_baseball._client import HttpClient
from polars_baseball._config import _resolve_default_cache_dir
from polars_baseball.bref import BRefClient
from polars_baseball.exceptions import InvalidParameterError
from polars_baseball.fangraphs import FanGraphsClient
from polars_baseball.lahman import LahmanClient
from polars_baseball.lookup import LookupClient
from polars_baseball.mlb import MlbClient
from polars_baseball.retrosheet import RetrosheetClient
from polars_baseball.savant import SavantClient

logger = logging.getLogger("polars_baseball")


def _resolve_http_client(
    *,
    http: HttpClient | None,
    timeout: float | None,
    max_retries: int | None,
    bref_requests_per_minute: int | None,
    extra_headers: Mapping[str, str] | None,
) -> HttpClient:
    has_inline_http_opts = any(
        opt is not None for opt in (timeout, max_retries, bref_requests_per_minute, extra_headers)
    )
    if http is not None:
        if has_inline_http_opts:
            raise InvalidParameterError(
                "Cannot combine 'http' with inline HTTP options "
                "(timeout, max_retries, bref_requests_per_minute, extra_headers)."
            )
        return http
    return HttpClient(
        bref_requests_per_minute=bref_requests_per_minute,
        extra_headers=extra_headers,
        max_retries=max_retries,
        timeout=timeout,
    )


class BaseballClient:
    """Manage HTTP transport sessions, local caching, and provider namespaces.

    Note:
        - Raises ``InvalidParameterError`` if ``cache`` and ``cache_dir`` are both provided,
          or if ``http`` is combined with inline HTTP options (``timeout``, ``max_retries``,
          ``bref_requests_per_minute``, ``extra_headers``).
    """

    def __init__(
        self,
        *,
        http: HttpClient | None = None,
        cache: CacheAdapter | None = None,
        cache_dir: Path | None = None,
        github_token: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        bref_requests_per_minute: int | None = None,
        extra_headers: Mapping[str, str] | None = None,
    ) -> None:
        if cache is not None and cache_dir is not None:
            raise InvalidParameterError("Cannot specify both 'cache' and 'cache_dir'.")
        self.http: HttpClient = _resolve_http_client(
            http=http,
            timeout=timeout,
            max_retries=max_retries,
            bref_requests_per_minute=bref_requests_per_minute,
            extra_headers=extra_headers,
        )
        if cache is not None:
            self.cache: CacheAdapter = cache
        elif cache_dir is not None:
            self.cache = FileCacheAdapter(cache_dir)
        else:
            self.cache = FileCacheAdapter(_resolve_default_cache_dir())
        self.github_token: str | None = github_token

        self.savant: SavantClient = SavantClient(self)
        self.mlb: MlbClient = MlbClient(self)
        self.bref: BRefClient = BRefClient(self)
        self.fangraphs: FanGraphsClient = FanGraphsClient(self)
        self.retrosheet: RetrosheetClient = RetrosheetClient(self)
        self.lahman: LahmanClient = LahmanClient(self)
        self.lookup: LookupClient = LookupClient(self)

    @classmethod
    def with_file_cache(
        cls,
        cache_dir: Path,
        *,
        http: HttpClient | None = None,
        github_token: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        bref_requests_per_minute: int | None = None,
        extra_headers: Mapping[str, str] | None = None,
    ) -> BaseballClient:
        """Create a client backed by a Parquet file cache at ``cache_dir``.

        Note:
            - Raises ``InvalidParameterError`` if ``http`` is combined with inline HTTP options.
        """
        return cls(
            http=http,
            cache=FileCacheAdapter(cache_dir),
            github_token=github_token,
            timeout=timeout,
            max_retries=max_retries,
            bref_requests_per_minute=bref_requests_per_minute,
            extra_headers=extra_headers,
        )

    @classmethod
    def with_null_cache(
        cls,
        *,
        http: HttpClient | None = None,
        github_token: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        bref_requests_per_minute: int | None = None,
        extra_headers: Mapping[str, str] | None = None,
    ) -> BaseballClient:
        """Create a client with caching disabled.

        Note:
            - Raises ``InvalidParameterError`` if ``http`` is combined with inline HTTP options.
        """
        return cls(
            http=http,
            cache=NullCacheAdapter(),
            github_token=github_token,
            timeout=timeout,
            max_retries=max_retries,
            bref_requests_per_minute=bref_requests_per_minute,
            extra_headers=extra_headers,
        )

    async def __aenter__(self) -> BaseballClient:
        return self

    async def __aexit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc_val: BaseException | None,
        _exc_tb: object | None,
    ) -> None:
        try:
            await self.close()
        except Exception as close_exc:
            if _exc_val is not None:
                logger.warning("Error closing BaseballClient during exception cleanup: %s", close_exc)
            else:
                raise

    async def close(self) -> None:
        """Close underlying HTTP transport sessions.

        Note:
            - ``aclose`` is an alias to this method for compatibility with ``contextlib.aclosing``.
        """
        await self.http.close()

    aclose = close
