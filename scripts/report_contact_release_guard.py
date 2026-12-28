"""Verify the Report AI response invariant inside an immutable local image."""

import re
import subprocess


PROBE = """
from depersonalization import sanitize_tool_result
from report_row_types import normalize_report_rows

for is_preview in (True, False):
    payload = {"success": True, "data": {
        "is_preview": is_preview,
        "columns": ["owner_phone", "Телефон", "owner_id", "Сумма", "Количество", "Артикул"],
        "rows": [
            {"owner_phone": {"fixture": 9}, "Телефон": 23, "owner_id": "0041",
             "Сумма": "48.2500000000", "Количество": "7", "Артикул": "007"},
            {"owner_phone": None, "Телефон": []},
        ],
        "limited": True, "total": 2,
    }}
    original = payload["data"]
    result = normalize_report_rows(sanitize_tool_result(
        payload, report_mode=True, tool_name="get_report_ai_job_data",
    ))
    expected = {"success": True, "data": {**original, "rows": [
        {"owner_phone": "[redacted-phone]", "Телефон": "[redacted-phone]",
         "owner_id": "0041", "Сумма": 48.25, "Количество": 7, "Артикул": "007"},
        {"owner_phone": None, "Телефон": "[redacted-phone]"},
    ]}}
    if result != expected:
        raise SystemExit(1)
print("protected")
"""


def image_protects_report_contacts(image: str, run) -> bool:
    """Fail closed on mismatched identity, isolation errors or missing proof."""
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        return False
    try:
        result = run("docker", "run", "--rm", "--pull=never", "--network", "none",
                     "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                     "--workdir", "/app", "--entrypoint", "python",
                     image, "-B", "-c", PROBE, timeout=45)
    except (OSError, subprocess.SubprocessError):
        return False
    return result == "protected"
