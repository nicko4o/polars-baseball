import io
import logging
from collections.abc import Iterable
from typing import cast

import lxml.etree
import polars as pl
from lxml.etree import _Element
from lxml.html import HtmlElement

from polars_baseball._schemas.bref import (
    coerce_bref_schema,
    sanitize_and_coerce_bref,
    sanitize_bref_nulls,
)
from polars_baseball.exceptions import UpstreamParseError, UpstreamStructureChangedError
from polars_baseball.parsers.base import BaseParser

logger = logging.getLogger(__name__)

# Named constants for mlbID extraction — avoids magic strings in DOM traversal.
_MLB_ID_PARAM: str = "mlb_ID="
_MLBID_COLUMN: str = "mlbID"
_MAX_TABLE_COLSPAN: int = 64


def _element_text(el: _Element) -> str:
    if len(el) == 0:
        return el.text.strip() if el.text else ""
    return "".join(cast(Iterable[str], el.itertext())).strip()


def _extract_row_cells(tr: _Element) -> tuple[list[str], str]:
    cells: list[str] = []
    mlb_id = ""
    for child in tr:
        tag = child.tag
        if tag != "td" and tag != "th":
            continue
        if not mlb_id:
            for anchor in child.iter("a"):
                href = anchor.get("href")
                if href and _MLB_ID_PARAM in href:
                    mlb_id = href.rsplit(_MLB_ID_PARAM, 1)[-1]
                    break
        cells.append(_element_text(child))
    return cells, mlb_id


class BRefHTMLParser(BaseParser):
    """Parse Baseball Reference standard HTML stat tables into DataFrames.

    Handles multi-column HTML tables from BRef player/team pages, extracting
    header rows and data rows via lxml. Applies null-token sanitization and
    schema coercion via _schemas.bref.
    """

    def parse(self, raw: str) -> pl.DataFrame:
        return self._to_dataframe(raw)

    @staticmethod
    def _clean_dataframe(df: pl.DataFrame) -> pl.DataFrame:
        return sanitize_and_coerce_bref(df)

    @staticmethod
    def _parse_table_elements(table_el: _Element) -> tuple[list[str], list[_Element]]:
        thead = table_el.find(".//thead")
        if thead is not None:
            header_rows = thead.findall(".//tr")
            th_elements = header_rows[-1].findall(".//th") if header_rows else []
        else:
            first_tr = table_el.find(".//tr")
            th_elements = first_tr.findall(".//th") if first_tr is not None else []
        headings = [_element_text(th) for th in th_elements]
        tbody = table_el.find(".//tbody")
        tr_elements = tbody.findall(".//tr") if tbody is not None else table_el.findall(".//tr")[1:]
        return headings, tr_elements

    @staticmethod
    def parse_tree(tree: _Element) -> pl.DataFrame:
        try:
            table = tree.find(".//table")
            if table is None:
                return pl.DataFrame()

            headings, tr_elements = BRefHTMLParser._parse_table_elements(table)
            drop_first = False
            if headings and headings[0] in ("", "#", "Rk"):
                drop_first = True
                headings = headings[1:]
            headings.append(_MLBID_COLUMN)

            valid_indices = [(i, h) for i, h in enumerate(headings) if h != ""]
            col_lists: list[list[str | None]] = [[] for _ in valid_indices]
            num_valid = len(valid_indices)
            has_rows = False
            for tr in tr_elements:
                cells, mlb_id = _extract_row_cells(tr)
                if not cells:
                    continue
                if drop_first:
                    cells = cells[1:]
                cells.append(mlb_id)

                has_rows = True
                n_cells = len(cells)
                for pos in range(num_valid):
                    idx = valid_indices[pos][0]
                    val = cells[idx] if idx < n_cells else None
                    col_lists[pos].append(val if val else None)

            if not has_rows:
                return BRefHTMLParser._clean_dataframe(pl.DataFrame())
            col_data = {valid_indices[pos][1]: col_lists[pos] for pos in range(num_valid)}
            return BRefHTMLParser._clean_dataframe(pl.DataFrame(col_data))
        except UpstreamParseError:
            raise
        except (lxml.etree.Error, pl.exceptions.ComputeError, pl.exceptions.ShapeError, ValueError) as e:
            raise UpstreamStructureChangedError(f"Failed to parse Baseball Reference HTML table: {e}") from e

    @staticmethod
    def _to_dataframe(html: str) -> pl.DataFrame:
        try:
            tree = lxml.etree.HTML(html)
        except lxml.etree.Error as e:
            raise UpstreamStructureChangedError(f"Failed to parse Baseball Reference HTML table: {e}") from e
        if tree is None:
            return pl.DataFrame()
        return BRefHTMLParser.parse_tree(tree)


