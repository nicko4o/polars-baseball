import json
import re
from collections.abc import Mapping
from typing import cast

import polars as pl

from polars_baseball._json_utils import child_mapping, to_float, to_str
from polars_baseball._schema_utils import validate_and_cast_schema
from polars_baseball._schemas.fangraphs import (
    FANGRAPHS_CONTRACT_YEARS_SCHEMA,
    FANGRAPHS_CONTRACTS_SCHEMA,
    FANGRAPHS_LEADERBOARD_INT_COLS,
    FANGRAPHS_LEADERBOARD_STRING_COLS,
    FANGRAPHS_SCHEDULE_COLUMN_MAP,
    FANGRAPHS_SCHEDULE_REQUIRED,
    FANGRAPHS_SCHEDULE_TYPES,
    FANGRAPHS_TEAM_PAYROLL_SCHEMA,
)
from polars_baseball._validation import validate_next_data_structure
from polars_baseball.exceptions import UpstreamStructureChangedError
from polars_baseball.parsers.base import BaseParser

_TARGET_QUERY_KEY = "leaders/major-league/data"
_PAYROLL_QUERY_KEY = "roster-resource/payroll2020/data"
_NEXT_DATA_MISSING = "Failed to find __NEXT_DATA__ script block in FanGraphs HTML response."
_NEXT_DATA_INVALID = "Failed to decode __NEXT_DATA__ JSON from FanGraphs HTML response."
_TARGET_QUERY_MISSING = "Required FanGraphs leaders query key was not found in NEXT_DATA."
_PAYROLL_QUERY_MISSING = "Required FanGraphs payroll query key was not found in NEXT_DATA."
_PLAYER_DATA_MISSING = "FanGraphs leaders query was found but player data is empty or missing."
_PLAYER_DATA_INVALID = "FanGraphs leaders player data must be a list of JSON objects."
_PAYROLL_CONTRACTS_INVALID = "FanGraphs payroll 'dataContract' must be a list of JSON objects."
_PAYROLL_OVERALL_INVALID = "FanGraphs payroll 'dataOverall' must be a list of JSON objects."

_DATA_CONTRACT_KEY = "dataContract"
_DATA_OVERALL_KEY = "dataOverall"
_PLAYER_OPTION_KEY = "PLAYER OPTION"
_FREE_AGENT_PREFIX = "FREE AGENT"
_NEGATIVE_NOTE_VALUES: frozenset[str] = frozenset({"none", "n/a", "no"})

_PAYROLL_TYPE_CORRECTIONS: dict[str, str] = {
    "gauranteed": "guaranteed",
}

_OPTION_TYPE_LABELS: dict[str, str] = {
    "CLUB OPTION": "Club",
    _PLAYER_OPTION_KEY: "Player",
    "MUTUAL OPTION": "Mutual",
    "VESTING OPTION": "Vesting",
}

_NEXT_DATA_RE = re.compile(
    r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
    re.DOTALL,
)


def _extract_next_data_queries(html: str) -> list[Mapping[str, object]]:
    match = _NEXT_DATA_RE.search(html)
    if not match:
        raise UpstreamStructureChangedError(_NEXT_DATA_MISSING)
    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError as e:
        raise UpstreamStructureChangedError(_NEXT_DATA_INVALID) from e
    return validate_next_data_structure(data)


def _find_query_by_key(queries: list[Mapping[str, object]], target_key: str) -> Mapping[str, object] | None:
    for q in queries:
        query_key = q.get("queryKey")
        if isinstance(query_key, list) and target_key in query_key:
            return q
    return None


def normalize_fangraphs_leaderboard_schema(df: pl.DataFrame) -> pl.DataFrame:
    """Normalize FanGraphs leaderboard dtypes to prevent cross-season drift.

    String identifier/label columns are cast to ``String``. Integer identifier/season
    columns are cast to ``Int64`` when inferred as ``Null`` or another integer width.
    All remaining ``Null``, integer, or non-Float64 float columns are cast to ``Float64``.
    Returns the input DataFrame unchanged when empty or already normalized.
    """
    if df.is_empty():
        return df

    cast_exprs: list[pl.Expr] = []
    for col, dtype in df.schema.items():
        if col in FANGRAPHS_LEADERBOARD_STRING_COLS:
            if dtype != pl.String:
                cast_exprs.append(pl.col(col).cast(pl.String).alias(col))
            continue
        if col in FANGRAPHS_LEADERBOARD_INT_COLS:
            if dtype == pl.Null or (dtype.is_integer() and dtype != pl.Int64):
                cast_exprs.append(pl.col(col).cast(pl.Int64).alias(col))
            continue
        if dtype == pl.Null or dtype.is_integer() or (dtype.is_float() and dtype != pl.Float64):
            cast_exprs.append(pl.col(col).cast(pl.Float64).alias(col))

    return df.with_columns(cast_exprs) if cast_exprs else df


