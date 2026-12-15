"""Local, conservative category and image gates. Scores are cosines, not probabilities."""

import re, unicodedata
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
import numpy as np

# A family may have multiple names. Keep glove disciplines separate at the listing gate.
LABELS = {
    "motorcycle gloves": "motorbike riding gloves|armored leather motorcycle gloves with knuckle protectors|motorcycle racing gloves",
    "cycling gloves": "bicycle cycling gloves|fingerless mountain bike gloves",
    "boxing gloves": "padded boxing gloves",
    "gloves": "a pair of gloves|winter gloves|work gloves|sports gloves|fingerless gloves",
    "coffee mug": "a ceramic mug with handle|coffee mug|travel coffee mug",
    "running shoes": "running shoes|athletic sneakers|a running shoe",
    "shoes": "shoes|boots|dress shoes",
    "wristwatch": "a wrist watch|wristwatch|a watch with a dial and strap",
    "handbag": "a handbag|a purse|leather tote bag",
    "backpack": "a backpack|a rucksack",
    "bag": "a bag|a duffel bag|a shoulder bag",
    "other": "an unrecognizable object|a blurry background|a landscape|blank background|a person's face",
}
EXTRA = "paper cups|plastic cups|coffee cup lids|paper plates|takeout containers|paper bags|napkins|straws|water bottle|wallet|t-shirt|hoodie|socks|leggings|jacket|sunglasses|baseball cap|headphones|earbuds|keyboard|computer mouse|USB cable|charger|power bank|phone case|laptop stand|camera|speaker|LED strip|circuit board|cable ties|notebook|pen|scissors|towel|bedding|pillow|dumbbells|yoga mat|kitchen knife|lunch box|cutlery|storage box|candle|soap|toy car|dog collar|bracelet|necklace|lamp|rug|vase|chair|clock|mirror|suitcase|helmet|binder clips|pencil holder|desk mat|ruler|tape dispenser".split(
    "|"
)
LABELS.update({x: x for x in EXTRA})
TYPES = tuple(x for x in LABELS if x != "other")
MIN_VISUAL = 0.64
MIN_TYPE = 0.20
GAP = 0.012


def family(t):
    if t.endswith("gloves"):
        return "gloves"
    if t in ("bag", "handbag", "backpack"):
        return "bag"
    if t in ("shoes", "running shoes"):
        return "shoes"
    return t


@lru_cache(1)
def prototypes():
    from pathlib import Path

    with np.load(Path(__file__).with_name("labels.npz"), allow_pickle=False) as z:
        return z["names"].tolist(), z["vectors"]


def scores(model, v):
    names, matrix = prototypes()
    out = {}
    for name, sim in zip(names, matrix @ v):
        out[name] = max(out.get(name, -1), float(sim))
    return sorted(out.items(), key=lambda x: -x[1])


def detect(model, im):
    result = scores(model, model.image(im))
    name, best = result[0]
    lead = best - next(x for t, x in result if family(t) != family(name))
    if name == "other" or best < MIN_TYPE or lead < GAP:
        return ""
    # These disciplines share silhouettes. Ask, even when the top score looks strong.
    if family(name) == "gloves":
        return "gloves"
    return name


def clean(value):
    return " ".join(
        re.findall("[a-z0-9]+", unicodedata.normalize("NFKD", value).lower())
    )


