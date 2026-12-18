"""Feature-wise cost estimation hints.

These are deterministic starting points that the user is expected to edit.
They are explicitly *not* market prices.
"""
from __future__ import annotations

import re

BASE_PRICES_INR: dict[str, int] = {
    "Website": 12_000,
    "E-commerce store": 15_000,
    "Mobile app": 25_000,
    "Mobile support": 9_000,
    "Product catalogue": 6_000,
    "Checkout flow": 5_000,
    "Online payments": 5_000,
    "Payment provider": 5_000,
    "Admin dashboard": 7_000,
    "Google login": 2_000,
    "User accounts": 4_000,
    "Live order tracking": 8_000,
    "Search": 3_000,
    "Blog": 4_000,
    "Contact form": 1_500,
    "Booking system": 9_000,
    "Notifications": 3_000,
    "Analytics": 4_000,
    "Live chat": 5_000,
    "Subscriptions": 6_000,
    "Inventory management": 7_000,
    "Third-party API": 5_000,
    "Portfolio": 8_000,
    "Home page": 3_000,
    "Landing page": 6_000,
    "CRM": 12_000,
    "SaaS platform": 20_000,
}

# Only the base build is treated as essential. Feature modules default to
# optional so the optimiser has something meaningful to trade off; every entry
# can be reclassified by the user.
ESSENTIAL_BY_DEFAULT = {
    "Website", "E-commerce store", "Mobile app", "SaaS platform",
    "Portfolio", "Landing page", "Home page",
}

PRIORITY_BY_DEFAULT = {
    "Online payments": 5,
    "Booking system": 4,
    "Checkout flow": 4,
    "Product catalogue": 4,
    "Admin dashboard": 4,
    "Mobile support": 4,
    "CRM": 4,
    "Search": 3,
    "Live order tracking": 3,
    "Analytics": 3,
    "Subscriptions": 3,
    "Inventory management": 3,
    "Notifications": 3,
    "Third-party API": 3,
    "Google login": 2,
    "User accounts": 2,
    "Blog": 2,
    "Live chat": 2,
    "Contact form": 2,
}


def _base_key(name: str, canonical_key: str = "") -> str:
    if canonical_key.startswith("feature:website"):
        return "Website"
    if canonical_key.startswith("feature:"):
        slug = canonical_key.split(":", 2)[1]
        for k in BASE_PRICES_INR:
            if k.lower().replace(" ", "_").replace("-", "_") == slug:
                return k
    if name in BASE_PRICES_INR:
        return name
    low = name.lower().strip()
    if re.search(r"\b(?:website|web site|site)\b", low) and not re.search(r"\b(?:e-?commerce|online store|landing page|portfolio|saas)\b", low):
        return "Website"
    return name


def hint_for(name: str, canonical_key: str = "") -> tuple[int, str]:
    """Return (price_paise, reason). Unknown features get a neutral placeholder."""
    base = _base_key(name, canonical_key)
    if base in BASE_PRICES_INR:
        price = BASE_PRICES_INR[base]
        return price * 100, (
            f"Starting estimate for {name.lower()}, based on typical freelance web work. "
            "Edit this figure to match your own rates."
        )
    return 5_000 * 100, (
        "Placeholder estimate because this feature is not in the standard price list. "
        "Replace it with your own price."
    )


def is_optional(name: str, canonical_key: str = "") -> bool:
    return _base_key(name, canonical_key) not in ESSENTIAL_BY_DEFAULT


def default_priority(name: str, canonical_key: str = "") -> int:
    return PRIORITY_BY_DEFAULT.get(_base_key(name, canonical_key), 3)


def project_hint(project, name: str, canonical_key: str = "") -> tuple[int, str]:
    from decimal import Decimal
    from app.services.currency import minor, major
    amount, reason = hint_for(name, canonical_key)
    if project.currency == "INR":
        return amount, reason
    if not project.rate_per_inr:
        return 0, f"Enter a {project.currency} estimate or set a planning exchange rate."
    converted = minor(major(amount, "INR") * Decimal(project.rate_per_inr), project.currency)
    return converted, f"Standard planning estimate converted using your {project.currency} rate."
