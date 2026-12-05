"""Stable ministry names across renames and mergers (2015-2026), for grouping answers.

The raw `ministry` field is kept as is (the student model was trained and scored on it). `standard()`
maps each raw name to the ministry's current name, so a ministry's answers stay together across a
rename. A merger maps to the ministry it became part of.

One exception: COMMUNICATIONS AND INFORMATION TECHNOLOGY (to Jul 2016) was split into Communications and
Electronics & IT. Its answers can't be assigned to either side without reading them, so it keeps its own
name, as does the PRIME MINISTER (3 answers).
"""

import re

RENAMED = {  # old name -> current name; the same ministry
    "AGRICULTURE": "AGRICULTURE AND FARMERS WELFARE",  # Aug 2015
    "AYURVEDA,YOGA & NATUROPATHY,UNANI,SIDDHA AND HOMEOPATHY (AYUSH)": "AYUSH",  # short form from 2024
    "COMMUNICATION": "COMMUNICATIONS",  # spelling, 2024-25
    "ENVIRONMENT, FORESTS AND CLIMATE CHANGE": "ENVIRONMENT, FOREST AND CLIMATE CHANGE",  # spelling
    "HEAVY INDUSTRIES AND PUBLIC ENTERPRISES": "HEAVY INDUSTRIES",  # Jul 2021, Public Enterprises moved to Finance
    "HUMAN RESOURCE DEVELOPMENT": "EDUCATION",  # Jul 2020
    "SHIPPING": "PORTS, SHIPPING AND WATERWAYS",  # Nov 2020
}

MERGED = {  # old ministry -> the ministry it became part of
    "DRINKING WATER AND SANITATION": "JAL SHAKTI",  # May 2019
    "WATER RESOURCES, RIVER DEVELOPMENT AND GANAGA REJUVENATION": "JAL SHAKTI",  # May 2019 ("GANAGA" sic)
    "HOUSING AND URBAN POVERTY ALLEVIATION": "HOUSING AND URBAN AFFAIRS",  # Jul 2017
    "URBAN DEVELOPMENT": "HOUSING AND URBAN AFFAIRS",  # Jul 2017
    "OVERSEAS INDIAN AFFAIRS": "EXTERNAL AFFAIRS",  # Jan 2016
}


def clean(name: str | None) -> str | None:
    """Upper case, single spaces, a space after commas."""
    if name is None:
        return None
    name = re.sub(r"\s*,\s*", ", ", name.strip().upper())
    return re.sub(r"\s+", " ", name)


_MAP = {clean(k): v for k, v in {**RENAMED, **MERGED}.items()}


def standard(name: str | None) -> str | None:
    """Current name of the ministry that gave this answer."""
    c = clean(name)
    return _MAP.get(c, c)
