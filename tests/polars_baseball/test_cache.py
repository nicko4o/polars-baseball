import asyncio
import gc
import hashlib
import json
import os
import subprocess
import sys
import threading
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import polars as pl
import pytest

from polars_baseball._cache import (
    _IN_FLIGHT_REGISTRY,
    FileCacheAdapter,
    NullCacheAdapter,
    _in_flight_lock_for,
    generate_cache_key,
)


def test_generate_cache_key() -> None:
    url = "https://example.com/api"
    params = {"a": "1", "b": 2}

    key1 = generate_cache_key(url, params)
    key2 = generate_cache_key(url, {"b": 2, "a": "1"})

    assert key1 == key2
    assert isinstance(key1, str)
    assert len(key1) == 32


def test_import_does_not_create_default_cache_directory(tmp_path: Path) -> None:
    env = os.environ.copy()
    env["HOME"] = str(tmp_path)
    env.pop("POLARS_BASEBALL_CACHE_DIR", None)
    env.pop("XDG_CACHE_HOME", None)

    subprocess.run([sys.executable, "-c", "import polars_baseball"], check=True, env=env)

    assert not (tmp_path / ".cache" / "polars_baseball").exists()
    assert not (tmp_path / ".polars_baseball").exists()


def test_resolve_default_cache_dir_with_env_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from polars_baseball._config import _resolve_default_cache_dir

    custom_dir = tmp_path / "custom_cache"
    monkeypatch.setenv("POLARS_BASEBALL_CACHE_DIR", str(custom_dir))
    assert _resolve_default_cache_dir() == custom_dir


