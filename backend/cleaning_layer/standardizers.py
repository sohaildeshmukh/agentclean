"""Pure scalar Split–Validate–Transform operations. No I/O or generated code."""
import ipaddress
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from urllib.parse import urlsplit, urlunsplit
from .base import CellIssue, Options

DATE_FORMATS = {"YYYY-MM-DD": "%Y-%m-%d", "MM/DD/YYYY": "%m/%d/%Y", "DD/MM/YYYY": "%d/%m/%Y"}

class TextOptions(Options):
    target_format: Literal["whitespace"] = "whitespace"
    collapse_internal: bool = False

class DateOptions(Options):
    target_format: Literal["YYYY-MM-DD", "MM/DD/YYYY", "DD/MM/YYYY"] = "YYYY-MM-DD"
    date_order: Literal["reject", "DMY", "MDY"] = "reject"

class DatetimeOptions(Options):
    target_format: Literal["ISO8601"] = "ISO8601"

class EmailOptions(Options):
    target_format: Literal["canonical"] = "canonical"
    lowercase_local: bool = False

class PhoneOptions(Options):
    target_format: Literal["E.164"] = "E.164"
    region: Literal["IN", "US", "GB"] | None = None

class UrlOptions(Options):
    target_format: Literal["canonical"] = "canonical"
    default_scheme: Literal["http", "https"] | None = None

class IpOptions(Options):
    target_format: Literal["compressed"] = "compressed"

class CurrencyOptions(Options):
    target_format: Literal["code_amount"] = "code_amount"
    currency: Literal["USD", "INR", "EUR", "GBP"] | None = None
    decimal_separator: Literal[".", ","] = "."

class PercentageOptions(Options):
    target_format: Literal["percent"] = "percent"
    decimal_separator: Literal[".", ","] = "."

class DurationOptions(Options):
    target_format: Literal["ISO8601"] = "ISO8601"

class TemperatureOptions(Options):
    target_format: Literal["C", "F", "K"] = "C"

def string(value):
    if not isinstance(value, str):
        raise CellIssue("UNSUPPORTED_TYPE")
    if len(value) > 10_000:
        raise CellIssue("VALUE_TOO_LONG")
    return value.strip()

def text(value, options):
    value = string(value)
    return re.sub(r"\s+", " ", value) if options.collapse_internal else value

def date_value(value, options):
    if isinstance(value, datetime):
        if value.time().isoformat() != "00:00:00" or value.tzinfo:
            raise CellIssue("DATETIME_WOULD_LOSE_INFORMATION")
        parsed = value.date()
    elif isinstance(value, date):
        parsed = value
    else:
        raw = string(value)
        match = re.fullmatch(r"(\d{4})([-/])(\d{1,2})\2(\d{1,2})", raw)
        if match:
            year, _, month, day = match.groups()
        else:
            match = re.fullmatch(r"(\d{1,2})([-/])(\d{1,2})\2(\d{4})", raw)
            if match:
                a, _, b, year = match.groups()
                a, b = int(a), int(b)
                if a <= 12 and b <= 12 and a != b and options.date_order == "reject":
                    raise CellIssue("AMBIGUOUS_DATE")
                if options.date_order == "DMY" or (options.date_order == "reject" and a > 12):
                    day, month = a, b
                else:
                    month, day = a, b
            else:
                parsed = None
                for pattern in ("%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d %B %Y"):
                    try:
                        parsed = datetime.strptime(raw, pattern).date()
                        break
                    except ValueError:
                        pass
                if parsed is None:
                    raise CellIssue("INVALID_DATE")
                return parsed.strftime(DATE_FORMATS[options.target_format])
        try:
            parsed = date(int(year), int(month), int(day))
        except ValueError as exc:
            raise CellIssue("INVALID_DATE") from exc
    return parsed.strftime(DATE_FORMATS[options.target_format])

