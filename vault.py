"""Only the visitor's current session holds saved items. No shared database."""

import base64, io, json, hashlib
import streamlit as st


def entries(kind):
    return st.session_state.setdefault("personal", {}).setdefault(kind, {})


def save(kind, name, val):
    d = entries(kind)
    if len(d) >= 100 and name not in d:
        st.warning("Limit reached. Remove a saved item first.")
        st.stop()
    d[name] = val


def remove(kind, name):
    entries(kind).pop(name, None)


def record(name, stamp, amount):
    save("Quotes", name, (history(name) + [(stamp, str(amount))])[-100:])


def history(name):
    return entries("Quotes").get(name, [])


def preview(box, im, width):
    b = io.BytesIO()
    image = im.convert("RGB")
    image.thumbnail((300, 300))
    image.save(b, format="JPEG")
    code = base64.b64encode(b.getvalue()).decode()
    box.markdown(
        f'<img alt="Product preview" width="{width}" style="max-width:100%;border-radius:12px" src="data:image/jpeg;base64,{code}">',
        unsafe_allow_html=True,
    )


def export(label, data, name, mime, **kwargs):
    # Static labels and file names. Only base64 enters the page from visitor data.
    code = base64.b64encode(data.encode() if isinstance(data, str) else data).decode()
    ident = "file" + hashlib.sha256((name + code).encode()).hexdigest()[:24]
    st.html(
        f"""<button type="button" id="{ident}" style="cursor:pointer;font:600 15px sans-serif;border:none;background:#087967;color:white;border-radius:10px;padding:12px;width:100%">{label}</button>
    <script>(()=>{{
      const button=document.getElementById('{ident}');
      if(!button) return;
      button.onclick=()=>{{
        const data=Uint8Array.from(atob('{code}'),x=>x.charCodeAt(0));
        const url=URL.createObjectURL(new Blob([data],{{type:'{mime}'}}));
        const a=document.createElement('a');a.href=url;a.download='{name}';a.click();
        setTimeout(()=>URL.revokeObjectURL(url),2000);
      }};
    }})()</script>""",
        unsafe_allow_javascript=True,
    )


def parse(raw):
    if len(raw) > 200_000:
        raise ValueError
    rows = json.loads(raw)
    if not isinstance(rows, list) or not 1 <= len(rows) <= 100:
        raise ValueError
    items = {}
    for r in rows:
        if type(r) != dict or set(r) != {"query", "need", "cap"}:
            raise ValueError
        q = r["query"]
        if type(q) != str or not q.strip() or len(q) > 240 or not q.isprintable():
            raise ValueError
        for k, n in [("need", 1_000_000), ("cap", 10_000_000)]:
            if type(r[k]) != int or not 1 <= r[k] <= n:
                raise ValueError
        items[q + " · " + str(r["need"]) + " · MOQ " + str(r["cap"])] = r
    return items


def backup():
    rows = entries("Searches")
    if rows:
        export(
            "Download searches",
            json.dumps(list(rows.values()), ensure_ascii=False),
            "Landed_searches.json",
            "application/json",
        )
    file = st.file_uploader("Restore searches", type=["json"], key="backup_file")
    if file and st.button("Import searches"):
        try:
            combined = rows | parse(file.getvalue())
            if len(combined) > 100:
                raise ValueError
            rows.update(combined)
            st.rerun()
        except Exception:
            st.warning("Use a Landed search backup with up to 100 searches.")
