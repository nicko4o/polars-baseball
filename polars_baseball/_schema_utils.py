from collections.abc import Sequence

import polars as pl

from polars_baseball.exceptions import InvalidSchemaError


def _cast_expr(col: str, source_type: pl.DataType, target_type: pl.DataType | type[pl.DataType]) -> pl.Expr:
    if source_type == pl.String and target_type != pl.String:
        cleaned = pl.when(pl.col(col).str.strip_chars() == "").then(None).otherwise(pl.col(col))
        return cleaned.cast(target_type).alias(col)
    return pl.col(col).cast(target_type)


def validate_and_cast_schema(
    df: pl.DataFrame,
    required_cols: Sequence[str],
    type_mapping: dict[str, pl.DataType | type[pl.DataType]],
) -> pl.DataFrame:
    """Validate required columns exist and cast to target types.

    Note:
        Returns the DataFrame unchanged when casting fails on an empty DataFrame.
        Raises InvalidSchemaError when required columns are missing or when
        casting fails on non-empty data.
    """
    missing_cols = [col for col in required_cols if col not in df.columns]
    if missing_cols:
        raise InvalidSchemaError(f"Missing required columns from upstream data: {missing_cols}")

    cast_exprs = [
        _cast_expr(col, df.schema[col], target_type)
        for col, target_type in type_mapping.items()
        if col in df.columns and df.schema[col] != target_type
    ]
    if not cast_exprs:
        return df

    try:
        return df.with_columns(cast_exprs)
    except (pl.exceptions.PolarsError, TypeError, ValueError) as e:
        if df.is_empty():
            return df
        raise InvalidSchemaError(f"Failed to cast DataFrame columns to target schema: {e}") from e
