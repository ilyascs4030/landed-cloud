"""All shipment charges are additional, never inferred from the country name."""

from decimal import ROUND_HALF_UP
from decimal import Decimal as D


def fmt(x):
    return f"{D(str(x)).quantize(D('.01'), rounding=ROUND_HALF_UP):,.2f}"


def price(o, need):
    if "case_usd" in o:
        size = o["units_per_case"]
        if not size:
            raise ValueError("Confirm units per case before costing")
        cases = (max(need, o["moq"]) + size - 1) // size
        return cases * size, o["case_usd"] / D(size), o["case_usd"] * cases
    n = max(o["moq"], need)
    n = ((n + o["multiple"] - 1) // o["multiple"]) * o["multiple"]
    unit = o["tier_usd"] if o["tier_qty"] and n >= o["tier_qty"] else o["unit_usd"]
    for minimum, discounted in o.get("tiers", []):
        if n >= minimum:
            unit = discounted
    return n, unit, n * unit


def calculate(
    goods,
    units,
    fx,
    freight,
    fees,
    customs,
    duty_rate,
    other,
    vat_base,
    vat_rate,
    credit,
    sale,
    sales_tax,
    fee_rate,
    fixed,
    outbound,
):
    (
        fx,
        freight,
        fees,
        customs,
        duty_rate,
        other,
        vat_base,
        vat_rate,
        credit,
        sale,
        sales_tax,
        fee_rate,
        fixed,
        outbound,
    ) = map(
        lambda n: D(str(n)),
        [
            fx,
            freight,
            fees,
            customs,
            duty_rate,
            other,
            vat_base,
            vat_rate,
            credit,
            sale,
            sales_tax,
            fee_rate,
            fixed,
            outbound,
        ],
    )
    if units <= 0 or fx <= 0 or sales_tax > sale:
        raise ValueError("Check FX, sale tax and quantity.")
    duty = customs * duty_rate / 100
    tax = vat_base * vat_rate / 100
    gross = goods * fx + freight + fees + duty + other + tax
    recover = tax * credit / 100
    landed = (gross - recover) / units
    platform = sale * fee_rate / 100 + fixed
    profit = sale - sales_tax - platform - outbound - landed
    return dict(
        goods=goods * fx,
        duty=duty,
        tax=tax,
        gross=gross,
        recover=recover,
        landed=landed,
        platform=platform,
        profit=profit,
        margin=profit * 100 / sale if sale else None,
    )


def rfq(o, n, destination, question=""):
    question = (
        question
        or "Could you confirm the material, dimensions and exact pack contents?"
    )
    return f"""Subject: Request for quotation – {o["product"]} – {n} selling units

Dear {o["supplier"]} team,

Please quote for {n} selling units of {o["product"]} ({o["specification"]}) for delivery to {destination}. Your listing reference is {o["offer_id"]}.

{question}

Please confirm the minimum order, quantity discounts, sample price, production lead time and terms of payment. Please give the price currency, carton count, dimensions, gross weight, country of manufacture and proposed customs code.

Please itemise freight, insurance, duties and taxes, specifying what is included, the Incoterm and named place, expected delivery time and quote expiry.

Kind regards,
[Buyer name]"""
