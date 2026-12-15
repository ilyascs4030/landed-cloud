"""User-initiated catalogue calls. No site crawling or scheduled harvesting."""

import json, time, re
from urllib.parse import urlsplit
from decimal import Decimal as D
from concurrent.futures import ThreadPoolExecutor
import visual
from datetime import datetime, timezone
import requests
from intelligence import photo, words as words

PROFILE = (
    "https://shopify.dev/ucp/agent-profiles/2026-08-25/valid-with-capabilities.json"
)
SOURCES = ["Shopify", "SupplyClub"]


def https(url):
    try:
        x = urlsplit(url)
        return (
            url
            if x.scheme == "https"
            and x.hostname
            and not x.username
            and x.port in (None, 443)
            and not re.search(r"[\s\\]", url)
            else ""
        )
    except Exception:
        return ""


def call(url, **kw):
    with requests.request(
        "POST" if "json" in kw else "GET",
        url,
        timeout=(18, 20),
        allow_redirects=False,
        **kw,
    ) as r:
        if r.status_code != 200:
            raise ValueError("HTTP " + str(r.status_code))
        if len(r.content) > 20_000_000:
            raise ValueError("Large response")
        if r.text.lstrip().startswith(("event:", "data:")):
            return next(
                json.loads(l[5:])
                for l in r.text.splitlines()
                if l.startswith("data:") and l[5:].strip().startswith("{")
            )
        return r.json()


def rpc(url, name, args):
    r = call(
        url,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": args},
        },
        headers={"Accept": "application/json, text/event-stream"},
    )
    if "error" in r or r["result"].get("isError"):
        raise ValueError("Provider declined")
    x = r["result"]
    return x.get("structuredContent") or json.loads(x["content"][0]["text"])


def offer(
    source,
    ref,
    title,
    price,
    spec,
    seller,
    url="",
    image="",
    gtin="",
    origin="Unknown",
    moq=None,
    **extras,
):
    cost = D(str(price))
    if not cost.is_finite() or not 0 < cost < 100000000 or not title or not ref:
        raise ValueError("Missing field")
    uid = source + ":" + str(ref).split("/")[-1]
    return dict(
        offer_id=uid,
        product_id=uid,
        source=source,
        supplier=str(seller),
        product=str(title).strip()[:200],
        specification=str(spec)[:200],
        origin=origin or "Unknown",
        unit_usd=cost,
        moq=moq or 1,
        unknown=not moq,
        multiple=1,
        tier_qty="",
        tier_usd="",
        url=https(url),
        image=https(image),
        gtin=gtin,
        **extras,
    )


def shop(q, profile=PROFILE):
    x = rpc(
        "https://catalog.shopify.com/api/ucp/mcp",
        "search_catalog",
        {
            "meta": {"ucp-agent": {"profile": profile}},
            "catalog": {
                "query": q,
                "filters": {"ships_to": {"country": "US"}, "available": True},
            },
        },
    )
    rows = []
    for p in x["products"]:
        for v in p.get("variants", []):
            try:
                if (
                    v["price"]["currency"] != "USD"
                    or not v["availability"]["available"]
                    or not https(v["url"])
                ):
                    continue
                img = (v.get("media") or p.get("media") or [{}])[0].get("url", "")
                title = v.get("title") or p["title"]
                if p["title"].lower() not in title.lower():
                    title = p["title"] + " · " + title
                rows.append(
                    offer(
                        "Shopify",
                        v["id"],
                        title,
                        D(str(v["price"]["amount"])) / 100,
                        "US listing · Verify pack",
                        v["seller"]["name"],
                        v["url"],
                        img,
                        v.get("gtin"),
                    )
                )
            except (KeyError, TypeError, ArithmeticError, ValueError):
                continue
    return rows


def club(q):
    x = rpc(
        "https://mysupplyclub.com/api/mcp", "search_products", {"query": q, "limit": 10}
    )
    rows = []
    for p in x["products"]:
        try:
            if not p.get("purchasable") or p.get("availability") != "available":
                continue
            rows.append(
                offer(
                    "SupplyClub",
                    p["product_id"],
                    p["name"],
                    p["price"],
                    p.get("case_configuration") or "Confirm pack",
                    "SupplyClub",
                    p["url"],
                    p.get("image_url"),
                    p.get("gtin"),
                    moq=1,
                )
            )
        except (KeyError, TypeError, ArithmeticError, ValueError):
            continue
    return rows


def rates():
    r = call("https://open.er-api.com/v6/latest/USD")
    t = r["time_last_update_unix"]
    if (
        r["result"] != "success"
        or r["base_code"] != "USD"
        or not -3600 <= time.time() - t <= 72 * 3600
    ):
        raise ValueError("Stale")
    values = {k: float(r["rates"][k]) for k in ["GBP", "EUR", "PKR"]}
    if not all(0 < v < 100000 for v in values.values()):
        raise ValueError("Rate outside range")
    return datetime.fromtimestamp(t, timezone.utc).strftime("%d %b %Y UTC"), values


def fetch(q, providers, profile=PROFILE):
    funcs = {
        "Shopify": lambda: shop(q, profile),
        "SupplyClub": lambda: club(q),
    }
    rows = {}
    status = []
    with ThreadPoolExecutor(4) as ex:
        jobs = {k: ex.submit(funcs[k]) for k in providers}
        for k, j in jobs.items():
            try:
                items = j.result()
                status.append(f"{k} · {len(items)}")
                rows.update({o["offer_id"]: o for o in items})
            except Exception as err:
                note = (
                    str(err)
                    if re.fullmatch("HTTP [0-9]{3}", str(err))
                    else "unavailable"
                )
                status.append(k + " · " + note)
    return list(rows.values()), status


def barcode(x):
    s = str(x or "").strip()
    if len(s) not in [8, 12, 13, 14] or not re.fullmatch("[0-9]+", s) or int(s) == 0:
        return ""
    if sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(s[::-1])) % 10:
        return ""
    return s.zfill(14)


def group(rows):
    # Only trust explicit trade codes. Similar variants need manual confirmation.
    for o in rows:
        g = barcode(o.get("gtin")) or (barcode(o["product_id"]) if o.get("csv") else "")
        if g:
            o["product_id"] = "GTIN-" + g
    return rows


def suggest(im, clip):
    return visual.detect(clip, im)


def picture(url):
    if not https(url) or urlsplit(url).hostname not in (
        "cdn.shopify.com",
        "krpqmiinrryjzsohllth.supabase.co",
    ):
        return None
    try:
        with requests.get(url, stream=True, timeout=(3, 6), allow_redirects=False) as r:
            if r.status_code != 200:
                return None
            buf = bytearray()
            for block in r.iter_content(65536):
                buf.extend(block)
                if len(buf) > 4_000_000:
                    return None
            return photo(bytes(buf))
    except Exception:
        return None


def rank(rows, im, clip, kind=None):
    return visual.rank(rows, im, clip, kind or suggest(im, clip), picture)