def datetime_value(value, options):
    if isinstance(value, datetime):
        parsed = value
    else:
        raw = string(value)
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})?", raw):
            raise CellIssue("INVALID_DATETIME")
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError as exc:
            raise CellIssue("INVALID_DATETIME") from exc
    return parsed.isoformat()

def hostname(value):
    try:
        host = value.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise CellIssue("INVALID_HOST") from exc
    if len(host) > 253 or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part) for part in host.split(".")):
        raise CellIssue("INVALID_HOST")
    return host

def email(value, options):
    raw = string(value)
    if len(raw) > 254 or raw.count("@") != 1:
        raise CellIssue("INVALID_EMAIL")
    local, host = raw.rsplit("@", 1)
    if not re.fullmatch(r"[A-Za-z0-9!#$%&'*+/=?^_\x60{|}~.-]{1,64}", local) or local.startswith(".") or local.endswith(".") or ".." in local:
        raise CellIssue("INVALID_EMAIL")
    host = hostname(host)
    if "." not in host:
        raise CellIssue("INVALID_EMAIL")
    return (local.lower() if options.lowercase_local else local) + "@" + host

def phone(value, options):
    raw = string(value)
    if not re.fullmatch(r"\+?[0-9 ()\-.]+", raw) or raw.count("(") != raw.count(")"):
        raise CellIssue("INVALID_PHONE")
    digits = re.sub(r"[ ()\-.]", "", raw)
    if digits.startswith("+"):
        if not re.fullmatch(r"\+[1-9]\d{7,14}", digits):
            raise CellIssue("INVALID_PHONE")
        return digits
    if options.region is None:
        raise CellIssue("PHONE_REGION_REQUIRED")
    prefix = {"IN": "91", "US": "1", "GB": "44"}[options.region]
    if options.region in {"IN", "GB"} and digits.startswith("0"):
        digits = digits[1:]
    if options.region == "US" and len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if not re.fullmatch(r"[1-9]\d{9}", digits):
        raise CellIssue("UNSUPPORTED_NATIONAL_PHONE")
    return "+" + prefix + digits

def url(value, options):
    raw = string(value)
    if re.search(r"[\s\\\x00-\x1f]", raw):
        raise CellIssue("INVALID_URL")
    if "://" not in raw:
        if options.default_scheme is None:
            raise CellIssue("URL_SCHEME_REQUIRED")
        raw = options.default_scheme + "://" + raw
    try:
        parts = urlsplit(raw)
        if parts.scheme.lower() not in {"http", "https"} or not parts.hostname or parts.username is not None or parts.password is not None:
            raise CellIssue("INVALID_URL")
        host = parts.hostname
        host = "[" + ipaddress.IPv6Address(host).compressed + "]" if ":" in host else hostname(host)
        port = parts.port
        if port is not None and not 1 <= port <= 65535:
            raise CellIssue("INVALID_URL_PORT")
        netloc = host + (":" + str(port) if port is not None else "")
        return urlunsplit((parts.scheme.lower(), netloc, parts.path, parts.query, parts.fragment))
    except (ValueError, UnicodeError) as exc:
        raise CellIssue("INVALID_URL") from exc

def ip(value, options):
    raw = string(value)
    if "%" in raw:
        raise CellIssue("IP_ZONE_UNSUPPORTED")
    try:
        return ipaddress.ip_address(raw).compressed
    except ValueError as exc:
        raise CellIssue("INVALID_IP") from exc

def number(raw, separator):
    grouping = "," if separator == "." else "."
    escaped, group = re.escape(separator), re.escape(grouping)
    if not re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:" + group + r"\d{3})+)(?:" + escaped + r"\d+)?", raw):
        raise CellIssue("INVALID_NUMBER_FORMAT")
    result = Decimal(raw.replace(grouping, "").replace(separator, "."))
    if len(result.as_tuple().digits) > 24:
        raise CellIssue("NUMBER_OUT_OF_RANGE")
    return result

def decimal_text(value):
    raw = format(value, "f")
    return raw.rstrip("0").rstrip(".") if "." in raw else raw

