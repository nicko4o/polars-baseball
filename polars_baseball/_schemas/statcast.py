"""Canonical schema definitions for Statcast compiled dataset partitions.

The canonical type mapping pins every known Statcast CSV column to a single
stable dtype so that ``pl.scan_parquet(..., hive_partitioning=True)`` across
multiple year partitions never hits cross-year dtype conflicts.
"""

from collections.abc import Mapping
from typing import Final

import polars as pl

from polars_baseball._schemas.savant import SAVANT_SCHEMA_OVERRIDES

STATCAST_CANONICAL_TYPES: Final[dict[str, pl.DataType | type[pl.DataType]]] = {
    "pitch_type": pl.String,
    "game_date": pl.String,
    "release_speed": pl.Float64,
    "release_pos_x": pl.Float64,
    "release_pos_z": pl.Float64,
    "player_name": pl.String,
    "batter": pl.Int64,
    "pitcher": pl.Int64,
    "events": pl.String,
    "description": pl.String,
    "spin_dir": pl.String,
    "spin_rate_deprecated": pl.String,
    "break_angle_deprecated": pl.String,
    "break_length_deprecated": pl.String,
    "zone": pl.Int64,
    "des": pl.String,
    "game_type": pl.String,
    "stand": pl.String,
    "p_throws": pl.String,
    "home_team": pl.String,
    "away_team": pl.String,
    "type": pl.String,
    "hit_location": pl.Float64,
    "bb_type": pl.String,
    "balls": pl.Int64,
    "strikes": pl.Int64,
    "game_year": pl.Int64,
    "pfx_x": pl.Float64,
    "pfx_z": pl.Float64,
    "plate_x": pl.Float64,
    "plate_z": pl.Float64,
    "on_3b": pl.Float64,
    "on_2b": pl.Float64,
    "on_1b": pl.Float64,
    "outs_when_up": pl.Int64,
    "inning": pl.Int64,
    "inning_topbot": pl.String,
    "hc_x": pl.Float64,
    "hc_y": pl.Float64,
    "tfs_deprecated": pl.String,
    "tfs_zulu_deprecated": pl.String,
    "fielder_2": pl.Int64,
    "umpire": pl.String,
    "sv_id": pl.String,
    "vx0": pl.Float64,
    "vy0": pl.Float64,
    "vz0": pl.Float64,
    "ax": pl.Float64,
    "ay": pl.Float64,
    "az": pl.Float64,
    "sz_top": pl.Float64,
    "sz_bot": pl.Float64,
    "hit_distance_sc": pl.Float64,
    "launch_speed": pl.Float64,
    "launch_angle": pl.Float64,
    "effective_speed": pl.Float64,
    "release_spin_rate": pl.Float64,
    "release_extension": pl.Float64,
    "game_pk": pl.Int64,
    "pitcher_duplicated_0": pl.Int64,
    "fielder_2_duplicated_0": pl.Int64,
    "fielder_3": pl.Int64,
    "fielder_4": pl.Int64,
    "fielder_5": pl.Int64,
    "fielder_6": pl.Int64,
    "fielder_7": pl.Int64,
    "fielder_8": pl.Int64,
    "fielder_9": pl.Int64,
    "release_pos_y": pl.Float64,
    "estimated_ba_using_speedangle": pl.Float64,
    "estimated_woba_using_speedangle": pl.Float64,
    "woba_value": pl.Float64,
    "woba_denom": pl.Float64,
    "babip_value": pl.Float64,
    "iso_value": pl.Float64,
    "launch_speed_angle": pl.Float64,
    "at_bat_number": pl.Int64,
    "pitch_number": pl.Int64,
    "pitch_name": pl.String,
    "home_score": pl.Int64,
    "away_score": pl.Int64,
    "bat_score": pl.Int64,
    "fld_score": pl.Int64,
    "post_away_score": pl.Int64,
    "post_home_score": pl.Int64,
    "post_bat_score": pl.Int64,
    "post_fld_score": pl.Int64,
    "if_fielding_alignment": pl.String,
    "of_fielding_alignment": pl.String,
}


def normalize_statcast_partition(df: pl.DataFrame) -> pl.DataFrame:
    """Fill missing canonical columns with null and cast known columns.

    Note:
        Guarantees a stable, fully-typed schema before writing a compiled
        dataset partition so cross-year ``scan_parquet`` never hits dtype conflicts.
        Non-canonical columns are passed through untouched.
    """
    if df.is_empty() and not df.columns:
        return df
    schema = df.schema
    exprs: list[pl.Expr] = [
        pl.col(col).cast(STATCAST_CANONICAL_TYPES[col], strict=False)
        for col, dtype in schema.items()
        if col in STATCAST_CANONICAL_TYPES and dtype != STATCAST_CANONICAL_TYPES[col]
    ]
    exprs.extend(
        pl.lit(None, dtype=dtype).alias(col) for col, dtype in STATCAST_CANONICAL_TYPES.items() if col not in schema
    )
    if not exprs:
        return df
    return df.with_columns(exprs)


def _collect_dtypes(dfs: list[pl.DataFrame]) -> dict[str, set[pl.DataType]]:
    col_dtypes: dict[str, set[pl.DataType]] = {}
    for df in dfs:
        for col, dtype in df.schema.items():
            col_dtypes.setdefault(col, set()).add(dtype)
    return col_dtypes


def _resolve_column_conflict(
    dtypes: set[pl.DataType],
    overrides: Mapping[str, pl.DataType | type[pl.DataType]],
    col: str,
) -> pl.DataType | type[pl.DataType] | None:
    if len(dtypes) <= 1:
        return None
    if col in overrides:
        return overrides[col]
    has_string = any(dt == pl.String for dt in dtypes)
    has_numeric = any(dt.is_numeric() for dt in dtypes)
    if has_string and has_numeric:
        return pl.String
    if has_numeric:
        return pl.Float64 if any(dt.is_float() for dt in dtypes) else pl.Int64
    return pl.String


def _resolve_conflicts(col_dtypes: dict[str, set[pl.DataType]]) -> dict[str, pl.DataType | type[pl.DataType]]:
    conflicts: dict[str, pl.DataType | type[pl.DataType]] = {}
    for col, dtypes in col_dtypes.items():
        resolved = _resolve_column_conflict(dtypes, SAVANT_SCHEMA_OVERRIDES, col)
        if resolved is not None:
            conflicts[col] = resolved
    return conflicts


def _apply_casts(dfs: list[pl.DataFrame], conflicts: dict[str, pl.DataType | type[pl.DataType]]) -> list[pl.DataFrame]:
    aligned_dfs = []
    for df in dfs:
        casts = [
            pl.col(col).cast(target_dtype, strict=False).alias(col)
            for col, target_dtype in conflicts.items()
            if col in df.columns and df.schema[col] != target_dtype
        ]
        if casts:
            aligned_dfs.append(df.with_columns(casts))
        else:
            aligned_dfs.append(df)
    return aligned_dfs


def align_statcast_schemas(dfs: list[pl.DataFrame]) -> list[pl.DataFrame]:
    """Align schema types across multiple Statcast DataFrames before concatenation."""
    if not dfs or len(dfs) == 1:
        return dfs

    col_dtypes = _collect_dtypes(dfs)
    conflicts = _resolve_conflicts(col_dtypes)

    if not conflicts:
        return dfs

    return _apply_casts(dfs, conflicts)
