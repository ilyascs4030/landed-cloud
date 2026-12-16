"""Landed • cloud sourcing workspace. Run with streamlit run app.py."""

import watch
import taxonomy as tx
import csv, os, time
from datetime import datetime, timezone
import visual as VISION
import market as M, vault as V
import hashlib
from decimal import Decimal as D

import pandas as pd
import streamlit as st

from engine import calculate, fmt, price, rfq
from get_models import install
from intelligence import Clip, photo, search
from sources import SAMPLE, BuyerFile, Demo

COUNTRY = {
    "United Kingdom (Great Britain)": (
        "GBP",
        "UK Trade Tariff",
        "https://www.gov.uk/trade-tariff",
    ),
    "Germany": (
        "EUR",
        "EU TARIC",
        "https://taxation-customs.ec.europa.eu/online-services/online-services-and-databases-customs/eu-customs-tariff-taric_en",
    ),
    "Pakistan": (
        "PKR",
        "Pakistan Customs Tariff",
        "https://www.fbr.gov.pk/categ/laws/144",
    ),
}


@st.cache_resource(show_spinner="Preparing photo search…")
def vision():
    if os.getenv("LANDED_PHOTO") == "0":
        raise RuntimeError
    install()
    return Clip()


def digest(*a):
    return hashlib.sha256(repr(a).encode()).hexdigest()[:20]


def download(df):
    x = df.copy()
    for c in x:
        x[c] = x[c].map(
            lambda s: (
                "'" + s
                if isinstance(s, str) and s.lstrip().startswith(("=", "+", "-", "@"))
                else s
            )
        )
    return x.to_csv(index=False).encode("utf-8-sig")


from design import CSS, html, offer_card, brand, heading, brief

S = st.session_state


def move(num):
    S.stage = num


def nav(step, title, action=None, disabled=False):
    with st.container(key="nav"):
        a, b = st.columns([1, 2], vertical_alignment="center")
        if step > 1:
            a.button(
                "Back",
                on_click=move,
                args=(step - 1,),
                key=f"back{step}",
                icon=":material/arrow_back:",
                width="stretch",
            )
        b.button(
            title,
            type="primary",
            width="stretch",
            disabled=disabled,
            on_click=action or move,
            args=() if action else (step + 1,),
        )


LIVE = "Online"
DEMO = "Sample"
FILE = "CSV"


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


@st.cache_data(ttl=3600, show_spinner=False)
def rate_feed():
    return M.rates()


def library():
    with st.expander("Saved · this session"):
        V.backup()
        kind = st.radio(
            "Saved",
            ["Searches", "Links", "Quotes"],
            horizontal=True,
            label_visibility="collapsed",
            width="stretch",
        )
        rows = V.entries(kind)
        if not rows:
            st.caption("Nothing saved here yet.")
            return
        name = st.selectbox("Saved item", list(rows))
        val = rows[name]
        if kind == "Searches":

            def restore():
                S.f_source = LIVE
                for k, v in val.items():
                    S["f_" + k + "live"] = v
                S["filelive"] = None
                S.pop("uploadlive", None)
                move(1)

            st.button("Load search", on_click=restore)
        elif kind == "Links":
            st.link_button("Open listing", val["url"])
        else:
            df = pd.DataFrame(V.history(name), columns=["Saved UTC", "USD / unit"])
            st.dataframe(df, hide_index=True)
            if len(df) > 1:
                st.line_chart(pd.to_numeric(df["USD / unit"]))
            V.export("Price history", download(df), "prices.csv", "text/csv")
        st.button("Remove saved item", on_click=V.remove, args=(kind, name))