def currency(value, options):
    raw = string(value)
    canonical = re.fullmatch(r"(USD|INR|EUR|GBP) ([+-]?\d+\.\d{2})", raw)
    if canonical:
        code, amount = canonical.groups()
        if options.currency and options.currency != code:
            raise CellIssue("CURRENCY_MISMATCH")
        return code + " " + amount
    match = re.fullmatch(r"(USD|INR|EUR|GBP|[$€£₹])?\s*(\(?[+-]?[0-9.,]+\)?)\s*(USD|INR|EUR|GBP)?", raw, re.I)
    if not match:
        raise CellIssue("INVALID_CURRENCY")
    prefix, amount, suffix = match.groups()
    symbol = (prefix or suffix or "").upper()
    if prefix and suffix:
        raise CellIssue("MULTIPLE_CURRENCY_MARKERS")
    code = {"€": "EUR", "£": "GBP", "₹": "INR"}.get(symbol, symbol if symbol != "$" else None)
    if symbol == "$" and options.currency != "USD":
        raise CellIssue("CURRENCY_REQUIRED")
    code = code or options.currency
    if code is None:
        raise CellIssue("CURRENCY_REQUIRED")
    if options.currency and code != options.currency:
        raise CellIssue("CURRENCY_MISMATCH")
    negative = amount.startswith("(") and amount.endswith(")")
    if negative:
        amount = amount[1:-1]
        if amount.startswith(("+", "-")):
            raise CellIssue("INVALID_CURRENCY")
    value = number(amount, options.decimal_separator)
    if negative:
        value = -value
    if value != value.quantize(Decimal(".01")):
        raise CellIssue("CURRENCY_PRECISION_LOSS")
    return code + " " + format(value, ".2f")

def percentage(value, options):
    raw = string(value)
    if not raw.endswith("%"):
        raise CellIssue("PERCENT_UNIT_REQUIRED")
    value = number(raw[:-1].strip(), options.decimal_separator)
    return decimal_text(value).replace(".", options.decimal_separator) + "%"

def duration(value, options):
    raw = string(value).upper()
    if sum(character.isdigit() for character in raw) > 24:
        raise CellIssue("NUMBER_OUT_OF_RANGE")
    canonical = re.fullmatch(r"PT(\d+(?:\.\d+)?)S", raw)
    if canonical:
        return "PT" + decimal_text(Decimal(canonical[1])) + "S"
    iso = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", raw)
    clock = re.fullmatch(r"(\d+):([0-5]\d):([0-5]\d)", raw)
    units = re.fullmatch(r"(?:(\d+)\s*H\s*)?(?:(\d+)\s*M(?:IN)?\s*)?(?:(\d+(?:\.\d+)?)\s*S)?", raw)
    match = iso or clock or units
    if not match or not any(match.groups()):
        raise CellIssue("INVALID_DURATION")
    h, m, s = (Decimal(part or "0") for part in match.groups())
    return "PT" + decimal_text(h * 3600 + m * 60 + s) + "S"

def temperature(value, options):
    raw = string(value).upper().replace("°", "")
    match = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)\s*([CFK])", raw)
    if not match:
        raise CellIssue("TEMPERATURE_UNIT_REQUIRED")
    value, unit = Decimal(match[1]), match[2]
    if len(value.as_tuple().digits) > 18:
        raise CellIssue("NUMBER_OUT_OF_RANGE")
    celsius = (value - 32) * Decimal(5) / 9 if unit == "F" else value - Decimal("273.15") if unit == "K" else value
    if celsius < Decimal("-273.15"):
        raise CellIssue("BELOW_ABSOLUTE_ZERO")
    result = celsius * 9 / 5 + 32 if options.target_format == "F" else celsius + Decimal("273.15") if options.target_format == "K" else celsius
    result = value if unit == options.target_format else result.quantize(Decimal(".000001"))
    return decimal_text(result) + " " + options.target_format