def _extract_bref_csv_table(table: _Element) -> pl.DataFrame:
    import csv

    buf = io.StringIO()
    writer = csv.writer(buf)
    has_rows = False
    for tr in table.findall(".//tr"):
        cells = [_element_text(child) for child in tr if child.tag in ("td", "th")]
        if not cells:
            continue
        if len(cells) == 1 and "," in cells[0]:
            # BRef sometimes nests full comma-separated row text in a single cell
            row_items = next(csv.reader([cells[0]]))
            writer.writerow(row_items)
        else:
            writer.writerow(cells)
        has_rows = True

    if not has_rows:
        return pl.DataFrame()

    buf.seek(0)
    return pl.read_csv(buf, null_values="NULL")


def _extract_bref_csv_div(div: _Element) -> pl.DataFrame:
    text = _element_text(div)
    if not text:
        return pl.DataFrame()
    return pl.read_csv(io.StringIO(text), null_values="NULL")


def _try_parse_bref_csv_export(html: str, tree: _Element | None = None) -> tuple[pl.DataFrame, _Element | None]:
    if not ("csv_" in html or 'class="csv"' in html):
        return pl.DataFrame(), tree

    try:
        parsed_tree = tree if tree is not None else lxml.etree.HTML(html)
        if parsed_tree is None:
            return pl.DataFrame(), None

        csv_tables = cast(list[_Element], parsed_tree.xpath("//table[starts-with(@id, 'csv_')]"))
        if csv_tables:
            return _extract_bref_csv_table(csv_tables[0]), parsed_tree

        csv_divs = cast(list[_Element], parsed_tree.xpath("//div[@class='csv']"))
        if csv_divs:
            return _extract_bref_csv_div(csv_divs[0]), parsed_tree

        return pl.DataFrame(), parsed_tree
    except (lxml.etree.ParserError, pl.exceptions.PolarsError) as exc:
        logger.debug("BRef embedded CSV export parse failed; falling back: %s", exc)
        return pl.DataFrame(), tree


def parse_bref_dataset(raw: str | bytes) -> pl.DataFrame:
    """Parse Baseball Reference dataset with graceful fallback.

    Parsing priority:
      1. Embedded CSV export table (<table id="csv_..."> or <div class="csv">).
      2. Standard display HTML DOM table via BRefHTMLParser.
      3. Plain raw CSV / text stream.
    """
    from polars_baseball._encoding import ensure_str

    raw_text = ensure_str(raw)
    stripped = raw_text.strip()
    if not stripped:
        return pl.DataFrame()

    # If it is HTML/XML markup, do not parse directly as plain CSV
    is_markup = stripped.startswith(("<",))

    if not is_markup:
        try:
            return pl.read_csv(io.BytesIO(raw_text.encode("utf-8")), null_values="NULL")
        except (pl.exceptions.PolarsError, UnicodeDecodeError) as exc:
            logger.debug("Plain text not parseable as CSV, continuing fallback: %s", exc)

    # 1. Embedded CSV export (reuses parsed DOM tree for step 2 if no export table is found)
    df_export, parsed_tree = _try_parse_bref_csv_export(raw_text)
    if not df_export.is_empty():
        return df_export

    # 2. Standard HTML DOM table
    if "<table" in raw_text or "stats_table" in raw_text:
        if parsed_tree is not None:
            return BRefHTMLParser.parse_tree(parsed_tree)
        return BRefHTMLParser().parse(raw_text)

    if is_markup:
        raise UpstreamStructureChangedError("Baseball Reference response is HTML/XML but contains no valid tables.")

    # 3. Fallback to reading as raw CSV if not already handled
    try:
        return pl.read_csv(io.BytesIO(raw_text.encode("utf-8")), null_values="NULL")
    except (pl.exceptions.ComputeError, pl.exceptions.NoDataError, ValueError) as exc:
        raise UpstreamStructureChangedError(f"Could not parse Baseball Reference response: {exc}") from exc


