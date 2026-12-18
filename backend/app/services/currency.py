"""ISO currency metadata and exact boundary conversions for project amounts."""
from decimal import Decimal, ROUND_HALF_UP
import re

CODES = frozenset("""
AED AFN ALL AMD AOA ARS AUD AWG AZN BAM BBD BDT BHD BIF BMD BND BOB BOV BRL BSD BTN BWP BYN BZD
CAD CDF CHE CHF CHW CLF CLP CNY COP COU CRC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP
GEL GHS GIP GMD GNF GTQ GYD HKD HNL HTG HUF IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF
KPW KRW KWD KYD KZT LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR MWK MXN MXV MYR
MZN NAD NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK
SGD SHP SLE SOS SRD SSP STN SVC SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD USN UYI
UYU UYW UZS VED VES VND VUV WST XAF XCD XCG XOF XPF YER ZAR ZMW ZWG
""".split())
ZERO = frozenset("BIF CLP DJF GNF ISK JPY KMF KRW PYG RWF UGX UYI VND VUV XAF XOF XPF".split())
THREE = frozenset("BHD IQD JOD KWD LYD OMR TND".split())
FOUR = frozenset(("CLF", "UYW"))
SYMBOLS = {"₹": "INR", "rs": "INR", "rs.": "INR", "€": "EUR", "£": "GBP", "$": "USD", "¥": "JPY"}
MARKER = r"(?:" + "|".join(sorted(CODES)) + r"|rs\.?|[₹€£$¥])"
MARKER_BEFORE = rf"(?<![\w])(?P<code>{MARKER})\s*$"
MARKER_AFTER = rf"^\s*(?P<code>{MARKER})(?!\w)"
CODE_BEFORE_SYMBOL = re.compile(r"(?<!\w)([A-Z]{3})\s*[₹€£$¥]\s*$", re.I)
AMOUNT = re.compile(r"\d[\d,]*(?:\.\d+)?")
UNITS = {"k": 1000, "thousand": 1000, "lakh": 100000, "lac": 100000, "crore": 10000000, "million": 1000000}


def digits(code: str) -> int:
    return 0 if code in ZERO else 3 if code in THREE else 4 if code in FOUR else 2


def minor(amount, code: str) -> int:
    return int((Decimal(str(amount)) * 10 ** digits(code)).to_integral_value(rounding=ROUND_HALF_UP))


def major(amount: int, code: str) -> Decimal:
    return Decimal(amount).scaleb(-digits(code))


def format_amount(amount: int, code: str = "INR") -> str:
    value = major(amount, code)
    precision = digits(code) if value % 1 else 0
    return f"{code} {value:,.{precision}f}"


def quoted_amount(quote: str, code: str) -> tuple[int | None, str]:
    matches = list(AMOUNT.finditer(quote))
    if len(matches) != 1:
        return None, ""
    match = matches[0]
    head = quote[:match.start()]
    tail = quote[match.end():]
    suffix = re.match(r"\s*(thousand|million|lakh|lac|crore|k)\b", tail, re.I)
    suffix_currency = re.search(MARKER_AFTER, tail[suffix.end():] if suffix else tail, re.I)
    prefix_currency = re.search(MARKER_BEFORE, head, re.I)
    qualified_symbol = CODE_BEFORE_SYMBOL.search(head)
    qualified_code = qualified_symbol[1].upper() if qualified_symbol else ""
    if qualified_code in CODES:
        marker = qualified_code
    elif suffix_currency and suffix_currency["code"].upper() in CODES:
        marker = suffix_currency["code"]
    else:
        label = prefix_currency or suffix_currency
        marker = label["code"] if label else ""
    if marker == "$" and code in {"USD", "AUD", "CAD", "NZD", "SGD", "HKD", "MXN", "ARS", "CLP", "COP", "UYU"}:
        marker = code
    if marker == "¥" and code == "CNY":
        marker = code
    stated = SYMBOLS.get(marker.lower(), marker.upper()) if marker else code
    if stated != code:
        return None, stated
    factor = UNITS.get(suffix[1].lower(), 1) if suffix else 1
    return minor(Decimal(match[0].replace(",", "")) * factor, code), ""


_CAP_AMOUNT = (
    rf"(?:{MARKER}\s*)?\d+(?:,\d+)*(?:\.\d+)?"
    rf"(?:\s*(?:thousand|million|lakh|lac|crore|k)\b)?(?:\s*{MARKER}(?!\w))?"
)
_EXPLICIT_CAP = re.compile(
    rf"(?P<clause>\b(?:"
    rf"(?:I|we)\s+can\s+(?:approve|authorize|spend|pay)\s+(?:a maximum of|at most|up to)"
    rf"|(?:our|my|the)\s+(?:maximum|total)\s+budget\s+(?:is|of)"
    rf"|(?:our|my|the)\s+budget\s+(?:is capped at|cannot exceed|must not exceed)"
    rf")\s+(?P<amount>{_CAP_AMOUNT}))",
    re.I,
)
_CONDITIONAL_PREFIX = re.compile(r"\b(?:if|assuming|provided(?: that)?|unless|once|previously)\b", re.I)
_CAP_QUALIFIER = re.compile(r"^\s*,?\s*(?:(?:or|to|per|a month|each|if|provided that|subject to)\b|[-–]\s*\d)", re.I)


def explicit_budget_caps(text: str, code: str) -> list[tuple[int | None, str]]:
    """Read exact approval-cap clauses without choosing a referenced quote or estimate."""
    caps = []
    for match in _EXPLICIT_CAP.finditer(text):
        prefix = re.split(r"[.!?;\n]", text[:match.start()])[-1]
        if _CONDITIONAL_PREFIX.search(prefix) or _CAP_QUALIFIER.match(text[match.end():]):
            caps.append((None, match["clause"]))
        else:
            amount, _ = quoted_amount(match["amount"], code)
            caps.append((amount, match["clause"]))
    return caps


def normalize_budget(extraction, code: str) -> None:
    for finding in extraction.findings:
        if finding.field != "budget" or not finding.quote:
            continue
        amount, mismatch = quoted_amount(finding.quote, code)
        if mismatch:
            finding.category = "unclear"
            finding.value = finding.quote
            finding.explanation = f"The client stated {mismatch}. Confirm the budget in {code}."
        elif amount is not None and finding.category == "confirmed":
            finding.value = format_amount(amount, code)
    if extraction.budget_quote:
        extraction.budget_paise, _ = quoted_amount(extraction.budget_quote, code)