def title_ok(kind, title):
    s = clean(title)

    def hit(pattern):
        return bool(re.search(r"\b(?:" + pattern + r")\b", s))

    gloves = hit("gloves?|mitts?|mittens?")
    bags = hit(
        "bags?|backpacks?|handbags?|purses?|totes?|satchels?|duffels?|rucksacks?|pouches?|panniers?"
    )
    if family(kind) == "gloves":
        if (
            not gloves
            or bags
            or hit(
                "holders?|clips?|straps?|cases?|cleaners?|dryers?|liners?|storage|display|keychains?|covers?|carriers?|deodorizers?|wraps?|socks?|jackets?|replacement|glove boxes?"
            )
        ):
            return False
        moto = hit(
            "motorcycles?|motorbikes?|moto|motocross|motorcycling|motorcyclists?|dirt bike|mx"
        )
        cycle = hit("cycling|bicycles?|mountain bike|mtb|bicycling|biking|cyclists?")
        box = hit("boxing|muay thai|sparring")
        if kind == "motorcycle gloves":
            return moto and not box
        if kind == "cycling gloves":
            return cycle and not (box or moto)
        if kind == "boxing gloves":
            return box and not (cycle or moto)
        return True
    if gloves:
        return False
    if family(kind) == "bag":
        if not bags or hit(
            "inserts?|organizers?|straps?|charms?|covers?|hooks?|holders?|repair|replacement|paper|trash|gift|dust|laundry|lids?"
        ):
            return False
        if kind == "backpack":
            return hit("backpacks?|rucksacks?")
        if kind == "handbag":
            return hit(
                "handbags?|purses?|totes?|satchels?|shoulder bags?|crossbody bags?|top handle bags?"
            ) and not hit("backpacks?")
        return True
    if kind == "coffee mug":
        return (
            hit("mugs?|coffee cups?")
            and not bags
            and not hit(
                "lids?|sleeves?|holders?|coasters?|racks?|warmers?|replacement|decals?|disposable|paper|stickers?|straws?|saucers?"
            )
        )
    if family(kind) == "shoes":
        return (
            hit("shoes?|sneakers?|trainers?|footwear|boots?")
            and not bags
            and not hit(
                "laces?|insoles?|shoe trees?|socks?|cleaner|spray|polish|storage|rack|charms?|covers?|shoe box|accessories"
            )
        )
    if kind == "wristwatch":
        return (
            hit("watch|watches|wristwatch|wristwatches|smartwatch|smartwatches")
            and not bags
            and not hit(
                "replacement|bands?|straps?|holders?|protectors?|chargers?|cases?|boxes?|bezels?|links?|tools?|stands?|repair|screen|bracelets?"
            )
        )
    tokens = set(x.rstrip("s") for x in s.split())
    return kind in TYPES and all(x.rstrip("s") in tokens for x in clean(kind).split())


def query(kind, text):
    # Never silently replace a confirmed category with a model-generated keyword.
    if kind not in TYPES:
        return ""
    text = text.strip()
    if not text:
        return kind
    if title_ok(kind, text):
        return text
    if (
        clean(text) in ("bike glove", "bike gloves", "glove", "gloves")
        and family(kind) == "gloves"
    ):
        return kind
    return (kind + " " + text)[:200]


def rank(rows, im, model, kind, loader):
    if kind not in TYPES:
        return []
    v = model.image(im)
    # A manual correction can resolve close classes, never force an unrelated family.
    evidence = scores(model, v)
    support = max(x for t, x in evidence if family(t) == family(kind))
    if support < MIN_TYPE or evidence[0][1] - support > 0.032:
        return []
    candidates = [r for r in rows if title_ok(kind, r["product"])]
    # Group identical thumbnail requests, then keep only well supported matches.
    unique = {}
    for o in candidates:
        url = o.get("image")
        if url:
            unique.setdefault(url, []).append(o)
    urls = list(unique)[:20]
    if not urls:
        return []
    result = []
    with ThreadPoolExecutor(2) as pool:
        for url, pic in zip(urls, pool.map(loader, urls)):
            if pic is None:
                continue
            w = model.image(pic)
            sim = float(v @ w)
            if not np.isfinite(sim) or sim < MIN_VISUAL:
                continue
            other, confidence = scores(model, w)[0]
            if family(other) != family(kind) or confidence < MIN_TYPE:
                continue
            small = pic.copy()
            small.thumbnail((380, 380))
            for item in unique[url]:
                result.append(dict(item, visual=sim, thumb=small))
    return sorted(result, key=lambda r: -r["visual"])
