"""Normalize an explicit wholesale quote once, before any eligibility check."""

from decimal import Decimal as D
import re


def count(text):
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", str(text).lower())
    units = r"(?:units?|pieces?|pcs?|each|ea|ct|count|rolls?|pairs?|pillowcases?|pillows?|bottles?|bars?|boxes|items?)"
    case = r"(?:cases?|cartons?|cs|packs?|pk|box)"
    nested = re.search(
        r"(\d+)\s*(?:packs?|bags?|boxes)\s*(?:x|×|of)\s*(\d+)\s*" + units + r"\b", t
    )
    if re.search(r"\d+\.\d+\s*[- ]?(?:pack|pk|units?\s*/)", t):
        return 0
    if nested:
        return int(nested[1]) * int(nested[2])
    if re.fullmatch(r"\s*\d+\s*[x×]\s*\d+\s*", t):
        a, b = re.split("[x×]", t)
        return int(a) * int(b)
    found = []
    if re.fullmatch(r"\s*" + case + r"\s*[-:/ ]+\s*\d+\s*", t):
        return int(re.search(r"\d+", t)[0])
    if re.fullmatch(r"\s*\d+\s*" + case + r"\s*", t):
        return int(re.search(r"\d+", t)[0])
    for pattern in [
        r"\b" + case + r"\s*(?:of\s*|[:=]\s*)(\d+)\b",
        r"\b(\d+)\s*[- ]?\s*(?:" + units + r"\s*)?(?:/|per|in a)\s*" + case + r"\b",
        r"\b(\d+)\s*[- ]?\s*(?:pack|pk|count|ct)\b",
        r"\b(\d+)\s*" + units + r"\s+(?:case|carton)\b",
    ]:
        found.extend(int(x) for x in re.findall(pattern, t))
    if len(set(found)) > 1:
        return 0
    if len(set(found)) == 1:
        return found[0]
    if re.fullmatch(r"\s*\d+\s*(?:" + units + r")?\s*", t):
        return int(re.search(r"\d+", t)[0])
    return None


def normalize(o, explicit=None):
    if "case_usd" in o:
        return o
    source = o["source"]
    title = o["product"].removeprefix("PER PACK · ")
    n = None
    if explicit is not None:
        n = int(str(explicit)) if str(explicit).isdigit() else 0
    elif source == "SupplyClub":
        n = count(o["specification"])
        if n is None:
            n = count(title)
    elif source == "Contarmarket":
        n = count(title)
    elif source == "Shopify":
        n = count(title)
        if (
            n is None
            and re.search(r"\bcase\b", title, re.I)
            and not re.search(
                r"\b(phone|tablet|pencil|pillow|laptop|carrying|protective|camera|watch|glasses) case\b",
                title,
                re.I,
            )
        ):
            n = 0
        if n is None and not re.search(
            r"\b(?:packs?|pk|cartons?|cases? of|per case|bulk case|case price|case quantity|multipack|cs)\b",
            title,
            re.I,
        ):
            return o
    else:
        return o
    gross = o["unit_usd"]
    if not n or n > 1000000:
        o.update(case_usd=gross, units_per_case=None, unit_usd=None)
    else:
        o.update(
            case_usd=gross,
            units_per_case=n,
            unit_usd=gross / D(n),
            multiple=n,
            moq=n * o["moq"],
        )
    return o
