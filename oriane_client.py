from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

BASE_URL = "https://connect.oriane.xyz/rest"
DEFAULT_TIMEOUT = 30.0
ACQUIRE_TIMEOUT = 120.0
USER_AGENT = "oriane-dify-plugin/0.1.1"

PLATFORMS = frozenset({"instagram", "tiktok", "youtube"})
PROJECTIONS = frozenset({"basic", "default", "full"})
CONTENT_SORTS = frozenset(
    {
        "publishedAt:desc",
        "publishedAt:asc",
        "viewsCount:desc",
        "interactionsCount:desc",
        "engagementRatePerViews:desc",
        "profileFollowersCount:desc",
        "transcriptRelevance:desc",
        "visualSimilarity:desc",
    }
)
PROFILE_SORTS = frozenset(
    {
        "followersCount:desc",
        "followersCount:asc",
        "createdAt:desc",
        "updatedAt:desc",
    }
)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class OrianeError(ValueError):
    pass


def clean_str(params: dict[str, Any], key: str, max_len: int = 1000) -> str:
    raw = params.get(key)
    if raw is None:
        return ""
    value = str(raw).strip()
    if len(value) > max_len:
        raise OrianeError(f"{key} exceeds maximum length of {max_len} characters.")
    return value


def clean_int(
    params: dict[str, Any],
    key: str,
    default: int | None = None,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int | None:
    raw = params.get(key)
    if raw is None or raw == "":
        return default
    if isinstance(raw, bool):
        raise OrianeError(f"{key} must be an integer.")
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise OrianeError(f"{key} must be an integer.") from exc
    if minimum is not None and value < minimum:
        raise OrianeError(f"{key} must be at least {minimum}.")
    if maximum is not None and value > maximum:
        raise OrianeError(f"{key} must be at most {maximum}.")
    return value


def clean_csv(params: dict[str, Any], key: str, strip_prefix: str = "") -> list[str]:
    raw = clean_str(params, key, max_len=2000)
    if not raw:
        return []
    out: list[str] = []
    for part in raw.split(","):
        item = part.strip()
        if strip_prefix:
            item = item.lstrip(strip_prefix)
        if item:
            out.append(item)
    return out


def clean_choice(params: dict[str, Any], key: str, allowed: frozenset[str], default: str = "") -> str:
    value = clean_str(params, key, max_len=64)
    if not value:
        return default
    if value not in allowed:
        raise OrianeError(f"{key} must be one of: {', '.join(sorted(allowed))}.")
    return value


def clean_date(params: dict[str, Any], key: str) -> str:
    value = clean_str(params, key, max_len=10)
    if value and not DATE_RE.match(value):
        raise OrianeError(f"{key} must use YYYY-MM-DD format.")
    return value


def _extract_error_detail(raw_body: bytes) -> str:
    if not raw_body:
        return ""
    text = raw_body.decode("utf-8", errors="replace").strip()
    try:
        parsed = json.loads(text)
    except ValueError:
        return text[:300]
    if isinstance(parsed, dict):
        for field in ("message", "error", "detail"):
            val = parsed.get(field)
            if isinstance(val, str) and val.strip():
                return val.strip()[:300]
    return text[:300]


def api_request(
    api_key: str,
    method: str,
    path: str,
    *,
    query: dict[str, Any] | None = None,
    body: dict[str, Any] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    key = (api_key or "").strip()
    if not key:
        raise OrianeError("Oriane API key is required.")

    url = f"{BASE_URL}{path}"
    if query:
        filtered = {k: v for k, v in query.items() if v is not None and v != ""}
        if filtered:
            url = f"{url}?{urllib.parse.urlencode(filtered)}"

    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {key}",
        "User-Agent": USER_AGENT,
    }
    data: bytes | None = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            status = resp.status
    except urllib.error.HTTPError as exc:
        detail = _extract_error_detail(exc.read())
        if exc.code == 401:
            raise OrianeError("Authentication failed: check your Oriane API key.") from None
        if exc.code == 402:
            raise OrianeError(
                f"Insufficient Oriane credits{f': {detail}' if detail else ''}."
            ) from None
        if exc.code == 429:
            raise OrianeError("Oriane API rate limit exceeded. Retry shortly.") from None
        raise OrianeError(
            f"Oriane API returned HTTP {exc.code}{f': {detail}' if detail else ''}."
        ) from None
    except urllib.error.URLError as exc:
        raise OrianeError(f"Could not reach Oriane API: {exc.reason}.") from None
    except TimeoutError:
        raise OrianeError("Oriane API request timed out.") from None

    if status not in (200, 201, 206):
        raise OrianeError(f"Unexpected Oriane API status: HTTP {status}.")

    try:
        parsed = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise OrianeError("Oriane API returned invalid JSON.") from None

    if not isinstance(parsed, dict):
        return {"data": parsed}
    return parsed


def validate_api_key(api_key: str) -> dict[str, Any]:
    response = api_request(api_key, "GET", "/workspace")
    return response


def search_contents(api_key: str, params: dict[str, Any]) -> dict[str, Any]:
    shared: dict[str, Any] = {}
    platform = clean_choice(params, "platform", PLATFORMS)
    if platform:
        shared["platform"] = {"includes": [platform]}

    handles = clean_csv(params, "author_handles", strip_prefix="@")
    if handles:
        shared["profileHandle"] = {"exactMatch": {"values": handles}}

    hashtags = clean_csv(params, "hashtags", strip_prefix="#")
    if hashtags:
        shared["hashtags"] = {"exactMatch": {"values": hashtags}}

    min_views = clean_int(params, "min_views", minimum=0)
    if min_views is not None:
        shared["viewsCount"] = {"min": min_views}

    published_after = clean_date(params, "published_after")
    published_before = clean_date(params, "published_before")
    if published_after or published_before:
        published: dict[str, str] = {}
        if published_after:
            published["after"] = published_after
        if published_before:
            published["before"] = published_before
        shared["publishedAt"] = published

    visual_asset_id = clean_str(params, "visual_asset_id", max_len=128)
    if visual_asset_id:
        shared["visualSimilarity"] = {"includes": {"values": [{"assetId": visual_asset_id}]}}

    caption_query = clean_str(params, "caption_query", max_len=300)
    if caption_query:
        shared["caption"] = {"includesFuzzy": {"values": [caption_query]}}

    transcript_query = clean_str(params, "transcript_query", max_len=300)
    if transcript_query:
        shared["transcript"] = {"includesFuzzy": {"values": [transcript_query]}}

    on_screen_query = clean_str(params, "on_screen_query", max_len=300)
    if on_screen_query:
        shared["onScreenText"] = {"includesFuzzy": {"values": [on_screen_query]}}

    query_text = clean_str(params, "query", max_len=300)
    if query_text:
        phrase = {"includesFuzzy": {"values": [query_text]}}
        body: dict[str, Any] = {
            "operator": "or",
            "queries": [
                {"name": "spoken", "operator": "and", "filters": {**shared, "transcript": phrase}},
                {"name": "on_screen", "operator": "and", "filters": {**shared, "onScreenText": phrase}},
                {"name": "caption", "operator": "and", "filters": {**shared, "caption": phrase}},
            ],
        }
    elif shared:
        body = {"operator": "and", "filters": shared}
    else:
        raise OrianeError(
            "Provide at least one filter such as query, caption_query, transcript_query, on_screen_query, hashtags, author_handles, or visual_asset_id."
        )

    projection = clean_choice(params, "projection", PROJECTIONS, default="basic")
    sort = clean_choice(params, "sort", CONTENT_SORTS, default="publishedAt:desc")
    limit = clean_int(params, "limit", default=10, minimum=1, maximum=100)
    offset = clean_int(params, "offset", default=0, minimum=0)

    response = api_request(
        api_key,
        "POST",
        "/contents/search",
        query={"projection": projection, "sort": sort, "limit": limit, "offset": offset},
        body=body,
    )
    return response


def search_profiles(api_key: str, params: dict[str, Any]) -> dict[str, Any]:
    shared: dict[str, Any] = {}
    platform = clean_choice(params, "platform", PLATFORMS)
    if platform:
        shared["platform"] = {"includes": [platform]}

    handles = clean_csv(params, "handles", strip_prefix="@")
    if handles:
        shared["handle"] = {"exactMatch": {"values": handles}}

    min_followers = clean_int(params, "min_followers", minimum=0)
    max_followers = clean_int(params, "max_followers", minimum=0)
    if min_followers is not None or max_followers is not None:
        followers: dict[str, int] = {}
        if min_followers is not None:
            followers["min"] = min_followers
        if max_followers is not None:
            followers["max"] = max_followers
        shared["followersCount"] = followers

    verified = clean_str(params, "verified", max_len=16).lower()
    if verified in ("true", "false"):
        shared["isVerified"] = verified == "true"

    bio_query = clean_str(params, "bio_query", max_len=300)
    if bio_query:
        shared["bio"] = {"includesFuzzy": {"values": [bio_query]}}

    display_name_query = clean_str(params, "display_name_query", max_len=300)
    if display_name_query:
        shared["displayName"] = {"includesFuzzy": {"values": [display_name_query]}}

    query_text = clean_str(params, "query", max_len=300)
    if query_text:
        phrase = {"includesFuzzy": {"values": [query_text]}}
        body: dict[str, Any] = {
            "operator": "or",
            "queries": [
                {"operator": "and", "filters": {**shared, "bio": phrase}},
                {"operator": "and", "filters": {**shared, "displayName": phrase}},
            ],
        }
    elif shared:
        body = {"operator": "and", "filters": shared}
    else:
        raise OrianeError(
            "Provide at least one filter such as query, bio_query, display_name_query, or handles."
        )

    projection = clean_choice(params, "projection", PROJECTIONS, default="basic")
    sort = clean_choice(params, "sort", PROFILE_SORTS, default="followersCount:desc")
    limit = clean_int(params, "limit", default=10, minimum=1, maximum=100)
    offset = clean_int(params, "offset", default=0, minimum=0)

    response = api_request(
        api_key,
        "POST",
        "/profiles/search",
        query={"projection": projection, "sort": sort, "limit": limit, "offset": offset},
        body=body,
    )
    return response


def create_asset(api_key: str, params: dict[str, Any]) -> dict[str, Any]:
    asset_type = clean_choice(params, "asset_type", frozenset({"text", "image"}), default="text")
    if asset_type == "image":
        image_url = clean_str(params, "image_url", max_len=2048)
        if not image_url.startswith("https://"):
            raise OrianeError("image_url must be a public https:// URL when asset_type is image.")
        body: dict[str, Any] = {"type": "image", "image": {"type": "url", "url": image_url}}
    else:
        text = clean_str(params, "text", max_len=1000)
        if not text:
            raise OrianeError("text is required when asset_type is text.")
        body = {"type": "text", "text": text}
    response = api_request(api_key, "POST", "/assets", body=body)
    return response


def acquire_contents(api_key: str, params: dict[str, Any]) -> dict[str, Any]:
    platform = clean_choice(params, "platform", PLATFORMS)
    if not platform:
        raise OrianeError("platform is required (instagram, tiktok, or youtube).")

    handles = clean_csv(params, "author_handles", strip_prefix="@")
    platform_ids = clean_csv(params, "platform_ids")
    if not handles and not platform_ids:
        raise OrianeError("Provide author_handles or platform_ids.")
    if handles and platform_ids:
        raise OrianeError("Provide either author_handles or platform_ids, not both.")

    filters: dict[str, Any] = {"platform": {"includes": [platform]}}
    if handles:
        filters["profileHandle"] = {"exactMatch": {"values": handles}}
    else:
        filters["platformId"] = {"includes": [{"platform": platform, "platformId": item} for item in platform_ids]}

    projection = clean_choice(params, "projection", PROJECTIONS, default="basic")
    max_limit = 50 if projection == "basic" else 15
    limit = clean_int(params, "limit", default=min(10, max_limit), minimum=1, maximum=max_limit)

    response = api_request(
        api_key,
        "POST",
        "/contents/acquire",
        query={"projection": projection, "limit": limit},
        body={"operator": "and", "filters": filters},
        timeout=ACQUIRE_TIMEOUT,
    )
    return response


def acquire_profiles(api_key: str, params: dict[str, Any]) -> dict[str, Any]:
    platform = clean_choice(params, "platform", PLATFORMS)
    if not platform:
        raise OrianeError("platform is required (instagram, tiktok, or youtube).")

    handles = clean_csv(params, "handles", strip_prefix="@")
    if not handles:
        raise OrianeError("handles is required.")

    projection = clean_choice(params, "projection", PROJECTIONS, default="basic")
    limit = clean_int(params, "limit", default=min(len(handles), 20), minimum=1, maximum=20)

    response = api_request(
        api_key,
        "POST",
        "/profiles/acquire",
        query={"projection": projection, "limit": limit},
        body={
            "operator": "and",
            "filters": {
                "platform": {"includes": [platform]},
                "handle": {"exactMatch": {"values": handles}},
            },
        },
        timeout=ACQUIRE_TIMEOUT,
    )
    return response