def fetch_online(q, providers, im, clip, extra, need, cap, strict, kind=None):
    if not providers:
        st.warning("Select a source.")
        st.stop()
    if not q and im is None:
        st.warning("Enter a product or add a photo.")
        st.stop()
    term = VISION.query(kind, q) if im is not None else q
    start = time.time()
    profile = M.https(os.getenv("LANDED_PROFILE", "")) or M.PROFILE
    offers, status = M.fetch(term, providers, profile)
    if (
        im is not None
        and kind in tx.BED
        and kind != "bedding"
        and not q
        and "Shopify" in providers
    ):
        # A broad second page of candidates can contain the same photograph
        # even if the supplier title uses another term for this type.
        more, notes = M.fetch("bedding", ["Shopify"], profile)
        offers = list({o["offer_id"]: o for o in offers + more}.values())
        status.extend("Bedding · " + note for note in notes)
    if "Shopify" in providers and profile == M.PROFILE:
        status.append("Test profile")
    if extra:
        try:
            csvrows = BuyerFile(extra[1]).fetch()
        except (ValueError, csv.Error):
            st.error("Check your supplier CSV.")
            st.stop()
        for o in csvrows:
            o["offer_id"] = "CSV:" + o["offer_id"]
            o["csv"] = True
            offers.append(o)
    accepted = []
    rejected = []
    for o in offers:
        why = tx.reason(term, o["product"], o["specification"], o["product_id"])
        if (
            im is not None
            and kind not in tx.BED
            and not q
            and VISION.title_ok(kind, o["product"])
        ):
            why = ""
        if not why and o["unit_usd"] is None:
            why = f"USD {o['case_usd']} per case · missing or invalid units per case"
            status.append(why)
        if not why and (
            o["moq"] > cap
            or strict
            and o.get("unknown")
            or o.get("packs") is not None
            and o["packs"] * o.get("units_per_case", 1) < need
        ):
            why = "stock or MOQ filter"
        if why:
            rejected.append((len(tx.tokens(term) & tx.tokens(o["product"])), why))
        else:
            accepted.append(o)
    offers = accepted
    status.append(f"{len(offers)} eligible")
    if not offers:
        detail = (
            max(rejected)[1]
            if rejected
            else "no supplier candidates · check source status"
        )
        st.warning("No relevant match found · " + detail)
        st.caption("  /  ".join(status))
        st.stop()
    if im is not None:
        if len(offers) > 250:
            offers = offers[:250]
            status.append("Photo shortlist limited to 250")
        offers = safely(M.rank, offers, im, clip, kind)
        if not offers:
            st.warning(
                "No relevant match found · no usable thumbnail passed the visual cutoff."
            )
            st.caption("  /  ".join(status))
            st.stop()
        status.append(kind.title() + " · " + str(len(offers)) + " visual matches")
    groups = {}
    for o in M.group(offers):
        groups.setdefault(o["product_id"], []).append(o)
    S.batch = dict(
        scope=digest(start, term),
        demo=False,
        online=True,
        term=term,
        need=need,
        cap=cap,
        status=status,
        groups=groups,
        sig=digest(start),
        similar=im is not None,
        start=start,
        stamp=now(),
    )
    move(2)


def links(o):
    if o.get("url"):
        st.link_button("Open listing", o["url"], width="stretch")
    else:
        st.caption(o["source"] + " · " + o["offer_id"])


def bookmark(o, b):
    qty, usd, _ = price(o, b["need"])
    watch.save(o, qty, usd)
    if o.get("url"):
        name = st.text_input(
            "Your bookmark name", key="f_book" + digest(o["offer_id"]), max_chars=80
        )
        if st.button("Save link", disabled=not name.strip()):
            V.save("Links", name.strip(), {"url": o["url"]})
            S.flash = "Saved in Settings"
            st.rerun()
    elif o.get("csv") or (not b["demo"] and not b.get("online")):
        n, u, _ = price(o, b["need"])
        if st.button("Save CSV price"):
            V.record(
                f"{o['supplier']} · {o['product_id']} · {o['offer_id']} · {n} units",
                now(),
                u,
            )
            S.flash = "Price saved in Settings → Quotes"
            st.rerun()


def extra_choices(b, pid, items):
    main = items[0]
    other = [o for k, group in b["groups"].items() if k != pid for o in group]
    if not other:
        return items

    def score(o):
        a = M.words(main["product"])
        x = M.words(o["product"])
        return (len(a & x) / max(1, len(a | x)), o["source"] != main["source"])

    other.sort(key=score, reverse=True)
    with st.expander("Compare similar listings"):
        st.caption("Add only identical sizes, models and packs.")
        lookup = {o["offer_id"]: o for o in other}

        def show(k):
            o = lookup[k]
            return f"{o['supplier']} · {o['product']} · {o['specification']} · USD {display_price(price(o, b['need'])[1])}"

        sel = st.multiselect(
            "I checked these variants",
            list(lookup),
            format_func=show,
            key="f_match" + digest(b["sig"], pid),
            max_selections=4,
        )
    return items + [lookup[k] for k in sel]


def settings():
    with st.container(key="top"):
        a, b = st.columns([4, 1], vertical_alignment="center")
        with a:
            brand()
        with b.popover("Settings", icon=":material/tune:", width="stretch"):
            watch.dashboard()
            library()
            st.caption(
                "Back up searches before refreshing. Search terms go to selected providers."
            )
            st.button("Clear session", on_click=S.clear)
            st.download_button(
                "Catalogue template", SAMPLE.read_bytes(), "catalogue.csv", "text/csv"
            )


def safely(fn, *args):
    try:
        return fn(*args)
    except Exception:
        st.warning("Photo search unavailable. Remove the photo and search by name.")
        st.stop()


