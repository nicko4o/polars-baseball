from __future__ import annotations

import asyncio
import threading
import unicodedata
from collections.abc import Awaitable, Callable
from difflib import get_close_matches
from typing import TYPE_CHECKING

import polars as pl

from polars_baseball._concurrency import LoopBoundLockRegistry
from polars_baseball._config import (
    FUZZY_FALLBACK_MIN_RESULTS,
    FUZZY_MATCH_CUTOFF,
    FUZZY_MATCH_LIMIT,
    FUZZY_MIN_SIZE_FOR_FILTER,
    FUZZY_NAME_LENGTH_TOLERANCE,
)
from polars_baseball.enums.player import KeyType
from polars_baseball.exceptions import InvalidParameterError

if TYPE_CHECKING:
    from polars_baseball.client import BaseballClient

LookupTableLoader = Callable[["BaseballClient | None"], Awaitable[pl.DataFrame]]
PlayerId = int | str
_NORMALIZED_LAST_COLUMN = "name_last_normalized"
_NORMALIZED_FIRST_COLUMN = "name_first_normalized"
_NORMALIZED_COLUMNS = (_NORMALIZED_LAST_COLUMN, _NORMALIZED_FIRST_COLUMN)


def normalize_accents(value: str) -> str:
    """Remove Unicode combining marks from a player name."""
    if not value:
        return ""
    return "".join(c for c in unicodedata.normalize("NFD", value) if unicodedata.category(c) != "Mn")


def _without_normalized_names(table: pl.DataFrame) -> pl.DataFrame:
    return table.drop(*_NORMALIZED_COLUMNS)


def _fuzzy_candidates(last: str, table: pl.DataFrame, last_column: str = "name_last") -> pl.DataFrame:
    if table.height <= FUZZY_MIN_SIZE_FOR_FILTER:
        return table
    last_length = len(last)
    candidates = table.filter(
        (pl.col(last_column).str.len_chars() >= max(1, last_length - FUZZY_NAME_LENGTH_TOLERANCE))
        & (pl.col(last_column).str.len_chars() <= last_length + FUZZY_NAME_LENGTH_TOLERANCE)
    )
    return table if candidates.height < FUZZY_FALLBACK_MIN_RESULTS else candidates


def get_closest_names(
    last: str,
    first: str,
    table: pl.DataFrame,
    last_column: str = "name_last",
    first_column: str = "name_first",
) -> pl.DataFrame:
    """Return fuzzy name matches from a normalized player lookup table."""
    filled = table.with_columns(
        chadwick_name=pl.col(first_column).fill_null("") + " " + pl.col(last_column).fill_null("")
    )
    candidates = _fuzzy_candidates(last, filled, last_column)
    matches = get_close_matches(
        f"{first} {last}",
        candidates["chadwick_name"].to_list(),
        n=FUZZY_MATCH_LIMIT,
        cutoff=FUZZY_MATCH_CUTOFF,
    )
    return candidates.filter(pl.col("chadwick_name").is_in(matches)).drop("chadwick_name")


class PlayerLookupService:
    def __init__(self, load_table: LookupTableLoader) -> None:
        self._load_table = load_table
        self.table: pl.DataFrame | None = None
        self._lock_registry = LoopBoundLockRegistry()
        self._meta_lock = threading.Lock()

    def reset(self) -> None:
        """Reset cached player lookup table in memory."""
        with self._meta_lock:
            self.table = None
            self._lock_registry = LoopBoundLockRegistry()

    def _get_lock(self) -> asyncio.Lock:
        return self._lock_registry.get_lock("player_lookup_table")

    async def _ensure_table(self, client: BaseballClient | None = None) -> pl.DataFrame:
        if self.table is not None:
            return self.table
        async with self._get_lock():
            if self.table is not None:
                return self.table
            table = await self._load_table(client)
            self.table = table.with_columns(
                pl.col("name_last")
                .str.normalize("NFD")
                .str.replace_all(r"[\u0300-\u036f]", "")
                .alias(_NORMALIZED_LAST_COLUMN),
                pl.col("name_first")
                .str.normalize("NFD")
                .str.replace_all(r"[\u0300-\u036f]", "")
                .alias(_NORMALIZED_FIRST_COLUMN),
            )
            return self.table

    async def search(
        self,
        last: str,
        first: str | None = None,
        ignore_accents: bool = False,
        client: BaseballClient | None = None,
    ) -> pl.DataFrame:
        last_clean = last.lower()
        first_clean = first.lower() if first else None
        table = await self._ensure_table(client)
        last_column = "name_last"
        first_column = "name_first"
        if ignore_accents:
            last_clean = normalize_accents(last_clean)
            first_clean = normalize_accents(first_clean) if first_clean else None
            last_column = _NORMALIZED_LAST_COLUMN
            first_column = _NORMALIZED_FIRST_COLUMN
        predicate = pl.col(last_column) == last_clean
        if first_clean is not None:
            predicate &= pl.col(first_column) == first_clean
        results = table.filter(predicate)
        return _without_normalized_names(results)

    async def suggest(
        self,
        last: str,
        first: str | None = None,
        ignore_accents: bool = False,
        client: BaseballClient | None = None,
    ) -> pl.DataFrame:
        last_clean = last.lower()
        first_clean = first.lower() if first else None
        table = await self._ensure_table(client)
        last_column = "name_last"
        first_column = "name_first"
        if ignore_accents:
            last_clean = normalize_accents(last_clean)
            first_clean = normalize_accents(first_clean) if first_clean else None
            last_column = _NORMALIZED_LAST_COLUMN
            first_column = _NORMALIZED_FIRST_COLUMN
        matches = await asyncio.to_thread(
            get_closest_names, last_clean, first_clean or "", table, last_column, first_column
        )
        return _without_normalized_names(matches)

    async def search_list(
        self,
        players: list[tuple[str, str]],
        client: BaseballClient | None = None,
    ) -> pl.DataFrame:
        table = await self._ensure_table(client)
        if not players:
            return _without_normalized_names(table.clear())
        keys = [f"{last.lower()}|{first.lower()}" for last, first in players]
        results = table.filter((pl.col("name_last") + "|" + pl.col("name_first")).is_in(keys))
        return _without_normalized_names(results)

    async def reverse_lookup(
        self,
        player_ids: list[PlayerId],
        key_type: KeyType = KeyType.MLBAM,
        client: BaseballClient | None = None,
    ) -> pl.DataFrame:
        if not isinstance(key_type, KeyType):
            raise InvalidParameterError("key_type must be a KeyType enum value.")
        key = f"key_{key_type.value}"
        ids: list[PlayerId]
        if key_type in (KeyType.MLBAM, KeyType.FANGRAPHS):
            try:
                ids = [int(player_id) for player_id in player_ids]
            except ValueError as e:
                raise InvalidParameterError(f"Invalid integer player ID for {key_type.value}: {e}") from e
        else:
            ids = [str(player_id) for player_id in player_ids]
        results = (await self._ensure_table(client)).filter(pl.col(key).is_in(ids))
        return _without_normalized_names(results)