class BRefGameLogParser(BaseParser):
    """Parse Baseball Reference game log HTML tables into DataFrames.

    Handles multi-level column headers (merged thead cells), renames
    ambiguous column names via _COLUMN_RENAMES, and normalizes the
    resulting table structure for a specific log_type.
    """

    _COLUMN_RENAMES = {
        "Gtm": "Game",
        "Unnamed: 3_level_1": "Home",
        "#": "NumPlayers",
        "Opp. Starter (GmeSc)": "OppStart",
        "Pitchers Used (Rest-GameScore-Dec)": "PitchersUsed",
    }

    def __init__(self, log_type: str) -> None:
        self.log_type = log_type

    @staticmethod
    def _text(node: _Element) -> str:
        return "".join(cast(list[str], node.xpath(".//text()"))).strip()

    def _parse_multi_level_headers(self, thead: _Element) -> list[list[str]]:
        header_rows = thead.findall(".//tr")
        parsed_headers: list[list[str]] = []
        for tr in header_rows:
            row_headers: list[str] = []
            th_list = cast(list[_Element], tr.xpath(".//th|.//td"))
            for cell in th_list:
                raw_colspan = cell.get("colspan", "1")
                try:
                    colspan = int(raw_colspan)
                except ValueError as exc:
                    raise UpstreamStructureChangedError(f"Invalid table header colspan value: {raw_colspan!r}") from exc
                if colspan < 1 or colspan > _MAX_TABLE_COLSPAN:
                    raise UpstreamStructureChangedError(
                        f"Table header colspan {colspan} out of allowed bounds (1..{_MAX_TABLE_COLSPAN})."
                    )
                row_headers.extend([self._text(cell)] * colspan)
            parsed_headers.append(row_headers)
        return parsed_headers

    def _flatten_headers(self, thead: _Element) -> list[str]:
        parsed_headers = self._parse_multi_level_headers(thead)
        if not parsed_headers:
            return []
        if len(parsed_headers) == 1:
            return [self._COLUMN_RENAMES.get(col, col) for col in parsed_headers[0]]

        max_len = max(len(header) for header in parsed_headers)
        aligned = [header + [""] * (max_len - len(header)) for header in parsed_headers]
        flat_cols: list[str] = []
        for level_0, level_1 in zip(aligned[0], aligned[1], strict=False):
            renamed = self._COLUMN_RENAMES.get(level_1, level_1)
            flat_cols.append(renamed if level_0 == "" or "Unnamed" in level_0 else f"{level_0}_{renamed}")
        return flat_cols

    def _extract_rows(self, table: _Element) -> list[list[str]]:
        tbody = table.find(".//tbody")
        tr_elements = tbody.findall(".//tr") if tbody is not None else table.findall(".//tr")
        rows: list[list[str]] = []
        for tr in tr_elements:
            if tr.get("class") == "thead":
                continue
            cells = [self._text(td) for td in cast(list[_Element], tr.xpath(".//td|.//th"))]
            if cells:
                rows.append(cells)
        return rows

    def _build_dataframe(self, rows: list[list[str]], flat_cols: list[str]) -> pl.DataFrame:
        if not rows:
            return pl.DataFrame(schema={col: pl.String for col in flat_cols})

        max_cols = len(flat_cols)
        col_data: dict[str, list[str]] = {col: [] for col in flat_cols}
        for row in rows:
            normalized = (row + [""] * max_cols)[:max_cols]
            for idx, value in enumerate(normalized):
                col_data[flat_cols[idx]].append(value)
        return pl.DataFrame(col_data)

    def _normalize_dataframe(self, df: pl.DataFrame) -> pl.DataFrame:
        df = sanitize_bref_nulls(df)
        if "Rk" in df.columns:
            df = df.drop("Rk")
        if df.height > 0:
            df = df.head(-1)
        if "Home" in df.columns:
            df = df.with_columns((pl.col("Home").is_null()).alias("Home"))
        if "Game" in df.columns:
            df = df.filter(pl.col("Game") != "Gtm")
        return coerce_bref_schema(df)

    def parse(self, raw: str) -> pl.DataFrame:
        parser = lxml.etree.HTMLParser()
        tree = lxml.etree.fromstring(raw.encode("utf-8"), parser)
        table_id = f"players_standard_{self.log_type}"
        tables = cast(list[_Element], tree.xpath("//table[@id=$table_id]", table_id=table_id))
        if not tables:
            raise UpstreamStructureChangedError(f"Table with id '{table_id}' not found on scraped page.")

        table = tables[0]
        thead = table.find(".//thead")
        if thead is None:
            raise UpstreamStructureChangedError("Table headers not found in the scraped page.")

        flat_cols = self._flatten_headers(thead)
        if not flat_cols:
            return pl.DataFrame()

        rows = self._extract_rows(table)
        return self._normalize_dataframe(self._build_dataframe(rows, flat_cols))


