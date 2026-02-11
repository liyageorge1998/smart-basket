import os
import json
import re
from typing import Any, Dict, List, Optional
from openai import OpenAI

client = OpenAI(
    api_key=os.getenv("GROQ_API_KEY"),
    base_url="https://api.groq.com/openai/v1"
)

SYSTEM_PROMPT = """
Extract grocery or shopping items from the user prompt.

Rules:
- Grocery items only
- No quantities
- No extra text

Return JSON array only.

Example:
["milk", "bread", "eggs"]
"""


SYSTEM_PROMPT_STRUCTURED = """
Extract grocery/shopping items from the user prompt and return a JSON array.

Each element must be an object with:
- name: string (item name, grocery only)
- quantity: number (use best guess from prompt; if unknown use 1)
- unit: string (one of: pcs, kg, g, l)

Rules:
- Return JSON only (no markdown, no extra text)
- If the user asks for a set of items for an occasion or time period, infer a reasonable grocery list and quantities.
- Keep names generic enough to match catalog items (e.g. "banana", "milk", "popcorn").

Example:
[
  {"name": "banana", "quantity": 5, "unit": "kg"},
  {"name": "popcorn", "quantity": 2, "unit": "pcs"}
]
"""


def clean_items(items):
    cleaned = []

    for item in items:
        item = item.lower().strip()

        # Remove quantities
        item = re.sub(r"\d+\s*(kg|g|l|litre|pcs|pieces)?", "", item)

        # Remove special chars
        item = re.sub(r"[^a-zA-Z\s]", "", item)

        if item:
            cleaned.append(item.strip())

    return list(set(cleaned))


def _normalize_unit(unit: Optional[str]) -> str:
    if not unit:
        return "pcs"

    u = unit.strip().lower()

    if u in {"pc", "pcs", "piece", "pieces", "nos", "no", "count"}:
        return "pcs"
    if u in {"kilo", "kilos", "kilogram", "kilograms", "kg"}:
        return "kg"
    if u in {"gram", "grams", "g"}:
        return "g"
    if u in {"l", "lt", "liter", "litre", "liters", "litres"}:
        return "l"

    return u


def _clean_item_name(name: str) -> str:
    n = (name or "").lower().strip()
    n = re.sub(r"[^a-zA-Z\s]", " ", n)
    n = re.sub(r"\s+", " ", n)
    return n.strip()


def _merge_duplicates(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    merged: Dict[str, Dict[str, Any]] = {}

    for it in items:
        key = f"{it.get('name','')}::{it.get('unit','pcs')}"
        if key not in merged:
            merged[key] = dict(it)
        else:
            try:
                merged[key]["quantity"] = float(merged[key].get("quantity", 0)) + float(it.get("quantity", 0))
            except Exception:
                merged[key]["quantity"] = merged[key].get("quantity", 1)

    return list(merged.values())


def safe_json_parse(text):
    """
    Attempts to parse JSON safely.
    Falls back to regex extraction if broken.
    """

    try:
        return json.loads(text)

    except json.JSONDecodeError:
        candidate = None
        m = re.search(r"(\[.*\]|\{.*\})", text, re.DOTALL)
        if m:
            candidate = m.group(1)

        if candidate:
            try:
                return json.loads(candidate)
            except Exception:
                pass

        # Fallback → return raw text and let caller handle
        return text


def _fallback_extract_items_with_quantities(prompt: str) -> List[Dict[str, Any]]:
    p = (prompt or "").lower()
    p = p.replace("kilo", "kg")
    p = p.replace("litre", "l")
    p = p.replace("liter", "l")

    pattern = re.compile(
        r"(?P<qty>\d+(?:\.\d+)?)\s*(?P<unit>kg|g|l|pcs|pc|pieces|piece)?\s*(?P<name>[a-zA-Z][a-zA-Z\s]{1,40})"
    )

    out: List[Dict[str, Any]] = []
    for m in pattern.finditer(p):
        name = _clean_item_name(m.group("name"))
        if not name:
            continue

        qty_raw = m.group("qty")
        try:
            qty: Any = float(qty_raw)
        except Exception:
            qty = 1

        unit = _normalize_unit(m.group("unit"))
        out.append({"name": name, "quantity": qty, "unit": unit})

    if out:
        return _merge_duplicates(out)

    # If we couldn't find any quantities, fall back to old behavior
    names = clean_items(re.findall(r"[a-zA-Z\s]+", p))
    return [{"name": n, "quantity": 1, "unit": "pcs"} for n in names]


def clean_extracted_items(items: Any) -> List[Dict[str, Any]]:
    cleaned: List[Dict[str, Any]] = []

    if isinstance(items, dict):
        items = items.get("items", [])

    if isinstance(items, str):
        return _fallback_extract_items_with_quantities(items)

    if not isinstance(items, list):
        return []

    for raw in items:
        if isinstance(raw, str):
            name = _clean_item_name(raw)
            if name:
                cleaned.append({"name": name, "quantity": 1, "unit": "pcs"})
            continue

        if not isinstance(raw, dict):
            continue

        name = _clean_item_name(str(raw.get("name", "")))
        if not name:
            continue

        qty_raw = raw.get("quantity", 1)
        try:
            qty = float(qty_raw)
        except Exception:
            qty = 1

        unit = _normalize_unit(raw.get("unit"))
        cleaned.append({"name": name, "quantity": qty, "unit": unit})

    return _merge_duplicates(cleaned)


def extract_items_with_quantities(prompt: str) -> List[Dict[str, Any]]:
    try:
        completion = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT_STRUCTURED},
                {"role": "user", "content": prompt},
            ],
            temperature=0,
        )

        content = completion.choices[0].message.content.strip()
        data = safe_json_parse(content)
        cleaned = clean_extracted_items(data)
        if cleaned:
            return cleaned

        return _fallback_extract_items_with_quantities(prompt)

    except Exception as e:
        print(f"LLM extraction error: {e}")
        return _fallback_extract_items_with_quantities(prompt)


def extract_items(prompt: str):
    extracted = extract_items_with_quantities(prompt)
    return [e["name"] for e in extracted if isinstance(e, dict) and e.get("name")]