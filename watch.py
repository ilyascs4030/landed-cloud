import json, re
from datetime import datetime, timezone
import streamlit as st
import market as m


def score(flags, conflict):
    return 0 if conflict else sum(w for w, f in zip([25, 25, 20, 10, 20], flags) if f)


def signal(row):
    a, b = row["previous"], row["price"]
    return (
        "Target met"
        if b <= row["target"]
        else "Price down" if b < a else "Price up" if b > a else "Watching"
    )


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def update(r, p):
    r.update(previous=r["price"], price=float(p), checked=stamp())


def parse(raw):
    if len(raw) > 500000:
        raise ValueError
    rows = json.loads(raw)
    if type(rows) != dict or len(rows) > 100:
        raise ValueError
    for k, r in rows.items():
        if (
            not k.strip()
            or len(k) > 500
            or type(r) != dict
            or set(r) != {"name", "price", "previous", "target", "checked", "quantity"}
        ):
            raise ValueError
        if any(
            type(r[i]) not in (int, float) or not 0 < r[i] < 1e10
            for i in ("price", "previous", "target", "quantity")
        ):
            raise ValueError
        if any(type(r[i]) != str or len(r[i]) > 500 for i in ("name", "checked")):
            raise ValueError
    return rows


def save(o, n, p):
    rows = st.session_state.setdefault("watch", {})
    k = (
        str(o["offer_id"])
        + " · "
        + str(n)
        + (" units / case " + str(o["units_per_case"]) if o.get("case_usd") else "")
    )
    if o.get("source") == "Shopify":
        st.caption("Save the listing link only. Reopen to confirm price.")
        return
    target = st.number_input(
        "Target USD / selling unit",
        min_value=0.0001,
        value=max(0.0001, round(float(p) * 0.95, 4)),
        format="%.4f",
        key="target" + k,
    )
    if st.button("Watch price", key="watch" + k):
        if k not in rows and len(rows) >= 100:
            st.warning("Remove an item first.")
            return
        r = rows.setdefault(k, dict(price=float(p)))
        r.update(
            target=target,
            name=(str(o["supplier"]) + " · " + o["product"])[:500],
            quantity=int(n),
        )
        update(r, p)
        st.success("Saved in Settings → Watchlist")


def dashboard():
    rows = st.session_state.setdefault("watch", {})
    with st.expander("Watchlist · " + str(len(rows))):
        st.caption(
            "Session only · Save a backup before leaving. Alerts update after a quote check."
        )
        if rows:
            st.dataframe(
                [
                    dict(
                        Product=v["name"],
                        Qty=v["quantity"],
                        USD=v["price"],
                        Previous=v["previous"],
                        Target=v["target"],
                        Status=signal(v),
                        UTC=v["checked"],
                    )
                    for v in rows.values()
                ],
                hide_index=True,
            )
            k = st.selectbox("Watched offer", list(rows))
            r = rows[k]
            st.text(r["name"])
            st.metric(
                signal(r),
                f'${r["price"]:.4f}',
                f'{r["price"]-r["previous"]:+.4f}',
                delta_color="inverse",
            )
            if (
                k.startswith(("Contarmarket:", "SupplyClub:"))
                and " units / case " not in k
            ):
                st.warning(
                    "Legacy pack quote · remove and save again to track individual units."
                )
            elif k.startswith("Contarmarket:") and st.button(
                "Check current unit price"
            ):
                try:
                    sku = k.split(" · ")[0].split(":", 1)[1]
                    if not re.fullmatch("[A-Za-z0-9._-]{1,80}", sku):
                        raise ValueError
                    o = next(
                        x
                        for x in m.contar("sku:" + sku)
                        if x["offer_id"] == "Contarmarket:" + sku
                        and r["name"] == "Contarmarket · " + x["product"]
                        and (
                            x["packs"] is None
                            or x["packs"] * (x.get("units_per_case") or 0)
                            >= r["quantity"]
                        )
                    )
                    if not o.get("units_per_case") or not k.endswith(
                        " units / case " + str(o["units_per_case"])
                    ):
                        raise ValueError
                    update(r, o["unit_usd"])
                    st.rerun()
                except Exception:
                    st.warning("Exact offer unavailable. Last price retained.")
            p = st.number_input(
                "Confirmed quote USD",
                min_value=0.0001,
                value=float(r["price"]),
                format="%.4f",
                key="price" + k + str(r["checked"]),
            )
            if st.button("Record quote"):
                update(r, p)
                st.rerun()
            if st.button("Remove watch"):
                del rows[k]
                st.rerun()
            st.download_button(
                "Back up watchlist", json.dumps(rows), "watch.json", "application/json"
            )
        f = st.file_uploader("Watchlist backup", type="json")
        if f and st.button("Merge backup · overwrite matches"):
            try:
                st.session_state.watch = parse(json.dumps(rows | parse(f.getvalue())))
                st.rerun()
            except Exception:
                st.warning("Invalid backup or more than 100 products.")


def discovery():
    with st.expander("CatalogHub · public listings"):
        sid = st.text_input("Supplier ID")
        st.caption("First 100 listings · request prices directly")
        if st.button("View catalogue"):
            try:
                if not re.fullmatch("[a-zA-Z0-9_-]{1,100}", sid):
                    raise ValueError
                st.json(
                    m.call(
                        f"https://cataloghub.hopshq.com/api/public/suppliers/{sid}/catalog?limit=100&offset=0"
                    )
                )
            except Exception:
                st.warning("Check the supplier ID or try later.")