def capture(k):
    f = S.get("upload" + k)
    S["file" + k] = (f.name, f.getvalue()) if f else None


def filebox(k, label, types):
    old = S.get("file" + k)
    if old and not S.get("upload" + k):
        st.text(old[0])
        if st.button("Remove " + label.lower(), key="remove" + k):
            S["file" + k] = None
            st.rerun()
    else:
        st.file_uploader(
            label, type=types, key="upload" + k, on_change=capture, args=(k,)
        )
    return S.get("file" + k)


def type_choice(im, raw, model, scope, q):
    ref = digest(scope, raw)
    if S.get("identified", ("",))[0] != ref:
        with st.spinner("Identifying product…"):
            guess = safely(VISION.classify, model, im)
        S.identified = (ref, guess)
    guess, low, others, hints = S.identified[1]
    if low:
        st.caption("Best estimate · alternatives: " + ", ".join(others))
    st.caption(
        "Suggested search · " + " ".join(hints + [guess]) + " · verify attributes"
    )

    types = sorted(VISION.TYPES)
    if guess == "gloves":
        priority = ["motorcycle gloves", "cycling gloves", "boxing gloves", "gloves"]
        types = priority + [x for x in types if x not in priority]
        default = next((x for x in priority[:3] if VISION.title_ok(x, q)), None)
        label = "Gloves · Choose type"
    else:
        default = tx.cat(q) or guess
        label = "Product type" if guess else "Unsure · Choose product type"
    if (
        not guess
        and scope != "live"
        and raw == (SAMPLE.parent / "mug_demo.png").read_bytes()
    ):
        default = "coffee mug"
    a, b = st.columns([1, 4], vertical_alignment="center")
    V.preview(a, im, 92)
    return b.selectbox(
        label,
        types,
        index=types.index(default) if default in types else None,
        format_func=str.title,
        placeholder="Select product type",
        key="f_kind" + ref,
    )


def local_matches(offers, kind, im, model, demo, uploads):
    images = {}
    if demo:
        images["MUG"] = (SAMPLE.parent / "mug_demo.png").read_bytes()
    else:
        for f in uploads or []:
            images[f.name.rsplit(".", 1)[0]] = f.getvalue()

    def load(k):
        try:
            return photo(images[k])
        except (KeyError, ValueError):
            return None

    rows = [dict(o, image=o["product_id"]) for o in offers if o["product_id"] in images]
    valid = VISION.rank(rows, im, model, kind, load)
    matches = {o["offer_id"]: o for o in valid}
    for o in offers:
        if o["offer_id"] in matches:
            o.update(matches[o["offer_id"]])
    return list(dict.fromkeys(o["product_id"] for o in valid))


