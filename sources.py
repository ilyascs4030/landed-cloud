"""All adapters, including future authorised APIs, must return validated offers."""

import csv
import io
import re
from decimal import Decimal as D
from decimal import InvalidOperation
from pathlib import Path
from typing import Protocol

SAMPLE = Path(__file__).parent / "samples" / "catalogue.csv"
FIELDS = "offer_id product_id product specification supplier source origin unit_usd moq multiple tier_qty tier_usd".split()


class Catalogue(Protocol):
    def fetch(self) -> list[dict]: ...


class BuyerFile:
    def __init__(self, raw):
        self.raw = raw

    def fetch(self):
        return validate(self.raw)


class Demo:
    def fetch(self):
        return validate(SAMPLE.read_bytes())


def validate(raw):
    if len(raw) > 2_000_000:
        raise ValueError("Use a CSV under 2 MB.")
    it = csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    header = next(it, None)
    case_mode = header == FIELDS + ["case_usd", "units_per_case"]
    if not case_mode and header != FIELDS:
        raise ValueError("Use the exact headings and order in the template.")
    offers = []
    ids = set()
    variants = {}
    for n, row in enumerate(it, 2):
        if not row:
            continue
        if case_mode and len(row) == len(FIELDS) + 2:
            case, qty = row[-2:]
            row = row[:-2]
            if case or qty:
                if (
                    row[7]
                    or row[10]
                    or row[11]
                    or row[9] != "1"
                    or not re.fullmatch(r"[1-9][0-9]{0,5}", qty)
                ):
                    raise ValueError(
                        f"Row {n}: use a positive case quantity, blank unit and tiers, and multiple 1."
                    )
                row[7] = case
        elif case_mode:
            raise ValueError(f"Row {n}: missing case columns.")
        if (
            len(row) != len(FIELDS)
            or any(not s.strip() for s in row[:10])
            or any(len(s) > 200 or not s.isprintable() for s in row)
        ):
            raise ValueError(f"Row {n}: check required fields, lengths and formatting.")
        o = dict(zip(FIELDS, map(str.strip, row)))
        if o["offer_id"] in ids:
            raise ValueError(f"Row {n}: duplicate offer ID.")
        ids.add(o["offer_id"])
        key = o["product_id"]
        spec = (o["product"], o["specification"])
        if variants.setdefault(key, spec) != spec:
            raise ValueError(
                f"Row {n}: conflicting product or specification for this ID. Split variants."
            )
        try:
            for k in ["moq", "multiple", "tier_qty"]:
                if k == "tier_qty" and not o[k]:
                    continue
                assert_integer = re.fullmatch("[0-9]{1,7}", o[k])
                if not assert_integer or int(o[k]) < 1:
                    raise ValueError
                o[k] = int(o[k])
            if bool(o["tier_qty"]) != bool(o["tier_usd"]):
                raise ValueError
            for k in ["unit_usd", "tier_usd"]:
                if k == "tier_usd" and not o[k]:
                    continue
                if (
                    not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,6})?", o[k])
                    or D(o[k]) <= 0
                ):
                    raise ValueError
                o[k] = D(o[k])
            if o["tier_qty"] and (
                o["tier_qty"] <= o["moq"] or o["tier_usd"] > o["unit_usd"]
            ):
                raise ValueError
        except (ValueError, InvalidOperation):
            raise ValueError(
                f"Row {n}: enter positive prices and whole quantities. Complete both tier fields or neither."
            ) from None
        if case_mode and case:
            size = int(qty)
            o.update(
                case_usd=o["unit_usd"],
                units_per_case=size,
                unit_usd=o["unit_usd"] / size,
                multiple=size,
                moq=size * o["moq"],
            )
        offers.append(o)
    if not 1 <= len(offers) <= 2000 or len(variants) > 250:
        raise ValueError(
            "Use 1–2,000 offers and at most 250 product IDs per pilot file."
        )
    return offers
