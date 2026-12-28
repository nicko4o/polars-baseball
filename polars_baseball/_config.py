import os
import sys
from datetime import timedelta
from pathlib import Path


def _resolve_default_cache_dir() -> Path:
    if env_dir := os.getenv("POLARS_BASEBALL_CACHE_DIR"):
        return Path(env_dir)
    if sys.platform == "win32":
        local_appdata = os.getenv("LOCALAPPDATA")
        if local_appdata:
            return Path(local_appdata) / "polars_baseball"
    xdg_cache_home = os.getenv("XDG_CACHE_HOME")
    base_dir = Path(xdg_cache_home) if xdg_cache_home else Path.home() / ".cache"
    return base_dir / "polars_baseball"


DEFAULT_CACHE_DIR = _resolve_default_cache_dir()
COMPILED_DATASETS_ROOT_URL = os.getenv("POLARS_BASEBALL_DATASETS_URL", "").rstrip("/")

if COMPILED_DATASETS_ROOT_URL and not COMPILED_DATASETS_ROOT_URL.startswith(("http://", "https://")):
    raise ValueError(
        f"POLARS_BASEBALL_DATASETS_URL must start with http:// or https://, got: {COMPILED_DATASETS_ROOT_URL!r}"
    )

SAVANT_ROOT = "https://baseballsavant.mlb.com"
BREF_ROOT = "https://www.baseball-reference.com"
FG_ROOT = "https://www.fangraphs.com"
MLB_ROOT = "https://www.mlb.com"
STATS_API_ROOT = "https://statsapi.mlb.com/api/v1"
MILB_ROOT = f"{MLB_ROOT}/milb"
RETROSHEET_ROOT = "https://raw.githubusercontent.com/chadwickbureau/retrosheet"
GITHUB_ROOT = "https://github.com"
GITHUB_API_ROOT = "https://api.github.com"
CHADWICK_ORG = "chadwickbureau"

FILM_ROOM_GRAPHQL_URL = "https://fastball-gateway.mlb.com/graphql"
FILM_ROOM_SEARCH_URL = f"{MLB_ROOT}/video/search"
FORGE_CDN_BASE_URL = "https://mlb-cuts-diamond.mlb.com/FORGE"
SAVANT_STATCAST_SEARCH_URL = f"{SAVANT_ROOT}/statcast_search/csv"
SAVANT_GAMEFEED_URL = f"{SAVANT_ROOT}/gf"
FG_LEADERS_URL = f"{FG_ROOT}/leaders.aspx"
FG_SEASON_SCHEDULE_URL = f"{FG_ROOT}/api/scores/season-schedule"
FG_PAYROLL_URL_TEMPLATE = f"{FG_ROOT}/roster-resource/payroll/{{team_slug}}"
BREF_GAME_LOGS_URL = f"{BREF_ROOT}/players/gl.fcgi"
BREF_SPLITS_URL = f"{BREF_ROOT}/players/split.fcgi"
RETROSHEET_GAMELOG_URL = f"{RETROSHEET_ROOT}/master/gamelog/GL{{}}.TXT"
RETROSHEET_SEASON_GAMELOG_URL = f"{RETROSHEET_ROOT}/master/seasons/{{}}/GL{{}}.TXT"
RETROSHEET_SCHEDULE_URL = f"{RETROSHEET_ROOT}/master/seasons/{{}}/{{}}schedule.csv"
RETROSHEET_PARKID_URL = f"{RETROSHEET_ROOT}/master/reference/ballparks.csv"
RETROSHEET_ROSTER_URL = f"{RETROSHEET_ROOT}/master/seasons/{{}}/{{}}{{}}.ROS"
RETROSHEET_EVENT_URL = f"{RETROSHEET_ROOT}/master/seasons/{{}}/{{}}"

DEFAULT_TIMEOUT = 60.0
DEFAULT_MAX_RETRIES = 2
CACHE_SCHEMA_VERSION = 2
DEFAULT_STATCAST_CONCURRENCY_LIMIT = 3
DEFAULT_GAMEFEED_CONCURRENCY_LIMIT = 5


STATCAST_FIRST_YEAR: int = 2008
STATCAST_PARK_FACTORS_START_YEAR: int = 2015
STATCAST_SPRINT_SPEED_START_YEAR: int = 2015
STATCAST_BAT_TRACKING_START_YEAR: int = 2024
PROSPECT_RANKINGS_START_YEAR: int = 2011

SEASON_MID_MARCH_MONTH: int = 3
SEASON_MID_MARCH_DAY: int = 15
STATCAST_SEASON_COMPLETION_MONTH: int = 11
STATCAST_SEASON_COMPLETION_DAY: int = 1
STATCAST_INCREMENTAL_OVERLAP_DAYS: int = 2

DATE_FORMAT: str = "%Y-%m-%d"

MLB_FIRST_YEAR: int = 1876

DEFAULT_CSV_INFER_SCHEMA_LENGTH: int = 10_000

SAVANT_INVALID_PLAYER_IDS: tuple[int, ...] = (0, 999_999)

OVERSIZE_DAYS_THRESHOLD: int = 42

STATCAST_DATE_STEP: int = 5
STATCAST_ROW_LIMIT: int = 25_000

FUZZY_MIN_SIZE_FOR_FILTER: int = 1000
FUZZY_NAME_LENGTH_TOLERANCE: int = 3
FUZZY_FALLBACK_MIN_RESULTS: int = 5
FUZZY_MATCH_LIMIT: int = 5
FUZZY_MATCH_CUTOFF: float = 0.5

FG_MAX_RESULTS: int = 1_000_000
FG_ACTIVE_SEASON_CACHE_TTL: timedelta = timedelta(days=1)
FG_PAYROLL_FIRST_YEAR: int = 2020
FG_PAYROLL_CONCURRENCY_LIMIT: int = 5

LAHMAN_ARCHIVE_URL = f"{GITHUB_ROOT}/cbwinslow/baseballdatabank/archive/refs/heads/master.zip"
CHADWICK_REGISTER_ARCHIVE_URL = f"{GITHUB_ROOT}/{CHADWICK_ORG}/register/archive/refs/heads/master.zip"
RETROSHEET_CONTENTS_URL_TEMPLATE = f"{GITHUB_API_ROOT}/repos/{CHADWICK_ORG}/retrosheet/contents/seasons/{{}}"