def first():
    demo = S.get("f_source", LIVE) == DEMO
    online = S.get("f_source", LIVE) == LIVE
    heading(1, demo, online)
    with st.container(key="cardSearch"):
        source = st.radio(
            "Catalogue",
            [LIVE, FILE, DEMO],
            horizontal=True,
            width="stretch",
            key="f_source",
            label_visibility="collapsed",
        )
        if online:
            watch.discovery()
            data = b""
            available = (
                M.SOURCES
                if os.getenv("LANDED_SHOPIFY", "1") != "0"
                else ["SupplyClub", "Contarmarket"]
            )
            with st.expander("Sources & filters"):
                providers = st.multiselect(
                    "Search sources",
                    available,
                    default=available,
                    key="f_providers" + digest(available),
                )
                strict = st.checkbox("Known MOQ only", key="f_strict")
                extra = filebox("extra", "Add supplier CSV", ["csv"])
                st.caption(
                    "USD · Verify export terms. Photos processed on this server. Search words go to selected providers."
                )
        elif demo:
            data = SAMPLE.read_bytes()
        else:
            uploaded = filebox("csv", "Supplier CSV", ["csv"])
            if not uploaded:
                st.caption("Use one product ID per exact variant and pack size.")
                st.download_button(
                    "Case pricing template",
                    (SAMPLE.parent / "cases.csv").read_bytes(),
                    "cases.csv",
                    "text/csv",
                )
                st.download_button(
                    "Download template",
                    SAMPLE.read_bytes(),
                    "catalogue.csv",
                    "text/csv",
                    key="template2",
                )
                return
            data = uploaded[1]
        try:
            offers = [] if online else (Demo() if demo else BuyerFile(data)).fetch()
        except UnicodeError:
            st.error("Save the CSV as UTF-8.")
            return
        except (ValueError, csv.Error) as e:
            st.error(str(e))
            return
        scope = "live" if online else digest(source, data)
        q = st.text_input(
            "Product name",
            placeholder="Name, ID or description",
            icon=":material/search:",
            max_chars=200,
            key="f_query" + scope,
        ).strip()
        hint = ""
        pic = filebox(scope, "Photo (optional)", ["jpg", "jpeg", "png", "webp"])
        im = kind = model = uploads = None
        if pic:
            try:
                im = photo(pic[1])
            except ValueError as e:
                st.error(str(e))
                return
            model = safely(vision)
            if model:
                kind = type_choice(im, pic[1], model, scope, q)
                if not online and not demo:
                    with st.expander("Catalogue photos", expanded=True):
                        images = st.file_uploader(
                            "Name each image by product ID",
                            type=["jpg", "jpeg", "png", "webp"],
                            accept_multiple_files=True,
                            key="photos" + scope + str(S.get("reset" + scope, 0)),
                        )
                        if images and (
                            len(images) > 20 or sum(f.size for f in images) > 20_000_000
                        ):
                            st.warning("Use up to 20 images, 20 MB combined.")
                            return
                        if images:
                            S["images" + scope] = images
                        uploads = S.get("images" + scope, [])
                        if uploads and st.button("Clear catalogue photos"):
                            S.pop("images" + scope, None)
                            S["reset" + scope] = S.get("reset" + scope, 0) + 1
                            st.rerun()
                        st.caption(f"{len(uploads)} images · e.g. MUG.jpg")
            else:
                st.warning("Remove the photo to search by name.")
        a, b = st.columns(2)
        need = a.number_input("Units needed", 1, 1000000, 100, key="f_need" + scope)
        cap = b.number_input(
            "Maximum MOQ",
            1,
            10000000,
            500,
            key="f_cap" + scope,
            help="Exclude offers whose minimum order exceeds your limit.",
        )

        def find():
            if im is not None and not kind:
                st.warning("No close match yet. Select the product type first.")
                st.stop()
            if online:
                with st.spinner("Checking suppliers…"):
                    if im is not None and not model:
                        st.warning("Remove the photo to search by name.")
                        st.stop()
                    fetch_online(
                        q if im is not None else hint.strip() or q,
                        providers,
                        im,
                        model,
                        extra,
                        need,
                        cap,
                        strict,
                        kind,
                    )
                return
            filtered = [
                o
                for o in offers
                if (o.get("packs") is None or o["packs"] >= need) and o["moq"] <= cap
            ]
            if not filtered:
                st.error("No offer meets that MOQ limit. Increase it and try again.")
                st.stop()
            why = [
                tx.reason(q, o["product"], o["specification"], o["product_id"])
                for o in filtered
            ]
            filtered = [o for o, r in zip(filtered, why) if not r]
            if not filtered:
                st.warning("No relevant match found · " + why[0])
                st.stop()
            clip = model
            if im is not None and not clip:
                st.warning("Remove the photo to search by name.")
                st.stop()
            with st.spinner("Comparing product descriptions…"):
                if im is not None:
                    ids = safely(local_matches, filtered, kind, im, clip, demo, uploads)
                else:
                    ids = search(filtered, q, None, clip, hint)

            if not ids:
                st.warning(
                    "No relevant match found · missing photo or insufficient visual agreement."
                    if im is not None
                    else "No matches. Try a shorter name or browse with an empty search."
                )
                st.stop()
            S.batch = dict(
                scope=scope,
                demo=demo,
                need=need,
                groups={k: [o for o in filtered if o["product_id"] == k] for k in ids},
                sig=digest(scope, cap, need, ids),
                similar=bool(clip),
            )
            move(2)

        if st.button("Compare offers  →", type="primary", width="stretch"):
            find()
            st.rerun()
    if demo:
        with st.expander("Try a sample"):
            a, d = st.columns(2)

            def example():
                S["file" + scope] = (
                    "mug_demo.png",
                    (SAMPLE.parent / "mug_demo.png").read_bytes(),
                )
                S["f_query" + scope] = ""

            if not pic:
                a.button(
                    "Use mug photo",
                    on_click=example,
                    icon=":material/coffee:",
                    width="stretch",
                )
            d.download_button(
                "Download demo photo",
                (SAMPLE.parent / "mug_demo.png").read_bytes(),
                "mug_demo.png",
                "image/png",
                width="stretch",
            )
            st.caption("Fictional offers only. No live feeds.")


def display_price(u):
    return (
        format(u, ".8f").rstrip("0").rstrip(".")
        if u >= D("0.00000001")
        else format(u, "f")
    )


