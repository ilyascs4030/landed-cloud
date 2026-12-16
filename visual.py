"""Local, conservative category and image gates. Scores are cosines, not probabilities."""

import re, unicodedata, subprocess, io
import taxonomy as tx
from pathlib import Path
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
LABELS.update(tx.BED)
TYPES = tuple(x for x in LABELS if x != "other")
MIN_VISUAL = 0.755
MIN_TYPE = 0.20
GAP = 0.012


def family(t):
    if t in tx.BED:
        return "bedding"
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
        with np.load(Path(__file__).with_name("home.npz")) as h:
            return z["names"].tolist() + h["names"].tolist(), np.vstack(
                [z["vectors"], h["vectors"]]
            )


def scores(model, v):
    names, matrix = prototypes()
    out = {}
    for name, sim in zip(names, matrix @ v):
        out[name] = max(out.get(name, -1), float(sim))
    return sorted(out.items(), key=lambda x: -x[1])


def ocr(im):
    buf = io.BytesIO()
    im.save(buf, "PNG")
    try:
        proc = subprocess.run(
            ["tesseract", "stdin", "stdout", "--psm", "11"],
            input=buf.getvalue(),
            capture_output=True,
            timeout=3,
        )
        return clean(proc.stdout.decode(errors="ignore"))[:300]
    except (OSError, subprocess.TimeoutExpired):
        return ""


def classify(model, im):
    v = model.image(im)
    results = [(n, x) for n, x in scores(model, v) if n != "other"]
    name, best = results[0]
    text = ocr(im)
    typed = tx.cat(text)
    if typed and any(k == typed and best - x < 0.055 for k, x in results):
        name = typed
    low = best < MIN_TYPE or best - results[1][1] < GAP
    if family(name) == "gloves":
        name = "gloves"
    hints = []
    if name in tx.BED:
        with np.load(Path(__file__).with_name("traits.npz")) as z:
            sims = dict(zip(z["names"].tolist(), z["vectors"] @ v))
        for words in tx.ATTR[:3]:
            top = sorted(words.split(), key=sims.get, reverse=True)
            if sims[top[0]] - sims[top[1]] > 0.012:
                hints.append(top[0])
    hints.extend(sorted(set().union(*tx.attrs(text))))
    return (
        name,
        low,
        [k for k, x in results if k != name][:3],
        list(dict.fromkeys(hints)),
    )


def detect(model, im):
    return classify(model, im)[0]


def clean(value):
    return " ".join(
        re.findall("[a-z0-9]+", unicodedata.normalize("NFKD", value).lower())
    )


def title_ok(kind, title):
    if kind in tx.BED:
        return not tx.reason(kind, title)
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


def fingerprints(im):
    # Spatial dHash and aligned luminance/color grids at multiple fields of view.
    w, h = im.size
    for f in (0, 0.025, 0.05, 0.08, 0.12):
        a = (
            np.asarray(
                im.convert("RGB").resize(
                    (40, 40), box=(w * f, h * f, w * (1 - f), h * (1 - f))
                ),
                dtype=np.float32,
            )
            / 255
        )
        y = a.mean(axis=2)
        diff = np.stack(np.gradient(y))
        yield a, y, diff


def compare_fp(left, right):
    best = (-1, 0, 0)
    for i, (a, y, g) in enumerate(left):
        for j, (b, z, h) in enumerate(right):
            if i and j and i != j:
                continue
            mask = (abs(g) + abs(h)) > 0.034
            edge = (
                float(((g[mask] > 0) == (h[mask] > 0)).mean())
                if mask.sum() > 50
                else 0.0
            )
            color = 1 - float(abs(a - b).mean())
            structure = float(
                ((y - y.mean()) * (z - z.mean())).mean() / (y.std() * z.std() + 1e-6)
            )
            score = 0.40 * structure + 0.32 * edge + 0.28 * color
            best = max(best, (score, edge, color))
    return best


def rank(rows, im, model, kind, loader):
    if kind not in TYPES:
        return []
    vec = model.image(im)
    evidence = scores(model, vec)
    support = max(x for k, x in evidence if family(k) == family(kind))
    if evidence[0][1] - support > 0.05 and evidence[0][0] != "other":
        return []
    fp = list(fingerprints(im))
    text = set(ocr(im).split())
    unique = {}
    for row in rows:
        if row.get("image") and title_ok(kind, row["product"]):
            unique.setdefault(row["image"], []).append(row)
    urls = list(unique)[:20]
    found = []
    with ThreadPoolExecutor(6) as pool:
        for url, pic in zip(urls, pool.map(loader, urls)):
            if pic is None:
                continue
            score, edge, color = compare_fp(fp, list(fingerprints(pic)))
            v = model.image(pic)
            sim = float(vec @ v)
            if not np.isfinite(sim):
                continue
            shape = min(
                im.width * pic.height / (im.height * pic.width),
                im.height * pic.width / (im.width * pic.height),
            )
            if score >= 0.956 and color >= 0.951 and sim >= 0.89 and shape > 0.85:
                tag = "Exact match"
                points = min(99, round(95 + 4 * score))
                why = "same image fingerprint and colors"
            elif score >= 0.835 and color >= 0.84 and sim >= 0.80 and edge > 0.76:
                tag = "Near-exact"
                points = min(96, round(78 + 18 * score))
                why = "close contours, pattern and visual embedding"
            else:
                if sim < MIN_VISUAL or color < 0.57:
                    continue
                other, conf = scores(model, v)[0]
                if family(other) != family(kind) or conf < MIN_TYPE:
                    continue
                tag = "Similar"
                points = min(89, round(70 * sim + 12 * color + 6 * shape))
                why = "same type and similar appearance"
            small = pic.copy()
            small.thumbnail((380, 380))
            for item in unique[url]:
                shared = {
                    t for t in text & set(clean(item["product"]).split()) if len(t) > 3
                }
                bonus = min(3, len(shared))
                confidence = min(
                    {"Similar": 89, "Near-exact": 96, "Exact match": 99}[tag],
                    points + bonus,
                )
                reason = why + (" · visible text agrees" if bonus else "")
                found.append(
                    dict(
                        item,
                        thumb=small,
                        visual=sim,
                        match=tag,
                        confidence=confidence,
                        reason=reason,
                    )
                )
    return sorted(found, key=lambda r: (-r["confidence"], -r["visual"]))