class BRefSplitsParser:
    """Parse BRef player splits HTML and player info metadata.

    Reads the players info div for position, bats, throws side; the
    splits table parsing is delegated to BRefHTMLParser internally.

    Note:
        Does not inherit from BaseParser — get_player_info() returns
        a dict rather than a DataFrame.
    """

    def __init__(self, playerid: str, year: int | None, pitching: bool) -> None:
        self.playerid = playerid
        self.year = year
        self.pitching = pitching

    def get_player_info(self, html: str) -> dict[str, str]:
        # Return default empty structure if HTML content is empty.
        if not html.strip():
            return {"Position": "", "Bats": "", "Throws": ""}
        parser = lxml.etree.HTMLParser(remove_comments=False)
        tree = lxml.etree.parse(io.StringIO(html), parser)
        player_divs = cast(list[HtmlElement], tree.xpath("//div[@class='players']"))
        if not player_divs:
            return {"Position": "", "Bats": "", "Throws": ""}

        result: dict[str, str] = {"Position": "", "Bats": "", "Throws": ""}
        p_tags = cast(list[HtmlElement], player_divs[0].xpath(".//p"))
        for p in p_tags:
            text = "".join(cast(list[str], p.xpath(".//text()"))).strip()
            if text.startswith("Position:"):
                result["Position"] = text.replace("Position:", "").strip()
            elif "Bats:" in text and "Throws:" in text:
                self._parse_bats_throws(text, result)
        return result

    @staticmethod
    def _parse_bats_throws(text: str, result: dict[str, str]) -> None:
        for part in text.split("\u2022"):
            if "Bats:" in part:
                result["Bats"] = part.replace("Bats:", "").strip()
            elif "Throws:" in part:
                result["Throws"] = part.replace("Throws:", "").strip()

    def _process_comment_container(
        self,
        container: HtmlElement,
        raw_data: list[list[str]],
        raw_level_data: list[list[str]],
    ) -> None:
        caption = cast(HtmlElement | None, container.find(".//caption"))
        split_type = caption.text.strip() if caption is not None and caption.text else ""

        target = raw_level_data if split_type.endswith("Level") else raw_data

        first_tr = cast(HtmlElement | None, container.find(".//tr"))
        if first_tr is None:
            return

        th_list = cast(list[HtmlElement], first_tr.xpath(".//th"))
        headings = ["".join(cast(list[str], th.xpath(".//text()"))).strip() for th in th_list]

        if self.year is None:
            headings = headings[1:]

        headings.extend(["Split Type", "Player ID"])

        if not target:
            target.append(headings)

        tr_elements = cast(list[HtmlElement], container.xpath(".//tr"))
        for tr in tr_elements[1:]:
            th_tag = cast(HtmlElement | None, tr.find(".//th"))
            if th_tag is not None:
                th_text = "".join(cast(list[str], th_tag.xpath(".//text()"))).strip()
                if th_text == "Split":
                    continue

            if self.year is None:
                cells = cast(list[HtmlElement], tr.xpath(".//td"))
            else:
                all_cells = cast(list[HtmlElement], tr.xpath(".//th | .//td"))
                cells = all_cells

            if not cells:
                continue

            cols_text = ["".join(cast(list[str], c.xpath(".//text()"))).strip() for c in cells]
            if split_type != "By Inning":
                cols_text.extend([split_type, self.playerid])
                target.append(cols_text)

    def _extract_split_tables(self, html: str) -> tuple[list[list[str]], list[list[str]]]:
        # Return empty lists if HTML content is empty to avoid lxml initialization error.
        if not html.strip():
            return [], []
        parser = lxml.etree.HTMLParser(remove_comments=False)
        tree = lxml.etree.parse(io.StringIO(html), parser)

        raw_data: list[list[str]] = []
        raw_level_data: list[list[str]] = []

        comments = cast(list[HtmlElement], tree.xpath("//comment()"))
        for comment in comments:
            comment_text = comment.text or ""
            inner = lxml.etree.HTML(comment_text)
            if inner is None:
                continue

            containers = cast(list[HtmlElement], inner.xpath("//div[@class='table_container']"))
            for container in containers:
                self._process_comment_container(container, raw_data, raw_level_data)

        return raw_data, raw_level_data

    def _process_splits_table(
        self,
        raw_rows: list[list[str]],
    ) -> pl.DataFrame:
        if not raw_rows:
            return pl.DataFrame()

        header = raw_rows[0]
        data_rows = raw_rows[1:]
        df = pl.DataFrame(data_rows, schema=[(c, pl.String) for c in header], orient="row")

        if "Player ID" in df.columns and "Split Type" in df.columns and "Split" in df.columns:
            df = df.filter((pl.col("Split") != "Split") & (pl.col("Player ID") == self.playerid))
            df = df.drop("Player ID")

        numeric_cols = [c for c in df.columns if c not in ("Split Type", "Split")]
        if numeric_cols:
            df = df.with_columns([pl.col(col).cast(pl.Float64, strict=False) for col in numeric_cols])

        df = df.drop([c for c in df.columns if df[c].is_null().all()])

        if not self.pitching and all(c in df.columns for c in ("H", "2B", "3B", "HR")):
            df = df.with_columns((pl.col("H") - pl.col("2B") - pl.col("3B") - pl.col("HR")).alias("1B"))

        return df

    def parse(self, html: str) -> tuple[pl.DataFrame, dict[str, str], pl.DataFrame]:
        # Return empty dataframes and info if HTML content is empty.
        if not html.strip():
            return pl.DataFrame(), {"Position": "", "Bats": "", "Throws": ""}, pl.DataFrame()
        raw_data, raw_level_data = self._extract_split_tables(html)
        df_main = self._process_splits_table(raw_data)
        df_level = self._process_splits_table(raw_level_data) if self.pitching and raw_level_data else pl.DataFrame()
        info = self.get_player_info(html)
        return df_main, info, df_level