def compare(b):
    groups = b["groups"]
    ids = list(groups)

    def label(k):
        o = groups[k][0]
        prefix = f"{o['match']} {o['confidence']}% · " if "match" in o else ""
        if b.get("online"):
            return (
                prefix
                + f"{o['product']} · {o['supplier']} · USD {display_price(price(o, b['need'])[1])}"
            )
        return prefix + f"{k} · {o['product']} — {o['specification']}"

    live = b.get("online")
    if live:
        st.caption("  /  ".join(b["status"]) + " · " + b["stamp"])
        with st.expander("Search options"):
            st.text(b["term"])
            st.caption(
                "US offers · Confirm delivery, stock and pack. Unknown MOQ uses one for estimates."
            )
            if st.button("Save search"):
                V.save(
                    "Searches",
                    b["term"] + " · " + str(b["need"]) + " · MOQ " + str(b["cap"]),
                    dict(query=b["term"], need=b["need"], cap=b["cap"]),
                )
                S.flash = "Saved in Settings"
                st.rerun()
    with st.container(key="cardResults"):
        pid = st.selectbox(
            "Product variant", ids, format_func=label, key="f_pid" + b["sig"]
        )
        if b["similar"]:
            best = groups[pid][0]
            st.caption(
                f"{best['match']} · {best['confidence']}% confidence · {best['reason']} · verify SKU"
            )
        if live:
            if not b["similar"]:
                st.caption("Check pack size and export availability.")
            items = extra_choices(b, pid, groups[pid])
        else:
            items = groups[pid]
        info = []
        for o in items:
            n, u, g = price(o, b["need"])
            info.append(
                {
                    "Offer": o["offer_id"],
                    "Supplier": o["supplier"],
                    "Source": o["source"],
                    "Origin": o["origin"],
                    "MOQ": "?" if o.get("unknown") else o["moq"],
                    "Step": o["multiple"],
                    "Order": n,
                    "Extra": n - b["need"],
                    "Case USD": str(o.get("case_usd", "—")),
                    "Units / case": o.get("units_per_case", "—"),
                    "Unit USD": display_price(u),
                    "Goods USD": fmt(g),
                }
            )
    key = "f_offer" + digest(b["sig"], pid, [o["offer_id"] for o in items])
    st.caption(
        f"{b['need']:,} units requested · USD before freight and tax"
        + (" · MOQ ? = confirm" if live else "")
    )
    if len(info) <= 6:
        idx = S.setdefault(key, 0)
        for start in range(0, len(info), 3):
            for i, col in enumerate(st.columns(min(3, len(info) - start)), start):
                with (
                    col,
                    st.container(
                        key=("cardPick" if i == idx else "cardQuote") + str(i)
                    ),
                ):
                    if live:
                        item = items[i]
                        if item.get("image") and "thumb" not in item:
                            image = M.picture(item["image"])
                            if image is not None:
                                image.thumbnail((380, 380))
                            item["thumb"] = image
                        if len(info) == 1:
                            photo_col, details = st.columns([1, 3])
                        else:
                            photo_col, details = st, st
                        if item.get("thumb") is not None:
                            V.preview(photo_col, item["thumb"], 125)
                        if len(info) > 1:
                            st.text(item["product"])
                        details.text(item["source"] + " · " + item["specification"])
                        if len(info) == 1:
                            with details:
                                offer_card(info[i])
                        else:
                            offer_card(info[i])
                        links(item)
                        if len(info) == 1:
                            continue
                    else:
                        offer_card(info[i])
                    st.button(
                        "Selected" if i == idx else "Select offer",
                        icon=(
                            ":material/check_circle:"
                            if i == idx
                            else ":material/radio_button_unchecked:"
                        ),
                        key="choose" + str(i),
                        width="stretch",
                        on_click=S.__setitem__,
                        args=(key, i),
                    )
    else:
        st.dataframe(pd.DataFrame(info), hide_index=True, width="stretch")
        idx = st.selectbox(
            "Supplier offer",
            range(len(info)),
            format_func=lambda i: (
                f"{info[i]['Supplier']} · {info[i]['Offer']} · USD {info[i]['Goods USD']}"
            ),
            key=key,
        )
    if live:
        if len(info) > 6:
            links(items[idx])
        with st.expander("Save product"):
            bookmark(items[idx], b)
    elif not b["demo"]:
        bookmark(items[idx], b)
    with st.expander("Offer details" if live else "Offer details & export"):
        if live:
            for k, row in enumerate(info):
                st.text(
                    f"{row['Supplier']} · {row['Offer']} · step {row['Step']} · extra {row['Extra']}"
                )
        if len(info) <= 6 and not live:
            st.dataframe(pd.DataFrame(info), hide_index=True, width="stretch")
        if not live:
            V.export(
                "Export offers",
                download(pd.DataFrame(info).assign(Product=label(pid))),
                "Landed_offers.csv",
                "text/csv",
                icon=":material/download:",
            )

    def pick():
        S.offer = items[idx]
        b["selected"] = items
        move(3)

    nav(2, "Calculate landed cost  →", pick)
    with st.expander(f"All matches · {len(ids)}"):
        rows = [
            {
                "Variant": label(k),
                "Supplier prices in USD per unit": " / ".join(
                    f"{o['supplier']}  {display_price(price(o, b['need'])[1])}"
                    for o in items
                ),
            }
            for k, items in groups.items()
        ]
        if not live:
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        else:
            for x in rows:
                st.text(x["Variant"])


