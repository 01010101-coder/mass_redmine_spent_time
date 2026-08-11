from typing import Dict, List


def normalize_cell(raw_value: str) -> str:
    value = raw_value.strip()
    if value.startswith('"') and value.endswith('"') and len(value) >= 2:
        return value[1:-1]
    return value


def clean(raw_value: str) -> str:
    value = normalize_cell(normalize_cell(raw_value))
    if value == "__EMPTY__":
        return ""
    return value


def datatable_to_dicts(datatable: List[List[str]]) -> List[Dict[str, str]]:
    headers = [normalize_cell(cell) for cell in datatable[0]]
    rows = []
    for row in datatable[1:]:
        rows.append({headers[index]: normalize_cell(cell) for index, cell in enumerate(row)})
    return rows


def inline_table_to_dicts(table_text: str) -> List[Dict[str, str]]:
    lines = [line.strip() for line in table_text.splitlines() if line.strip()]
    if not lines:
        return []

    parsed_rows: List[List[str]] = []
    for line in lines:
        if not (line.startswith("|") and line.endswith("|")):
            continue
        cells = [normalize_cell(cell.strip()) for cell in line.strip("|").split("|")]
        parsed_rows.append(cells)

    if not parsed_rows:
        return []
    return datatable_to_dicts(parsed_rows)


def as_bool(raw_value: str) -> bool:
    return normalize_cell(raw_value).lower() == "true"
