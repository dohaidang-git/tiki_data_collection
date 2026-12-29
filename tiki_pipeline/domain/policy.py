"""Shared rules for retry windows, batch numbering and product validation."""

PART_SIZE = 1000
COOLDOWN = 150
RETRIES = 3


def retry_delay(attempt: int, status: int | None, retry_after: float) -> float:
    """Attempt is one-based."""
    return 5 * attempt if status is None else max(COOLDOWN, retry_after)


def normalize(data, product_id, clean_description):
    if not isinstance(data, dict) or data.get("id") != product_id:
        raise ValueError("Unexpected response or product ID")
    product = {key: data[key] for key in ("id", "name", "url_key", "price")}
    product["description"] = clean_description(data["description"] or "")
    product["images"] = list(dict.fromkeys(
        img["base_url"] for img in (data.get("images") or [])
        if isinstance(img, dict) and img.get("base_url")
    ))
    return product