def num(box, label, key, value=0, percent=False, fmtstr="%.2f"):
    return box.number_input(
        label,
        0.0,
        100.0 if percent else 1e11,
        float(value),
        step=0.1 if percent else 1.0,
        format=fmtstr,
        key="f_" + key,
    )


def snapshot(key, r, sale=0, channel="Pending"):
    ctx = S.cost
    o = S.offer
    S.setdefault("saved", {})[key] = {
        "Supplier": o["supplier"],
        "Offer": o["offer_id"],
        "Units": ctx["n"],
        "Sellable": ctx["args"][1],
        "FX": ctx["args"][2],
        "Currency": ctx["cur"],
        "Gross": fmt(r["gross"]),
        "Per unit": fmt(r["landed"]),
        "Channel": channel,
        "Price": sale,
        "Contribution": fmt(r["profit"]) if sale else "Not priced",
        **{k: fmt(v) for k, v in ctx["ledger"].items()},
    }


def saved():
    c = S.cost
    b = S.batch
    rows = [
        S.get("saved", {}).get(
            digest(b["scope"], o["offer_id"], c["country"], b["need"])
        )
        for o in b["selected"]
    ]
    rows = [x for x in rows if x]
    if rows and not b.get("online"):
        with st.expander("Saved estimates · " + str(len(rows))):
            st.caption(
                "Last confirmed snapshot per offer for this product, quantity and destination. Edits apply when you save again."
            )
            df = pd.DataFrame(rows)
            st.dataframe(df, hide_index=True)
            V.export(
                "Export saved estimates", download(df), "Landed_costs.csv", "text/csv"
            )


