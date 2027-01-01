# polars-baseball

[![PyPI version](https://img.shields.io/pypi/v/polars-baseball.svg)](https://pypi.org/project/polars-baseball/)
[![Python versions](https://img.shields.io/pypi/pyversions/polars-baseball.svg)](https://pypi.org/project/polars-baseball/)
[![CI](https://github.com/nicko4o/polars-baseball/actions/workflows/pytest.yml/badge.svg)](https://github.com/nicko4o/polars-baseball/actions)
[![Codecov](https://img.shields.io/codecov/c/github/nicko4o/polars-baseball)](https://codecov.io/gh/nicko4o/polars-baseball)
[![License](https://img.shields.io/pypi/l/polars-baseball.svg)](https://github.com/nicko4o/polars-baseball/blob/main/LICENSE)
[![Downloads](https://img.shields.io/pypi/dm/polars-baseball.svg)](https://pypi.org/project/polars-baseball/)

語言：[English](https://github.com/nicko4o/polars-baseball/blob/main/README.md) | [繁體中文](https://github.com/nicko4o/polars-baseball/blob/main/README.zh-TW.md)

`polars-baseball` 是以 Polars 為核心、支援非同步（async-first）且具備完整型別標註的 Python 棒球資料擷取套件，直接將 Statcast、Baseball Savant、FanGraphs、Baseball Reference、Lahman、Retrosheet 與 MLB Stats API 資料轉為 `polars.DataFrame`，省去先經過 pandas 轉換的步驟。

## 核心設計

所有公開網路資料擷取 API 皆為 `async def`，預設回傳 `polars.DataFrame`（特定端點如 `bref.splits()` 回傳 `BRefSplits`、`savant.scan_statcast()` 回傳 `pl.LazyFrame`）。透過 `BaseballClient` 可集中管理 HTTP 連線池、重試次數、請求頻率限制（`HttpClient`）以及本地 Parquet 快取，統一存取 7 大資料源（`savant`、`fangraphs`、`bref`、`mlb`、`retrosheet`、`lahman`、`lookup`）。

## 支援資料源

| 資料源 | Client 命名空間 | 涵蓋內容 |
| --- | --- | --- |
| Baseball Savant / Statcast | `client.savant` | 逐球 Statcast 資料、排行榜、球場因子、分區 Parquet 同步 |
| MLB Stats API | `client.mlb` | 賽程、名單、Boxscore、逐球文字轉播、戰績、選秀、Film Room |
| FanGraphs | `client.fangraphs` | 打擊／投球／守備／團隊排行榜、合約與薪資結構 |
| Baseball Reference | `client.bref` | 每日 bWAR、逐場紀錄、Splits (`BRefSplits`) |
| Lahman | `client.lahman` | MLB 歷史打擊、投球、守備、球隊與獎項資料表 |
| Retrosheet | `client.retrosheet` | 事件檔、賽季與季後賽紀錄、名單與賽程 |
| 球員與球隊 ID 查詢 | `client.lookup` | Chadwick register 跨平台 ID 對照（MLBAM、FanGraphs、BRef、Retrosheet） |

## 安裝

```bash
pip install polars-baseball
```

本地開發：

```bash
git clone https://github.com/nicko4o/polars-baseball
cd polars-baseball
uv sync --all-extras
```

## 快速開始

```python
import asyncio
import polars as pl
from polars_baseball import BaseballClient


async def main() -> None:
    async with BaseballClient() as client:
        df = await client.savant.pitcher(
            start_date="2026-06-01",
            end_date="2026-06-01",
            # 不知道 ID 可用 await client.lookup.playerid_lookup("Judge", "Aaron") 查詢
            player_id=506433,
        )
        summary = df.group_by("pitch_type").agg(
            pl.col("release_speed").mean().alias("mean_speed"),
            pl.len().alias("pitch_count"),
        )
        print(summary.sort("pitch_count", descending=True))


if __name__ == "__main__":
    asyncio.run(main())
```

可執行範例放在 [`examples/`](https://github.com/nicko4o/polars-baseball/tree/main/examples)，互動式 Jupyter notebooks 放在 [`notebooks/`](https://github.com/nicko4o/polars-baseball/tree/main/notebooks)：

- [`examples/statcast_pitch_mix.py`](https://github.com/nicko4o/polars-baseball/blob/main/examples/statcast_pitch_mix.py) / [`notebooks/statcast_pitch_mix_demo.ipynb`](https://github.com/nicko4o/polars-baseball/blob/main/notebooks/statcast_pitch_mix_demo.ipynb)
- [`examples/fangraphs_leaderboard.py`](https://github.com/nicko4o/polars-baseball/blob/main/examples/fangraphs_leaderboard.py) / [`notebooks/fangraphs_leaderboard_demo.ipynb`](https://github.com/nicko4o/polars-baseball/blob/main/notebooks/fangraphs_leaderboard_demo.ipynb)
- [`examples/mlb_schedule.py`](https://github.com/nicko4o/polars-baseball/blob/main/examples/mlb_schedule.py) / [`notebooks/mlb_schedule_demo.ipynb`](https://github.com/nicko4o/polars-baseball/blob/main/notebooks/mlb_schedule_demo.ipynb)

## Web 服務與高並行

長駐服務應在應用程式生命週期內共用單一 `BaseballClient`：

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
import polars_baseball as pb


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with pb.BaseballClient() as client:
        app.state.pb_client = client
        yield


app = FastAPI(lifespan=lifespan)


@app.get("/statcast")
async def get_statcast() -> dict[str, int]:
    client: pb.BaseballClient = app.state.pb_client
    df = await client.savant.statcast(start_date="2026-06-01", end_date="2026-06-02")
    return {"rows": df.height}
```

## 效能基準測試 (Benchmark)

以下為 `polars-baseball 0.31.3`（`polars 1.42.1`）與 `pybaseball 2.2.7` 在 Python 3.11.15（Linux x86_64）執行 3 次取中位數之實測對比：

| Scenario | Rows | polars-baseball Time | pybaseball Time | Speedup | polars-baseball Peak RSS (Δ) | pybaseball Peak RSS (Δ) | polars-baseball DF | pybaseball DF |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Statcast 7d (cold) | 26,073 | 2.64s | 2.54s | **0.96x** | 258.5 MiB (+197.7) | 447.0 MiB (+272.0) | 21.2 MiB | 28.8 MiB |
| Statcast 7d (warm cache) | 26,073 | 0.04s | 0.15s | **4.33x** | 174.1 MiB (+113.3) | 399.4 MiB (+224.4) | 21.2 MiB | 28.8 MiB |
| Statcast 14d (cold) | 53,646 | 5.08s | 5.06s | **1.00x** | 381.6 MiB (+320.8) | 788.0 MiB (+612.8) | 43.7 MiB | 59.3 MiB |
| Statcast Batter 2024 (Ohtani) | 2,914 | 0.38s | 0.34s | **0.90x** | 135.9 MiB (+75.0) | 198.0 MiB (+22.5) | 2.4 MiB | 2.9 MiB |
| Chadwick Register (full) | 26,185 | 5.11s | 6.48s | **1.27x** | 158.4 MiB (+97.5) | 587.2 MiB (+411.8) | 1.5 MiB | 2.3 MiB |

冷啟動抓取時間主要受限於 Baseball Savant 上游網路回應；在記憶體與快取表現上，`polars-baseball` 於多日 Statcast 與 Chadwick Register 情境可降低 42%–73% 峰值 OS 記憶體（Peak RSS），本機 Parquet 熱快取讀取速度則快 4.3 倍。

重現上述對比或執行內部效能回歸測試：

```bash
uv run --with pybaseball python benchmarks/compare_pybaseball.py --runs 3
python -m benchmarks run list
python -m benchmarks run statcast_7day_cold [--baseline] [--fail-if-regression]
```

## 文件與專案治理

- [文件首頁與 API 索引](https://nicko4o.github.io/polars-baseball/)
- [維護者指南](https://github.com/nicko4o/polars-baseball/blob/main/docs/MAINTAINING.md)
- [貢獻指南](https://github.com/nicko4o/polars-baseball/blob/main/.github/CONTRIBUTING.md) · [資安漏洞通報政策](https://github.com/nicko4o/polars-baseball/blob/main/.github/SECURITY.md)

## 資料來源聲明與防爬蟲限制

`polars-baseball` 不主張任何上游資料來源之所有權：

- Retrosheet：The information used here was obtained free of charge from and is copyrighted by Retrosheet（[www.retrosheet.org](https://www.retrosheet.org)）。
- Statcast 與 MLB Stats API 資料由 Major League Baseball / Baseball Savant 提供。
- FanGraphs 與 Baseball Reference 仰賴網頁擷取且受 Cloudflare Turnstile 與嚴格頻率限制保護，存取屬於盡力而為（Best-Effort）。請透過 `BaseballClient(bref_requests_per_minute=10, extra_headers={"Cookie": "..."})` 設定頻率限制與通關 Cookie（或設定 `CF_CLEARANCE` / `CF_COOKIE` 環境變數），或善用本地 Parquet 快取。
- Lahman 資料集為 Sean Lahman 維護之 Lahman's Baseball Database。

## 引用與授權

學術或專案引用請參考 [`CITATION.cff`](https://github.com/nicko4o/polars-baseball/blob/main/CITATION.cff)。本專案由 Nick 建立與維護，採用 [MIT License](https://github.com/nicko4o/polars-baseball/blob/main/LICENSE) 授權。
