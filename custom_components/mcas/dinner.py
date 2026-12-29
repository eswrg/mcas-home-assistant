# Part of a modified version of ARCADIA Integrate MCAS
# SPDX-License-Identifier: GPL-3.0-or-later
# See LICENSE and NOTICE in this integration directory.
#
# Added in the eswrg fork, December 2026.

"""Read the balance out of the MCAS dashboard's dinner money box.

A wrong balance is worse than none, so anything unclear gives no figure.
"""
from __future__ import annotations

from html import unescape
import json
import re
from typing import Any

_HIDDEN = re.compile(r"<(script|style)\b.*?</\1\s*>|<!--.*?-->", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"<[^>]+>")
_MINUS = str.maketrans({"\u2212": "-", "\u2013": "-", "\u2014": "-", "\u00a0": " "})
_AMOUNT = re.compile(
    r"(?P<before>[-(]\s*)?£\s*(?P<inside>[-(]\s*)?"
    r"(?P<number>\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)(?![\d.,]*\d)"
)
_OWED = re.compile(r"\b(debit|overdrawn|owed|owing|arrears)\b[^£]*$", re.IGNORECASE)
_BALANCE_KEYS = {"dinnerbalance", "dinnermoneybalance", "creditbalance", "currentbalance", "balance"}
_TEXT_LIMIT = 200


def _result(balance: float | None, status: str, text: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {"balance": balance, "status": status}
    if balance is None and text:
        # Shown on the sensor only, so an unknown layout can be reported.
        out["text"] = text[:_TEXT_LIMIT]
    return out


def _signed(text: str, match: re.Match[str], start: int) -> float | None:
    """The amount with its sign, or None when a dash could be a separator."""
    value = float(match["number"].replace(",", ""))
    if match["inside"]:
        return -value
    label = text[start : match.start()]
    if match["before"]:
        if match["before"][0] == "(":
            closed = text[match.end() :].lstrip().startswith(")")
            return -value if closed else value
        # "Balance - £5.00" or "Balance-£5.00": a dash after a word may only be
        # punctuation. "-£5.00", ": - £5.00" and "Balance -£5.00" are minus signs.
        attached = match["before"] == "-"
        spaced = label != label.rstrip()
        if label.rstrip()[-1:].isalnum() and not (attached and spaced):
            return None
        return -value
    return -value if _OWED.search(label) else value


def _from_text(text: str) -> dict[str, Any]:
    text = unescape(_TAG.sub(" ", _HIDDEN.sub(" ", text))).translate(_MINUS)
    text = " ".join(text.split())
    if not text:
        return _result(None, "empty")
    found: list[tuple[bool, float | None]] = []
    start = 0
    for match in _AMOUNT.finditer(text):
        label = text[start : match.start()]
        found.append(("balance" in label.casefold(), _signed(text, match, start)))
        start = match.end()
    if not found:
        return _result(None, "no amount found", text)
    # Other amounts (spent today, last payment) don't matter if one is labelled.
    chosen = {value for labelled, value in found if labelled} or {value for _, value in found}
    if len(chosen) > 1:
        return _result(None, "more than one amount", text)
    value = chosen.pop()
    if value is None:
        return _result(None, "sign unclear", text)
    return _result(value + 0.0, "ok")


def _from_json(payload: Any) -> dict[str, Any]:
    values: set[float] = set()
    texts: list[str] = []

    def walk(value: Any, key: str = "") -> None:
        if isinstance(value, dict):
            for name, child in value.items():
                walk(child, str(name).replace("_", "").casefold())
        elif isinstance(value, list):
            for child in value:
                walk(child, key)
        elif isinstance(value, bool):
            return
        elif isinstance(value, (int, float)):
            if key in _BALANCE_KEYS:
                values.add(round(float(value), 2))
        elif isinstance(value, str):
            if key in _BALANCE_KEYS and re.fullmatch(r"\s*-?\d+(\.\d+)?\s*", value):
                values.add(round(float(value), 2))
            elif "£" in unescape(value):
                texts.append(value)

    walk(payload)
    if len(values) == 1:
        return _result(values.pop(), "ok")
    if len(values) > 1:
        return _result(None, "more than one amount")
    if texts:
        return _from_text(" ".join(texts))
    return _result(None, "no amount found")


def read_dinner_widget(status: int, body: str) -> dict[str, Any]:
    """Return {"balance": pounds or None, "status": why, "text": only if unread}."""
    if status != 200:
        return _result(None, f"HTTP {status}")
    payload: Any = (body or "").strip()
    # The box can be HTML, or JSON holding HTML (sometimes encoded twice).
    for _ in range(3):
        if not isinstance(payload, str):
            break
        try:
            payload = json.loads(payload)
        except ValueError:
            break
    if payload in (None, "", [], {}):
        return _result(None, "empty")
    if isinstance(payload, str):
        return _from_text(payload)
    if isinstance(payload, (dict, list)):
        return _from_json(payload)
    if isinstance(payload, (int, float)) and not isinstance(payload, bool) and payload:
        return _result(round(float(payload), 2), "ok")
    return _result(None, "no amount found")