class FangraphsHTMLParser(BaseParser):
    """Parse FanGraphs leaderboard HTML using __NEXT_DATA__ JSON embedded in the page.

    Extracts the <script id="__NEXT_DATA__"> block, decodes the
    leaders/major-league/data query key, and converts the player data
    array into a DataFrame. Strips HTML tags from string columns.
    """

    def parse(self, raw: str) -> pl.DataFrame:
        return self._parse_next_data(raw)

    @staticmethod
    def _clean_dataframe_html(df: pl.DataFrame) -> pl.DataFrame:
        utf8_cols = [
            pl.col(col).str.replace_all(r"<[^>]+>", "", literal=False).str.strip_chars().alias(col)
            for col in df.columns
            if df[col].dtype == pl.String
        ]
        return df.with_columns(utf8_cols) if utf8_cols else df

    @staticmethod
    def _parse_next_data(html: str) -> pl.DataFrame:
        queries = _extract_next_data_queries(html)
        target_query = _find_query_by_key(queries, _TARGET_QUERY_KEY)
        if target_query is None:
            raise UpstreamStructureChangedError(_TARGET_QUERY_MISSING)

        player_data = FangraphsHTMLParser._extract_player_data(target_query)
        if not player_data:
            return pl.DataFrame()

        df = pl.DataFrame(player_data, infer_schema_length=None)
        df = FangraphsHTMLParser._clean_dataframe_html(df)
        return normalize_fangraphs_leaderboard_schema(df)

    @staticmethod
    def _extract_player_data(query: Mapping[str, object]) -> list[Mapping[str, object]]:
        state = child_mapping(query, "state", "FanGraphs query state")
        data = child_mapping(state, "data", "FanGraphs query data")
        rows = data.get("data")
        if not isinstance(rows, list):
            raise UpstreamStructureChangedError(_PLAYER_DATA_MISSING)
        if not all(isinstance(row, Mapping) for row in rows):
            raise UpstreamStructureChangedError(_PLAYER_DATA_INVALID)
        return [cast(Mapping[str, object], row) for row in rows]


def parse_fangraphs_season_schedule(raw: str | bytes | Mapping[str, object]) -> pl.DataFrame:
    """Parse FanGraphs season schedule JSON into a DataFrame.

    Converts schedule items into a structured DataFrame with snake_case columns,
    normalizes -99.0 win probability values to null, and validates against
    FANGRAPHS_SCHEDULE_TYPES schema.
    """
    if isinstance(raw, (str, bytes)):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            raise UpstreamStructureChangedError("Failed to decode FanGraphs schedule JSON response.") from e
    elif isinstance(raw, Mapping):
        data = raw
    else:
        raise UpstreamStructureChangedError("FanGraphs schedule payload must be str, bytes, or mapping.")

    if not isinstance(data, Mapping):
        raise UpstreamStructureChangedError("FanGraphs schedule root payload must be a JSON object.")

    schedule_rows = data.get("schedule")
    if schedule_rows is None:
        raise UpstreamStructureChangedError("Missing 'schedule' key in FanGraphs schedule response.")
    if not isinstance(schedule_rows, list):
        raise UpstreamStructureChangedError("'schedule' in FanGraphs response must be a list.")

    if not schedule_rows:
        empty_data: dict[str, list[object]] = {col: [] for col in FANGRAPHS_SCHEDULE_TYPES}
        return pl.DataFrame(empty_data, schema=FANGRAPHS_SCHEDULE_TYPES)

    if not all(isinstance(r, Mapping) for r in schedule_rows):
        raise UpstreamStructureChangedError("Items in FanGraphs 'schedule' list must be JSON objects.")

    df = pl.DataFrame(schedule_rows, infer_schema_length=None)
    rename_map = {k: v for k, v in FANGRAPHS_SCHEDULE_COLUMN_MAP.items() if k in df.columns}
    df = df.rename(rename_map)

    # Coerce win probabilities: -99.0 indicates missing probability data -> convert to null
    for prob_col in ("team_win_prob", "home_win_prob"):
        if prob_col in df.columns:
            df = df.with_columns(
                pl.when(pl.col(prob_col).cast(pl.Float64, strict=False) == -99.0)
                .then(None)
                .otherwise(pl.col(prob_col).cast(pl.Float64, strict=False))
                .alias(prob_col)
            )

    return validate_and_cast_schema(df, FANGRAPHS_SCHEDULE_REQUIRED, FANGRAPHS_SCHEDULE_TYPES)


