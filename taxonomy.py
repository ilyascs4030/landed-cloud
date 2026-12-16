import re

BED = {
    "pillowcase": r"pillow ?(?:cases?|covers?|shams?|protectors?)|shams?",
    "mattress protector": r"mattress (?:protectors?|pads?|covers?|encasements?)",
    "fitted sheet": r"fitted (?:bed ?)?sheets?|bottom sheets?",
    "bed sheet": r"bed ?sheets?|flat sheets?|sheet sets?|top sheets?|sheets? for beds?",
    "duvet cover": r"duvet covers?|comforter covers?|quilt covers?",
    "duvet": r"duvets?|comforters?|doonas?|duvet inserts?",
    "quilt": r"quilts?|coverlets?|bedspreads?",
    "blanket": r"blankets?|throws?|afghans?",
    "pillow": r"pillows?|bolsters?",
    "bedding": r"bedding|bed ?linens?|bed sets?|bed in a bag",
}
ATTR = [
    "white black red green blue pink beige grey cream brown yellow purple navy ivory charcoal orange teal",
    "cotton linen silk satin bamboo polyester microfiber wool fleece velvet flannel",
    "floral striped plaid geometric solid checkered embroidered",
    "king queen twin full double single superking",
]


def clean(s):
    return (
        " ".join(re.findall("[a-z0-9]+", str(s).lower()))
        .replace("gray", "grey")
        .replace("microfibre", "microfiber")
        .replace("super king", "superking")
        .replace("stripes", "striped")
    )


def attrs(s):
    return [set(clean(s).split()) & set(g.split()) for g in ATTR]


def cat(s):
    s = clean(s)
    for k, p in BED.items():
        if re.search(r"\b(?:" + p + r")\b", s):
            return k
    return ""


def tokens(s):
    return {
        t.removesuffix("s")
        for t in clean(s).split()
        if t not in "the a and for with of in i want please need buy".split()
    }


def reason(q, title, spec="", pid=""):
    if not q.strip() or (pid and q.casefold() == pid.casefold()):
        return ""
    want = cat(q)
    got = cat(title)
    if want and not re.search(r"\b(?:candles?|wax|wicks?|fuels?)\b", clean(q)):
        bad = re.search(
            r"\b(candles?|wax|wicks?|fuels?|oil|scents?|sprays?|fragrance|laundry|detergent|paper|napkins?|pet|dog|cat|hamster|puppy|litter|animal|horse|rodent|storage|organizer|pattern pdf|dryer|heated pad|bath|soap|chocolate|bags?|boxes|stickers?|clips?|straps?|molds?|moulds?|packaging|pillow mist|pillow talk|cases of fuel)\b",
            clean(title),
        )
        if bad and bad[0] not in clean(q).split():
            return "non-bedding · " + bad[0]
        if not got or (
            want != "bedding"
            and got != want
            and not (want == "bed sheet" and got == "fitted sheet")
        ):
            return (got or "other category") + " · expected " + want
        for a, b in zip(attrs(q), attrs(title + " " + spec)):
            if a and b and not a & b:
                return "conflicting attribute · " + sorted(b)[0]
        return ""
    a = tokens(q)
    b = tokens(title + " " + spec + " " + pid)
    if any(w in a and w not in b for w in ("candle", "wax", "wick", "fuel")):
        return "missing required item"
    if not a or len(a & b) / len(a) < 0.7 or not a & tokens(title + " " + pid):
        return "insufficient keyword overlap"
    return ""
