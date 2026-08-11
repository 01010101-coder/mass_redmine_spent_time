from io import BytesIO
from typing import Dict, List

from openpyxl import Workbook

from tests.bdd.bdd_utils import clean


def build_xlsx_bytes(rows: List[Dict[str, str]]) -> bytes:
    """Собирает .xlsx в памяти из строк таблицы BDD (первая строка — заголовки)."""
    if not rows:
        raise ValueError("Ожидалась минимум одна строка данных для Excel.")

    headers = list(rows[0].keys())
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(headers)
    for row in rows:
        sheet.append([clean(row.get(header, "")) for header in headers])

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def build_non_xlsx_bytes(file_name: str) -> bytes:
    """Создает содержимое файла не-xlsx для проверки валидации расширения."""
    extension = file_name.rsplit(".", 1)[-1].lower()
    if extension == "csv":
        return "Название,Дата,Длительность\nЗадача,2026-08-10,1.5\n".encode("utf-8")
    if extension == "xls":
        return b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1\x00\x00\x00\x00\x00\x00\x00\x00"
    return b"invalid content"