def test_resolve_default_cache_dir_with_xdg_cache_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from polars_baseball._config import _resolve_default_cache_dir

    xdg_dir = tmp_path / "xdg_cache"
    monkeypatch.delenv("POLARS_BASEBALL_CACHE_DIR", raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_CACHE_HOME", str(xdg_dir))
    assert _resolve_default_cache_dir() == xdg_dir / "polars_baseball"


def test_resolve_default_cache_dir_fallback_default(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from polars_baseball._config import _resolve_default_cache_dir

    monkeypatch.delenv("POLARS_BASEBALL_CACHE_DIR", raising=False)
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert _resolve_default_cache_dir() == tmp_path / ".cache" / "polars_baseball"


def test_resolve_default_cache_dir_windows(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from polars_baseball._config import _resolve_default_cache_dir

    local_appdata = tmp_path / "AppData" / "Local"
    monkeypatch.delenv("POLARS_BASEBALL_CACHE_DIR", raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(local_appdata))
    assert _resolve_default_cache_dir() == local_appdata / "polars_baseball"


def test_cache_key_includes_schema_version() -> None:
    from polars_baseball._config import CACHE_SCHEMA_VERSION

    url = "https://example.com/api"
    params = {"season": 2026}
    legacy_params = json.dumps(sorted((key, str(value)) for key, value in params.items()))
    legacy_key = hashlib.md5(f"{url}?{legacy_params}".encode()).hexdigest()

    assert CACHE_SCHEMA_VERSION == 2
    assert generate_cache_key(url, params) != legacy_key


def test_file_cache_adapter_get_set(tmp_path: Path) -> None:
    adapter = FileCacheAdapter(cache_dir=tmp_path)
    key = "test_key"

    df = pl.DataFrame({"col1": [1, 2], "col2": ["a", "b"]})

    assert adapter.get(key) is None

    adapter.set(key, df)

    cached_df = adapter.get(key)
    assert cached_df is not None
    assert cached_df.equals(df)

    adapter.clear()
    assert adapter.get(key) is None


def test_null_cache_adapter_never_stores_values() -> None:
    adapter = NullCacheAdapter()
    df = pl.DataFrame({"col1": [1]})

    adapter.set("key", df)

    assert adapter.get("key") is None


@pytest.mark.asyncio
async def test_null_cache_get_or_fetch_runs_every_time() -> None:
    adapter = NullCacheAdapter()
    calls = 0

    async def fetch() -> pl.DataFrame:
        nonlocal calls
        calls += 1
        return pl.DataFrame({"value": [calls]})

    first = await adapter.get_or_fetch("key", fetch)
    second = await adapter.get_or_fetch("key", fetch)

    assert first["value"][0] == 1
    assert second["value"][0] == 2
    assert calls == 2


def test_file_cache_adapter_concurrent_same_key_writes(tmp_path: Path) -> None:
    adapter = FileCacheAdapter(cache_dir=tmp_path)
    key = "shared-key"
    left = pl.DataFrame({"value": [1, 2, 3]})
    right = pl.DataFrame({"value": [4, 5, 6]})
    threads = [
        threading.Thread(target=adapter.set, args=(key, left)),
        threading.Thread(target=adapter.set, args=(key, right)),
    ]

    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5)

    cached_df = adapter.get(key)

    assert all(not thread.is_alive() for thread in threads)
    assert cached_df is not None
    assert cached_df.equals(left) or cached_df.equals(right)
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.asyncio
async def test_file_cache_coalesces_concurrent_misses(tmp_path: Path) -> None:
    calls = 0
    adapter = FileCacheAdapter(cache_dir=tmp_path)

    async def fetch() -> pl.DataFrame:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.01)
        return pl.DataFrame({"value": [calls]})

    results = await asyncio.gather(
        adapter.get_or_fetch("shared-key", fetch),
        adapter.get_or_fetch("shared-key", fetch),
        adapter.get_or_fetch("shared-key", fetch),
    )

    assert calls == 1
    assert all(result.equals(results[0]) for result in results)


@pytest.mark.asyncio
async def test_in_flight_lock_registry_releases_unused_lock() -> None:
    cache = object()
    key = f"released-lock-{id(cache)}"
    lock = _in_flight_lock_for(cache, key)
    assert lock is not None

    del lock
    gc.collect()

    assert all(key not in composite_key for composite_key in _IN_FLIGHT_REGISTRY._active_keys())


@pytest.mark.asyncio
async def test_file_cache_checks_cache_before_lock(tmp_path: Path) -> None:
    """Cache hits must return before acquiring the in-flight asyncio.Lock."""
    adapter = FileCacheAdapter(cache_dir=tmp_path)

    async def fetch() -> pl.DataFrame:
        return pl.DataFrame({"value": [1]})

    await adapter.get_or_fetch("pre-lock-check-key", fetch)

    with patch("polars_baseball._cache._in_flight_lock_for", wraps=_in_flight_lock_for) as mock_lock:
        df = await adapter.get_or_fetch("pre-lock-check-key", fetch)

    assert df["value"][0] == 1
    assert mock_lock.call_count == 0, "Lock was acquired before cache check (pre-lock fast path missing)"


def test_file_cache_adapter_set_os_error_cleanup(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """When FileCacheAdapter.set encounters an OSError, it should clean up tmp files and log warning without permanently disabling the cache."""
    adapter = FileCacheAdapter(cache_dir=tmp_path)
    assert not adapter._disabled
    key = "failing-key"
    df = pl.DataFrame({"a": [1]})

    with patch.object(pl.DataFrame, "write_parquet", side_effect=OSError("Disk full")):
        adapter.set(key, df)

    # Fail-open: single write failure does not permanently disable the adapter
    assert not adapter._disabled
    tmp_files = list(tmp_path.glob("*.tmp"))
    assert len(tmp_files) == 0
    assert not adapter._get_path(key).exists()
    assert "Failed to write cache entry" in caplog.text

    # Subsequent writes succeed when disk recovers
    adapter.set("another-key", df)
    assert adapter.get("another-key") is not None


def test_file_cache_clear_waits_for_concurrent_write(tmp_path: Path) -> None:
    import polars_baseball._cache as cache_module

    adapter = FileCacheAdapter(cache_dir=tmp_path)
    write_started = threading.Event()
    release_write = threading.Event()
    original_write = cache_module._write_cached_file

    def blocked_write(path: Path, value: pl.DataFrame) -> bool:
        write_started.set()
        assert release_write.wait(timeout=5)
        return original_write(path, value)

    with patch.object(cache_module, "_write_cached_file", side_effect=blocked_write):
        writer = threading.Thread(target=adapter.set, args=("race-key", pl.DataFrame({"a": [1]})))
        writer.start()
        assert write_started.wait(timeout=5)

        clearer = threading.Thread(target=adapter.clear)
        clearer.start()
        release_write.set()
        writer.join(timeout=5)
        clearer.join(timeout=5)

    assert not writer.is_alive()
    assert not clearer.is_alive()
    assert adapter.get("race-key") is None


def test_file_cache_adapter_lazy_mkdir_zero_implicit_io(tmp_path: Path) -> None:
    lazy_dir = tmp_path / "nested" / "lazy_cache"
    adapter = FileCacheAdapter(cache_dir=lazy_dir)

    assert not lazy_dir.exists()
    assert adapter.get("missing") is None
    assert not lazy_dir.exists()

    adapter.set("k", pl.DataFrame({"a": [1]}))
    assert lazy_dir.exists()
    assert adapter.get("k") is not None


def test_file_cache_adapter_mkdir_os_error_defensive(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """When FileCacheAdapter fails to mkdir on first write, it disables cache, logs warning, and does not crash."""
    read_only_dir = tmp_path / "read_only"
    adapter = FileCacheAdapter(cache_dir=read_only_dir)
    assert not adapter._disabled

    with patch.object(Path, "mkdir", side_effect=PermissionError("Read-only file system")):
        adapter.set("k", pl.DataFrame({"a": [1]}))

    assert adapter._disabled
    assert adapter.cache_dir == read_only_dir
    assert "Failed to create cache directory" in caplog.text
    assert adapter.get("k") is None
    adapter.clear()


def test_read_cache_memory_error_propagates(tmp_path: Path) -> None:
    adapter = FileCacheAdapter(cache_dir=tmp_path)
    key = "memfail-key"
    adapter.set(key, pl.DataFrame({"a": [1]}))

    with patch("polars_baseball._cache.pl.read_parquet", side_effect=MemoryError("OOM")):
        with pytest.raises(MemoryError):
            adapter.get(key)


def test_file_cache_concurrent_reads_different_keys(tmp_path: Path) -> None:
    adapter = FileCacheAdapter(cache_dir=tmp_path)
    df1 = pl.DataFrame({"k": [1]})
    df2 = pl.DataFrame({"k": [2]})
    adapter.set("k1", df1)
    adapter.set("k2", df2)

    barrier = threading.Barrier(2)
    results: dict[str, pl.DataFrame | None] = {}

    def read_key(key: str) -> None:
        barrier.wait()
        results[key] = adapter.get(key)

    t1 = threading.Thread(target=read_key, args=("k1",))
    t2 = threading.Thread(target=read_key, args=("k2",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert results["k1"] is not None and results["k1"].equals(df1)
    assert results["k2"] is not None and results["k2"].equals(df2)


def test_file_cache_adapter_raw_operations(tmp_path: Path) -> None:
    adapter = FileCacheAdapter(cache_dir=tmp_path)
    key_bytes = "raw_bytes_key"
    key_str = "raw_str_key"

    adapter.set_raw(key_bytes, b"binary payload")
    adapter.set_raw(key_str, "string payload")

    assert adapter.get_raw(key_bytes) == b"binary payload"
    assert adapter.get_raw(key_str) == b"string payload"
    assert adapter.get_raw("non_existent") is None


def test_file_cache_adapter_raw_max_age_expiration(tmp_path: Path) -> None:
    adapter = FileCacheAdapter(cache_dir=tmp_path)
    key = "expiring_key"
    adapter.set_raw(key, b"short lived")

    assert adapter.get_raw(key, max_age=timedelta(days=1)) == b"short lived"
    assert adapter.get_raw(key, max_age=timedelta(seconds=-1)) is None
    # Expired read should not delete the file to avoid evicting for callers with longer TTL
    assert adapter.get_raw(key, max_age=timedelta(days=1)) == b"short lived"


@pytest.mark.asyncio
async def test_file_cache_adapter_get_or_fetch_raw(tmp_path: Path) -> None:
    adapter = FileCacheAdapter(cache_dir=tmp_path)
    key = "fetch_raw_key"
    calls = 0

    async def fetcher() -> str:
        nonlocal calls
        calls += 1
        return "fetched content"

    res1 = await adapter.get_or_fetch_raw(key, fetcher)
    assert res1 == b"fetched content"
    assert calls == 1

    res2 = await adapter.get_or_fetch_raw(key, fetcher)
    assert res2 == b"fetched content"
    assert calls == 1  # Hit cache, fetcher not called


def test_null_cache_adapter_raw_operations() -> None:
    adapter = NullCacheAdapter()
    adapter.set_raw("k", b"val")
    assert adapter.get_raw("k") is None


def test_file_cache_adapter_key_locks_weakref_cleanup(tmp_path: Path) -> None:
    adapter = FileCacheAdapter(cache_dir=tmp_path)
    key = "temporary_key"
    lock = adapter._lock_for(key)
    assert key in adapter._key_locks
    del lock
    gc.collect()
    assert key not in adapter._key_locks


def test_file_cache_adapter_clear_empties_locks(tmp_path: Path) -> None:
    adapter = FileCacheAdapter(cache_dir=tmp_path)
    key = "cleared_key"
    _ = adapter._lock_for(key)
    adapter.clear()
    assert len(adapter._key_locks) == 0


def test_file_cache_write_failure_logs_warning_without_traceback(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    from polars_baseball._cache import _write_cached_file, _write_cached_raw_file

    with (
        patch("polars_baseball._cache.atomic_write_parquet", side_effect=OSError("Disk full")),
        patch("polars_baseball._cache.atomic_write_bytes", side_effect=OSError("Disk full")),
    ):
        success1 = _write_cached_file(tmp_path / "df.parquet", pl.DataFrame({"a": [1]}))
        success2 = _write_cached_raw_file(tmp_path / "raw.bin", b"test")

    assert not success1
    assert not success2
    warnings = [r for r in caplog.records if r.levelname == "WARNING"]
    assert any("Failed to write cache entry" in r.message for r in warnings)
    assert any("Failed to write raw cache entry" in r.message for r in warnings)
    # Ensure exc_info is False/None to avoid traceback log explosion
    assert all(r.exc_info is None for r in warnings)


def test_file_cache_adapter_allows_concurrent_writes_to_distinct_keys(tmp_path: Path) -> None:
    adapter = FileCacheAdapter(cache_dir=tmp_path)
    barrier = threading.Barrier(2, timeout=2.0)
    errors: list[Exception] = []

    def _barrier_write(path: Path, value: pl.DataFrame) -> bool:
        barrier.wait()
        value.write_parquet(path)
        return True

    def _worker(key: str) -> None:
        try:
            adapter.set(key, pl.DataFrame({"k": [key]}))
        except (threading.BrokenBarrierError, OSError) as exc:
            errors.append(exc)

    with patch("polars_baseball._cache._write_cached_file", side_effect=_barrier_write):
        t1 = threading.Thread(target=_worker, args=("key_a",))
        t2 = threading.Thread(target=_worker, args=("key_b",))
        t1.start()
        t2.start()
        t1.join(timeout=5.0)
        t2.join(timeout=5.0)

    assert not errors
    assert adapter.get("key_a") is not None
    assert adapter.get("key_b") is not None