def landed(b):
    o = S.offer
    n, unit, goods = price(o, b["need"])
    if o.get("units_per_case"):
        st.caption(
            f"{n//o['units_per_case']} cases × USD {o['case_usd']} · {o['units_per_case']} per case · USD {display_price(unit)} per unit"
        )
    country = st.selectbox("Import destination", list(COUNTRY), key="f_destination")
    cur, source, url = COUNTRY[country]
    pk = cur == "PKR"
    key = digest(b["scope"], o["offer_id"], country, b["need"])
    brief(o, n, goods, country)
    left, right = st.columns([1, 1.15])
    with left, st.container(key="cardLogistics"):
        st.subheader("Shipping · " + cur)
        initial = 1 if b["demo"] else 0
        if not b["demo"]:
            try:
                stamp, values = rate_feed()
                initial = values[cur]
                st.caption(
                    f"[ExchangeRate-API](https://www.exchangerate-api.com) · {stamp} · {initial:g}"
                )
                if st.button("Apply feed rate"):
                    S["f_" + key + "fx"] = initial
            except Exception:
                st.caption("FX unavailable · Enter manually")
        fx = num(st, cur + " per USD", key + "fx", initial, fmtstr="%.6f")
        if b["demo"] and fx == 1:
            st.caption("Sample exchange rate · 1:1")
        freight = num(st, "Freight & insurance", key + "fr")
        fees = num(st, "Broker & delivery", key + "log")
        damaged = (
            st.number_input("Unsellable units", 0, n - 1, 0, key="f_damage" + key)
            if n > 1
            else 0
        )
    with right, st.container(key="cardCustoms"):
        st.subheader("Import charges · " + cur)
        mode = st.radio(
            "Calculation",
            ["Assessed amounts", "Rates and bases"],
            horizontal=True,
            width="stretch",
            key="f_mode" + key,
            label_visibility="collapsed",
        )
        a, d = st.columns(2)
        if mode == "Assessed amounts":
            dv = num(a, "Basic duty amount", key + "da")
            tv = num(d, "Import sales tax" if pk else "Import VAT", key + "ta")
            dr = tr = 100.0
        else:
            dv = num(a, "Customs value", key + "cv")
            dr = num(d, "Basic duty %", key + "dr")
            tv = num(a, "Taxable import base", key + "vb")
            tr = num(d, "Sales tax %" if pk else "Import VAT %", key + "vr")
        with st.expander("Other levies & tax credits", expanded=pk):
            other = num(st, "Other non-recoverable levies", key + "ex")
            credit = num(st, "Recoverable tax share %", key + "credit", percent=True)
            if pk:
                other = sum(
                    D(str(x))
                    for x in [
                        other,
                        num(st, "Additional customs duty", key + "acd"),
                        num(st, "Regulatory duty", key + "rd"),
                        num(st, "Import income tax", key + "it"),
                    ]
                )
        st.caption("Shipment totals · Avoid double counting")
        with st.expander("How to check your charges"):
            st.write(
                {
                    "GBP": "Great Britain only. Verify customs value and VAT base including applicable destination expenses. Excludes Northern Ireland.",
                    "EUR": "For imports from outside the EU. Verify TARIC and German import VAT separately. Avoid charging duty again on goods in free circulation.",
                    "PKR": "Verify PCT codes, SROs and assessed sales tax base. Import income tax counts as a cost here. Review separately if creditable.",
                }[cur]
            )
            st.caption(
                "No live rates. Assumes tax paid on arrival. Include applicable duties in the import tax base. Verify credits, delivery terms and origin with a broker."
            )
            st.link_button(source, url)
    if not fx:
        st.warning("Enter an exchange rate to continue.")
        nav(3, "Estimate profit  →", disabled=True)
        return
    args = (goods, n - damaged, fx, freight, fees, dv, dr, other, tv, tr, credit)
    r = calculate(*args, 0, 0, 0, 0, 0)
    a, d = st.columns(2)
    a.metric("Gross arrival cost", cur + " " + fmt(r["gross"]))
    d.metric("Landed per sellable unit", cur + " " + fmt(r["landed"]))
    ledger = {
        "Goods": r["goods"],
        "Freight & insurance": freight,
        "Logistics": fees,
        "Basic duty": r["duty"],
        "Other levies": other,
        "Import tax": r["tax"],
        "Less recoverable tax": -r["recover"],
    }
    with st.expander("View cost breakdown"):
        st.table(
            pd.DataFrame(
                {"Component": list(ledger), cur: [fmt(v) for v in ledger.values()]}
            )
        )
    confirmed = st.checkbox(
        "Rates, taxes and zero amounts verified",
        key="f_verify" + digest(key, args, mode),
    )
    S.cost = dict(
        args=args,
        n=n,
        cur=cur,
        key=key,
        country=country,
        verified=confirmed,
        ledger=ledger,
    )
    if confirmed and not b.get("online"):
        if st.button("Save cost estimate"):
            snapshot(key, r)
            st.success("Cost saved for this offer.")
    elif not confirmed:
        st.caption("Provisional · Unconfirmed charges")
    saved()
    nav(3, "Estimate profit  →")


def profit():
    c = S.cost
    cur = c["cur"]
    key = c["key"]
    if not c["verified"]:
        st.caption("Provisional · Check missing costs")
    with st.container(key="cardProfit"):
        channel = st.radio(
            "Selling channel",
            ["Amazon", "eBay", "Other"],
            horizontal=True,
            width="stretch",
            key="f_platform" + key,
        )
        a, b = st.columns(2)
        sale = num(a, "Buyer price incl. sales tax", key + "sale")
        tax = num(b, "Output tax in price", key + "ot")
        rate = num(a, channel + " fee % of price", key + "rate" + channel, percent=True)
        fixed = num(b, "Fixed fee per unit", key + "fixed" + channel)
        delivery = num(st, "Fulfilment, returns and ads per unit", key + "dl")
        if channel != "Other":
            fees = {
                "GBP": (
                    "https://sell.amazon.co.uk/pricing",
                    "https://www.ebay.co.uk/help/selling/fees-credits-invoices/fees-business-sellers?id=4809",
                ),
                "EUR": (
                    "https://sell.amazon.de/en/preisgestaltung",
                    "https://www.ebay.de/verkaeuferportal/verkaufen-bei-ebay/gebuehren-gewerblich",
                ),
            }
            if cur in fees:
                st.link_button(
                    "Check " + channel + " fees", fees[cur][int(channel == "eBay")]
                )
            else:
                st.caption("PKR · Use your selling site's fee schedule.")
            if sale and not rate and not fixed:
                st.warning("Fees set to zero · Enter current seller fees.")
        with st.expander("Fee help"):
            st.caption(
                f"Enter {cur} per unit. For a complex fee, enter it as fixed with a zero percentage. No live fee lookup."
            )
    if tax > sale:
        st.error("Output tax exceeds the buyer price.")
        nav(4, "Review supplier  →", disabled=True)
        return
    r = calculate(*c["args"], sale, tax, rate, fixed, delivery)
    a, b, d = st.columns(3)
    a.metric("Landed per unit", cur + " " + fmt(r["landed"]))
    b.metric("Platform fees", cur + " " + fmt(r["platform"]) if sale else "—")
    d.metric("Contribution per unit", cur + " " + fmt(r["profit"]) if sale else "—")
    if sale:
        st.caption(
            f"Contribution margin: {fmt(r['margin'])}% of buyer price. Before overhead and income tax."
        )
        if (
            c["verified"]
            and not S.batch.get("online")
            and st.button("Save cost and profit")
        ):
            snapshot(key, r, sale, channel)
            st.success("Estimate saved.")
    else:
        st.caption("Price optional for RFQ")
    saved()
    nav(4, "Review supplier  →")