def _as_int(value: object) -> int | None:
    """Parse an integer strictly (rejects non-integer floats unlike ``_json_utils.to_int``)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            return int(stripped)
        except ValueError:
            return None
    return None


def _as_bool(value: object) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return None


def _has_ntc(no_trade_notes: str | None) -> bool:
    if not no_trade_notes:
        return False
    return no_trade_notes.lower() not in _NEGATIVE_NOTE_VALUES


def _normalize_payroll_type(value: object) -> str | None:
    raw = to_str(value)
    if raw is None:
        return None
    lowered = raw.lower()
    return _PAYROLL_TYPE_CORRECTIONS.get(lowered, lowered)


def _extract_payroll_data(html: str) -> Mapping[str, object]:
    queries = _extract_next_data_queries(html)
    target = _find_query_by_key(queries, _PAYROLL_QUERY_KEY)
    if target is None:
        raise UpstreamStructureChangedError(_PAYROLL_QUERY_MISSING)
    state = child_mapping(target, "state", "FanGraphs payroll query state")
    return child_mapping(state, "data", "FanGraphs payroll query data")


def _extract_mapping_list(
    payload: Mapping[str, object],
    key: str,
    error_msg: str,
) -> list[Mapping[str, object]]:
    entries = payload.get(key)
    if entries is None:
        return []
    if not isinstance(entries, list) or not all(isinstance(item, Mapping) for item in entries):
        raise UpstreamStructureChangedError(error_msg)
    return [cast(Mapping[str, object], item) for item in entries]


def _extract_contract_years_list(entry: Mapping[str, object]) -> list[Mapping[str, object]]:
    raw_years = entry.get("contractYears")
    if not isinstance(raw_years, list):
        return []
    return [cast(Mapping[str, object], yr) for yr in raw_years if isinstance(yr, Mapping)]


def _extract_option_and_fa_info(
    years: list[Mapping[str, object]],
    season: int,
) -> tuple[bool, str | None, int | None, int | None]:
    has_player_option = False
    options: list[tuple[int, str]] = []
    fa_years: list[int] = []

    for yr in years:
        yr_season = _as_int(yr.get("Season"))
        yr_type = (to_str(yr.get("Type")) or "").upper()
        if yr_type == _PLAYER_OPTION_KEY:
            has_player_option = True
        if yr_type in _OPTION_TYPE_LABELS and yr_season is not None:
            options.append((yr_season, _OPTION_TYPE_LABELS[yr_type]))
        if yr_type.startswith(_FREE_AGENT_PREFIX) and yr_season is not None:
            fa_years.append(yr_season)

    options.sort(key=lambda item: item[0])
    chosen_opt = next((opt for opt in options if opt[0] >= season), options[0] if options else None)
    option_year = chosen_opt[0] if chosen_opt else None
    option_type = chosen_opt[1] if chosen_opt else None
    free_agent_year = min(fa_years) if fa_years else None
    return has_player_option, option_type, option_year, free_agent_year


def _compute_years_remaining(
    start_season: int | None,
    end_season: int | None,
    season: int,
) -> int | None:
    """Return remaining guaranteed seasons (excludes option years) for active and future deals."""
    if end_season is None:
        return None
    if start_season is not None and start_season > season:
        return max(0, end_season - start_season + 1)
    return max(0, end_season - season + 1)


def _build_contract_row(
    entry: Mapping[str, object],
    *,
    team_id: int,
    team_abbrev: str,
    season: int,
) -> dict[str, object] | None:
    summary = entry.get("contractSummary")
    if not isinstance(summary, Mapping):
        return None

    years = _extract_contract_years_list(entry)
    season_row = next((yr for yr in years if _as_int(yr.get("Season")) == season), None)
    has_player_opt, option_type, option_year, free_agent_year = _extract_option_and_fa_info(years, season)

    start_season = _as_int(summary.get("startSeason"))
    end_season = _as_int(summary.get("endSeason"))
    no_trade_notes = to_str(summary.get("NoTradeNotes"))
    aav = to_float(summary.get("AAV"))

    cbt_hit: float | None = None
    season_salary: float | None = None
    service_status: str | None = None
    if season_row is not None:
        cbt_hit = to_float(season_row.get("TotalCBTHit"))
        if cbt_hit is None:
            cbt_hit = aav
        season_salary = to_float(season_row.get("Salary"))
        if season_salary is None:
            season_salary = to_float(season_row.get("BaseSalary"))
        service_status = to_str(season_row.get("Type"))

    payroll_note = to_str(summary.get("LongContractSummaryPayrollNote")) or to_str(
        summary.get("ContractSummaryPayrollNote")
    )

    return {
        "contract_id": _as_int(summary.get("ContractId")),
        "key_mlbam": _as_int(summary.get("MLBAMID")),
        "fangraphs_id": to_str(summary.get("playerId")),
        "player_name": to_str(summary.get("playerName")),
        "team_id": team_id,
        "team_abbrev": team_abbrev,
        "signing_team_id": _as_int(summary.get("SigningTeamID")),
        "contract_date": to_str(summary.get("ContractDate")),
        "service_time": to_str(summary.get("servicetime")),
        "service_status": service_status,
        "payroll_type": _normalize_payroll_type(summary.get("payrollType")),
        "contract_type": to_str(summary.get("ContractType")),
        "is_future_contract": bool(_as_bool(summary.get("isFutureContract"))),
        "is_estimate": _as_bool(summary.get("isEstimate")),
        "start_season": start_season,
        "end_season": end_season,
        "end_season_all": _as_int(summary.get("endSeasonAll")),
        "years_total": _as_int(summary.get("YearsTotal")),
        "years_remaining": _compute_years_remaining(start_season, end_season, season),
        "total_value": to_float(summary.get("ContractTotal")),
        "total_base_salary": to_float(summary.get("TotalBaseSalary")),
        "signing_bonus": to_float(summary.get("SigningBonus")),
        "aav": aav,
        "cbt_hit": cbt_hit,
        "season_salary": season_salary,
        "free_agent_year": free_agent_year,
        "has_ntc": _has_ntc(no_trade_notes),
        "no_trade_notes": no_trade_notes,
        "has_club_option": bool(_as_bool(summary.get("hasClubOption"))),
        "has_player_option": has_player_opt,
        "has_mutual_option": bool(_as_bool(summary.get("hasMutualOption"))),
        "has_vesting_option": bool(_as_bool(summary.get("hasVestingOption"))),
        "option_type": option_type,
        "option_year": option_year,
        "option_summary": to_str(entry.get("descriptionOptions")),
        "payroll_note": payroll_note,
        "description": to_str(entry.get("description")),
    }


def parse_fangraphs_contracts(
    html: str,
    *,
    team_id: int,
    team_abbrev: str,
    season: int,
) -> pl.DataFrame:
    """Parse player contract summaries from a FanGraphs RosterResource payroll page."""
    payload = _extract_payroll_data(html)
    entries = _extract_mapping_list(payload, _DATA_CONTRACT_KEY, _PAYROLL_CONTRACTS_INVALID)
    rows = [
        row
        for entry in entries
        if (row := _build_contract_row(entry, team_id=team_id, team_abbrev=team_abbrev, season=season)) is not None
    ]
    if not rows:
        return pl.DataFrame(schema=FANGRAPHS_CONTRACTS_SCHEMA)
    return pl.DataFrame(rows, schema=FANGRAPHS_CONTRACTS_SCHEMA)


def parse_fangraphs_contract_years(
    html: str,
    *,
    team_id: int,
    team_abbrev: str,
) -> pl.DataFrame:
    """Parse year-by-year contract breakdowns from a FanGraphs RosterResource payroll page."""
    payload = _extract_payroll_data(html)
    entries = _extract_mapping_list(payload, _DATA_CONTRACT_KEY, _PAYROLL_CONTRACTS_INVALID)
    rows: list[dict[str, object]] = []

    for entry in entries:
        summary = entry.get("contractSummary")
        if not isinstance(summary, Mapping):
            continue
        contract_id = _as_int(summary.get("ContractId"))
        key_mlbam = _as_int(summary.get("MLBAMID"))
        fg_id = to_str(summary.get("playerId"))
        player_name = to_str(summary.get("playerName"))

        for yr in _extract_contract_years_list(entry):
            rows.append(
                {
                    "contract_id": contract_id if contract_id is not None else _as_int(yr.get("ContractId")),
                    "key_mlbam": key_mlbam if key_mlbam is not None else _as_int(yr.get("MLBAMID")),
                    "fangraphs_id": fg_id if fg_id is not None else to_str(yr.get("PlayerId")),
                    "player_name": player_name,
                    "team_id": team_id,
                    "team_abbrev": team_abbrev,
                    "season": _as_int(yr.get("Season")),
                    "year_type": to_str(yr.get("Type")),
                    "year_type_at_signing": to_str(yr.get("TypeAtSigning")),
                    "status": to_str(yr.get("Status")),
                    "base_salary": to_float(yr.get("BaseSalary")),
                    "prorated_signing_bonus": to_float(yr.get("ProratedSigningBonus")),
                    "salary": to_float(yr.get("Salary")),
                    "aav": to_float(yr.get("AAV")),
                    "cbt_hit": to_float(yr.get("TotalCBTHit")),
                    "total_earned": to_float(yr.get("TotalEarned")),
                    "earned_incentives": to_float(yr.get("EarnedIncentives")),
                    "pre_arb_bonus": to_float(yr.get("PreArbBonus")),
                    "option_buyout": to_float(yr.get("OptionBuyout")),
                    "option_notes": to_str(yr.get("OptionNotes")),
                    "arb_salary_projection": to_float(yr.get("ArbSalaryProjection")),
                    "arb_year": _as_int(yr.get("ArbYear")),
                    "is_estimate": _as_bool(yr.get("isEstimate")),
                    "age": _as_int(yr.get("Age")),
                }
            )

    if not rows:
        return pl.DataFrame(schema=FANGRAPHS_CONTRACT_YEARS_SCHEMA)
    return pl.DataFrame(rows, schema=FANGRAPHS_CONTRACT_YEARS_SCHEMA)


def parse_fangraphs_team_payroll(
    html: str,
    *,
    team_id: int,
    team_abbrev: str,
    season: int,
    all_years: bool = False,
) -> pl.DataFrame:
    """Parse team-level payroll and CBT luxury tax totals from a FanGraphs payroll page."""
    payload = _extract_payroll_data(html)
    entries = _extract_mapping_list(payload, _DATA_OVERALL_KEY, _PAYROLL_OVERALL_INVALID)
    rows: list[dict[str, object]] = []

    for item in entries:
        item_season = _as_int(item.get("Season"))
        if not all_years and item_season != season:
            continue
        rows.append(
            {
                "team_id": team_id,
                "team_abbrev": team_abbrev,
                "season": item_season,
                "aav": to_float(item.get("AAV")),
                "total_payroll": to_float(item.get("TotalPayroll")),
                "total_guaranteed": to_float(item.get("TotalGuaranteed")),
                "total_guaranteed_aav": to_float(item.get("TotalGuaranteedAAV")),
                "total_arbitration": to_float(item.get("TotalArbitration")),
                "total_pre_arb": to_float(item.get("TotalPreArb")),
                "total_no_longer_on_roster": to_float(item.get("TotalNoLongerOnRoster")),
                "total_no_longer_on_roster_salary": to_float(item.get("TotalNoLongerOnRosterSalary")),
                "total_other_payments": to_float(item.get("TotalOtherPayments")),
                "total_other_payments_all": to_float(item.get("TotalOtherPaymentsAll")),
                "total_other_payments_luxury_tax": to_float(item.get("TotalOtherPaymentsLuxuryTax")),
                "total_reached_incentives": to_float(item.get("TotalReachedIncentives")),
                "total_buyouts": to_float(item.get("TotalBuyouts")),
                "count_contracted_players": _as_int(item.get("countContractedPlayers")),
                "est_other_pre_arb": to_float(item.get("estOtherPreArb")),
                "est_40_man_minor": to_float(item.get("est40ManMinor")),
                "est_player_benefits": to_float(item.get("estPlayerBenefits")),
                "est_pre_arb_bonus_pool": to_float(item.get("estPreArbBonusPool")),
                "est_luxury_tax_payroll": to_float(item.get("estLuxuryTaxPayroll")),
                "est_payroll": to_float(item.get("estPayroll")),
            }
        )

    if not rows:
        return pl.DataFrame(schema=FANGRAPHS_TEAM_PAYROLL_SCHEMA)
    return pl.DataFrame(rows, schema=FANGRAPHS_TEAM_PAYROLL_SCHEMA)
