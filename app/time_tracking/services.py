import logging
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from typing import Any

from openpyxl import load_workbook

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = ("Название", "Дата", "Длительность")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ParseError(Exception):
    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class ParseResult:
    def __init__(self, rows: list[dict], skipped_count: int) -> None:
        self.rows = rows
        self.skipped_count = skipped_count


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    return str(value).strip()


def _is_row_empty(name: str, work_date: str, duration_text: str) -> bool:
    return not name and not work_date and not duration_text


def _is_row_partial(name: str, work_date: str, duration_text: str) -> bool:
    return not name or not work_date or not duration_text


def _parse_work_date(raw_value: Any, excel_row: int) -> str | None:
    if isinstance(raw_value, datetime):
        return raw_value.strftime("%Y-%m-%d")
    if isinstance(raw_value, date):
        return raw_value.strftime("%Y-%m-%d")

    text = _cell_text(raw_value)
    if not DATE_PATTERN.match(text):
        logger.info(
            "Пропуск строки %d: невалидный формат даты '%s'",
            excel_row,
            text,
        )
        return None

    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        logger.info(
            "Пропуск строки %d: невалидная дата '%s'",
            excel_row,
            text,
        )
        return None
    return text


def _parse_duration(raw_value: Any, excel_row: int) -> str | None:
    if raw_value is None:
        return None

    if isinstance(raw_value, str):
        text = raw_value.strip().replace(",", ".")
        if not text or ":" in text:
            logger.info(
                "Пропуск строки %d: невалидная длительность '%s'",
                excel_row,
                raw_value,
            )
            return None
        try:
            value = Decimal(text)
        except InvalidOperation:
            logger.info(
                "Пропуск строки %d: невалидная длительность '%s'",
                excel_row,
                raw_value,
            )
            return None
        return format(value, "f").rstrip("0").rstrip(".") if "." in format(value, "f") else str(value)

    if isinstance(raw_value, (int, float)):
        if isinstance(raw_value, float) and raw_value != raw_value:
            logger.info("Пропуск строки %d: невалидная длительность", excel_row)
            return None
        value = Decimal(str(raw_value))
        normalized = format(value, "f").rstrip("0").rstrip(".")
        return normalized if normalized else "0"

    logger.info(
        "Пропуск строки %d: невалидная длительность '%s'",
        excel_row,
        raw_value,
    )
    return None


def _normalize_header(value: Any) -> str:
    return _cell_text(value)


def parse_time_tracking_xlsx(file_bytes: bytes) -> ParseResult:
    workbook = load_workbook(BytesIO(file_bytes), read_only=True, data_only=True)
    sheet = workbook.active
    rows_iter = sheet.iter_rows(values_only=True)

    try:
        header_row = next(rows_iter)
    except StopIteration:
        missing = list(REQUIRED_COLUMNS)
        raise ParseError(
            f"Отсутствуют обязательные колонки: {', '.join(missing)}"
        )

    headers = [_normalize_header(cell) for cell in header_row]
    column_indexes: dict[str, int] = {}
    for index, header in enumerate(headers):
        if header in REQUIRED_COLUMNS and header not in column_indexes:
            column_indexes[header] = index

    missing_columns = [column for column in REQUIRED_COLUMNS if column not in column_indexes]
    if missing_columns:
        raise ParseError(
            f"Отсутствуют обязательные колонки: {', '.join(missing_columns)}"
        )

    parsed_rows: list[dict] = []
    skipped_count = 0
    row_number = 0

    for excel_row, data_row in enumerate(rows_iter, start=2):
        if not data_row:
            # AICODE-NOTE: Полностью пустая строка завершает парсинг и не входит в счётчик пропусков.
            logger.info(
                "Остановка парсинга на строке %d: полностью пустая строка",
                excel_row,
            )
            break

        name = _cell_text(data_row[column_indexes["Название"]])
        date_raw = data_row[column_indexes["Дата"]]
        duration_raw = data_row[column_indexes["Длительность"]]
        duration_text = _cell_text(duration_raw)
        date_text = _cell_text(date_raw)

        if _is_row_empty(name, date_text, duration_text):
            # AICODE-NOTE: Ниже первой полностью пустой строки данных в файле нет.
            logger.info(
                "Остановка парсинга на строке %d: полностью пустая строка",
                excel_row,
            )
            break

        if _is_row_partial(name, date_text, duration_text):
            skipped_count += 1
            logger.info("Пропуск строки %d: частично пустая строка", excel_row)
            continue

        work_date = _parse_work_date(date_raw, excel_row)
        if work_date is None:
            skipped_count += 1
            continue

        duration = _parse_duration(duration_raw, excel_row)
        if duration is None:
            skipped_count += 1
            continue

        row_number += 1
        parsed_rows.append(
            {
                "row_number": row_number,
                "name": name,
                "work_date": work_date,
                "duration": duration,
            }
        )

    return ParseResult(rows=parsed_rows, skipped_count=skipped_count)