def evidence(o, key):
    st.subheader("Supplier checks")
    st.caption("Tick verified items only.")
    checks = [
        "Business identity verified",
        "Bank beneficiary matches business",
        "Sample or inspection accepted",
        "Current written quote",
        "Payment protection verified",
    ]
    flags = [
        st.checkbox(label, key=key + "trust" + str(i)) for i, label in enumerate(checks)
    ]
    conflict = st.checkbox("Bank details conflict", key=key + "conflict")
    points = watch.score(flags, conflict)
    st.progress(points, text=f"Evidence coverage · {points}/100")
    if conflict or not all(flags[:2]):
        (st.error if conflict else st.warning)(
            "Hold payment. Confirm identity and beneficiary independently."
        )
    elif not all(flags):
        st.warning("Review missing evidence before ordering.")
    st.caption("Self-check only · No guarantee")


def request(o, n, country, key):
    st.subheader("Request a quote")
    dest = st.text_input("Delivery city or postcode", max_chars=90, key=key + "city")
    place = (dest.strip() + ", " if dest.strip() else "") + country
    rid = digest(key, place)
    question = ""
    st.caption("Editable draft · Nothing sent")
    value = st.text_area(
        "Editable RFQ",
        rfq(o, n, place, question),
        height=210,
        key="f_draft" + digest(rid, question),
    )
    return value


def finish(value):
    with st.container(key="nav"):
        a, b = st.columns([1, 2])
        a.button(
            "Back",
            on_click=move,
            args=(4,),
            key="back5",
            icon=":material/arrow_back:",
            width="stretch",
        )
        with b:
            V.export("Download RFQ draft", value, "Landed_RFQ.txt", "text/plain")
    st.button("Return to search", on_click=move, args=(1,), type="tertiary")


def clear_quotes():
    for key in ["batch", "offer", "cost"]:
        S.pop(key, None)
    move(1)


@st.fragment(run_every=20)
def expire():
    if S.get("batch", {}).get("online") and time.time() - S.batch["start"] >= 550:
        clear_quotes()
        st.rerun()


def main():
    st.set_page_config(
        page_title="Landed | Sourcing workspace",
        page_icon="📦",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    for k in list(S):
        if k.startswith("f_"):
            S[k] = S[k]
    if S.get("batch", {}).get("online"):
        if S.stage == 1:
            clear_quotes()
        else:
            expire()
    step = S.setdefault("stage", 1)
    html(CSS)
    # Fixed local script only. Never interpolate uploads or user input.
    st.html(
        f"""<script>/* Internal stage {int(step)} */
        (()=>{{
          const main=document.querySelector('[data-testid="stMain"]');
          if(!main || main.dataset.landedStage==='{int(step)}') return;
          main.dataset.landedStage='{int(step)}';
          const reset=()=>main.scrollTo({{top:0,behavior:"instant"}});
          requestAnimationFrame(reset);
          setTimeout(reset,140);
        }})();
        </script>""",
        unsafe_allow_javascript=True,
    )
    settings()
    if "flash" in S:
        st.toast(S.pop("flash"))
    if step == 1:
        first()
        return
    b = S.batch
    if b.get("online") and time.time() - b["start"] >= 570:
        S.pop("batch", None)
        S.pop("offer", None)
        S.pop("cost", None)
        move(1)
        st.info("Offer window expired. Refresh your search.")
        st.button("Search again")
        return
    heading(step, b["demo"], b.get("online"))
    if step == 2:
        compare(b)
    elif step == 3:
        landed(b)
    else:
        c = S.cost
        brief(S.offer, c["n"], c["args"][0], c["country"])
        if step == 4:
            profit()
        else:
            l, r = st.columns([1, 1.3])
            with l, st.container(key="cardTrust"):
                evidence(S.offer, "f_tr" + c["key"])
            with r, st.container(key="cardDraft"):
                value = request(S.offer, c["n"], c["country"], "f_q" + c["key"])
            finish(value)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        st.warning("This step could not finish. Check your inputs or start again.")
        st.button("Start again", on_click=S.clear)
