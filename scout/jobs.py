import re
from html import unescape
from math import isfinite
from urllib.parse import unquote_plus, urlsplit

import httpx
from pydantic import ValidationError

from .models import COUNTRY_CURRENCY, Posting, SearchPage


def text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", value)).split())


def normalized(value: str) -> str:
    return " ".join(re.findall(r"\w+", value.casefold()))


def mapping(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def amount(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if isfinite(number) and 0 < number < 1e12 else None


def public_listing_url(value: object) -> str:
    try:
        parsed = urlsplit(text(value))
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username:
            return ""
    except ValueError:
        return ""
    # Adzuna can put the caller's application ID inside utm_source.
    query = "&".join(
        part for part in parsed.query.split("&")
        if unquote_plus(part.partition("=")[0]).casefold() not in {"utm_source", "app_id", "app_key"}
    )
    return parsed._replace(query=query).geturl()


def posting_from_ad(ad: dict, country: str) -> Posting:
    description = text(ad.get("description"))[:1500]
    low, high = amount(ad.get("salary_min")), amount(ad.get("salary_max"))
    period = str(ad.get("salary_period", "")).casefold()
    period = {"annual": "year", "yearly": "year", "monthly": "month",
              "weekly": "week", "hourly": "hour"}.get(period, period)
    if period not in {"year", "month", "week", "hour"}:
        periods = set(re.findall(r"(?:per\s+|/\s*)(hour|week|month|year)\b", description.casefold()))
        if periods == {"year"} or (not periods and min(low or high or 0, high or low or 0) >= 1000):
            period = "year"
        else:
            period = "unknown"
            # The API does not promise a period. Verify the raw nonannual amounts in the snippet.
            explicit = re.search(
                r"(?:[$£€₹]\s*)?(\d[\d,]*(?:\.\d+)?)"
                r"(?:\s*(?:-|–|to)\s*(?:[$£€₹]\s*)?(\d[\d,]*(?:\.\d+)?))?"
                r"\s*(?:per\s+|/\s*)(hour|week|month)\b",
                description, re.IGNORECASE,
            )
            if explicit and len(periods) == 1:
                amounts = {amount(value.replace(",", "")) for value in explicit.groups()[:2] if value}
                if amounts == {value for value in (low, high) if value is not None}:
                    period = explicit[3].casefold()
    return Posting(
        id=str(ad.get("id") or "")[:100], title=text(ad.get("title"))[:200],
        employer=text(mapping(ad.get("company")).get("display_name"))[:150],
        location=text(mapping(ad.get("location")).get("display_name"))[:150],
        description=description, url=public_listing_url(ad.get("redirect_url")), created=text(ad.get("created")),
        salary_min=low, salary_max=high,
        salary_predicted=str(ad.get("salary_is_predicted")).casefold() not in {"0", "false"},
        currency=text(ad.get("salary_currency")).upper() or COUNTRY_CURRENCY[country],
        period=period,
    )


class Adzuna:
    def __init__(self, app_id: str, app_key: str):
        self.app_id = app_id
        self.app_key = app_key

    def search(self, country: str, title: str, location: str, days: int, page: int) -> SearchPage:
        try:
            response = httpx.get(
                f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}",
                params={
                    "app_id": self.app_id, "app_key": self.app_key, "what": title,
                    "where": location, "max_days_old": days, "results_per_page": 50,
                },
                headers={"Accept": "application/json"}, timeout=12,
            )
        except httpx.TimeoutException:
            return SearchPage(warning="Adzuna timed out.")
        except httpx.HTTPError:
            return SearchPage(warning="Adzuna connection failed.")
        if response.status_code == 429:
            return SearchPage(warning="Adzuna rate limit reached. Try again later.", stop_round=True)
        if response.status_code in {401, 403, 410}:
            return SearchPage(warning="Adzuna rejected the credentials or permissions.", stop_round=True)
        if response.is_error:
            return SearchPage(warning=f"Adzuna returned HTTP {response.status_code}.")
        try:
            result = response.json()
            if not isinstance(result, dict) or not isinstance(result.get("results"), list):
                raise ValueError("Unexpected response")
        except ValueError:
            return SearchPage(warning="Adzuna returned an unreadable search response.")
        postings = []
        malformed = 0
        for item in result["results"]:
            try:
                posting = posting_from_ad(mapping(item), country)
                if not posting.id or not posting.title:
                    raise ValueError("Missing identity")
            except (ValueError, ValidationError):
                malformed += 1
                continue
            postings.append(posting)
        count = result.get("count")
        return SearchPage(
            postings=postings, provider_count=count if type(count) is int and count >= 0 else None,
            warning=f"Skipped {malformed} malformed ads." if malformed else "",
        )


def dedupe(existing: list[Posting], incoming: list[Posting]) -> list[Posting]:
    by_id = {posting.id: posting for posting in existing}
    urls = {posting.url for posting in existing if posting.url}

    def signature(posting: Posting) -> tuple[str, ...]:
        return tuple(normalized(field) for field in (
            posting.title, posting.employer, posting.location, posting.description,
        ))

    signatures = {signature(posting) for posting in existing if posting.employer and posting.description}
    for posting in incoming:
        key = signature(posting)
        has_signature = bool(posting.employer and posting.description)
        if posting.id in by_id or (posting.url and posting.url in urls) or (has_signature and key in signatures):
            continue
        by_id[posting.id] = posting
        if posting.url:
            urls.add(posting.url)
        if has_signature:
            signatures.add(key)
    return list(by_id.values())
