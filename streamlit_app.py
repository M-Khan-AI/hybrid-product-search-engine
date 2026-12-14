"""Streamlit wrapper for the VoltMart product search.

Two modes (pick in the sidebar):
  1. Embedded UI  - loads YOUR existing static front-end (index.html + its local
                    CSS/JS files) inside Streamlit. API calls made by the page
                    are redirected to API_URL. The browser calls the FastAPI
                    backend directly, so the backend needs a public HTTPS URL
                    and CORS enabled.
  2. Native UI    - Streamlit itself calls the API with `requests`
                    (server-side), so no CORS is needed.
"""
import json
import os
import re
from pathlib import Path

import requests
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="VoltMart Search", page_icon="🔎", layout="wide")

HERE = Path(__file__).parent


def get_api_url() -> str:
    """Priority: Streamlit secret -> environment variable -> localhost."""
    try:
        if "API_URL" in st.secrets:
            return str(st.secrets["API_URL"]).rstrip("/")
    except Exception:
        pass  # no secrets file present
    return os.getenv("API_URL", "http://localhost:8000").rstrip("/")


def normalise(payload):
    """Accept either a list of items or {'results': [...]}."""
    items = payload if isinstance(payload, list) else payload.get("results", [])
    out = []
    for it in items:
        out.append(
            {
                "name": it.get("name") or it.get("title") or "Unnamed product",
                "image": it.get("image") or it.get("image_url") or "",
                "score": it.get("score", it.get("relevance")),
            }
        )
    return out


def search_api(api_url: str, query: str):
    resp = requests.get(f"{api_url}/search", params={"q": query}, timeout=30)
    resp.raise_for_status()
    return normalise(resp.json())


def get_setting(name: str, default: str = "") -> str:
    try:
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass
    return os.getenv(name, default)


def find_frontend():
    """Locate the folder holding the existing front-end's index.html.

    Set FRONTEND_DIR (env var or Streamlit secret) if yours is somewhere unusual.
    """
    candidates = [get_setting("FRONTEND_DIR"), ".", "frontend", "docs", "public", "static", "web", "src"]
    for c in candidates:
        if c is not None and (HERE / c / "index.html").exists():
            return (HERE / c).resolve()
    return None


def _is_local(ref: str) -> bool:
    return not re.match(r"^(?:[a-z][a-z0-9+.-]*:|//)", ref, re.I)


def build_embedded_html(front_dir: Path, api_url: str) -> str:
    """Read the existing index.html, inline its local CSS/JS and point its API calls at api_url."""
    html = (front_dir / "index.html").read_text(encoding="utf-8")

    def inline_css(m):
        tag = m.group(0)
        href = re.search(r'href=["\']([^"\']+)["\']', tag)
        if href and _is_local(href.group(1)) and re.search(r'rel=["\']stylesheet["\']', tag, re.I):
            f = front_dir / href.group(1).split("?")[0].lstrip("/")
            if f.exists():
                return f"<style>{f.read_text(encoding='utf-8')}</style>"
        return tag

    def inline_js(m):
        attrs_before, src, attrs_after = m.group(1), m.group(2), m.group(3)
        if _is_local(src):
            f = front_dir / src.split("?")[0].lstrip("/")
            if f.exists():
                attrs = (attrs_before + attrs_after).strip()
                code = f.read_text(encoding="utf-8").replace("</script>", "<\\/script>")
                return f"<script {attrs}>{code}</script>"
        return m.group(0)

    html = re.sub(r"<link[^>]*>", inline_css, html, flags=re.I)
    html = re.sub(
        r'<script([^>]*?)\ssrc=["\']([^"\']+)["\']([^>]*)>\s*</script>',
        inline_js, html, flags=re.I,
    )

    # Old API addresses your front-end may hard-code (comma separated); localhost is always handled.
    old = ["http://localhost:8000", "http://127.0.0.1:8000"]
    old += [b.strip().rstrip("/") for b in get_setting("FRONTEND_API_BASES").split(",") if b.strip()]
    shim = f"""<script>
(function () {{
  var API = {json.dumps(api_url)};
  var OLD = {json.dumps(old)};
  function rw(u) {{
    if (typeof u !== "string") return u;
    for (var i = 0; i < OLD.length; i++) {{
      if (u.indexOf(OLD[i]) === 0) return API + u.slice(OLD[i].length);
    }}
    if (!/^[a-z][a-z0-9+.-]*:|^\\/\\//i.test(u)) return API + "/" + u.replace(/^\\/+/, "");
    return u;
  }}
  var _fetch = window.fetch;
  window.fetch = function (input, init) {{
    return _fetch.call(this, (typeof input === "string") ? rw(input) : input, init);
  }};
  var _open = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function (m, u) {{
    var a = Array.prototype.slice.call(arguments); a[1] = rw(u);
    return _open.apply(this, a);
  }};
  window.API_URL = API; window.API_BASE_URL = API;
}})();
</script>"""
    if re.search(r"<head[^>]*>", html, re.I):
        html = re.sub(r"(<head[^>]*>)", lambda m: m.group(1) + shim, html, count=1, flags=re.I)
    else:
        html = shim + html
    return html


API_URL = get_api_url()
BROWSER_API_URL = get_setting("BROWSER_API_URL", API_URL)

st.title("🔎 VoltMart Product Search")

with st.sidebar:
    st.header("Settings")
    mode = st.radio("Interface", ["Native Streamlit UI", "Embedded UI (HTML/JS)"])
    st.caption(f"API: `{API_URL}`")

if mode.startswith("Embedded"):
    front_dir = find_frontend()
    if front_dir is None:
        st.error(
            "Could not find your front-end's index.html. Put it in the repo root or in "
            "frontend/, docs/, public/, static/, web/ or src/, or set FRONTEND_DIR. "
            "Meanwhile you can use the Native Streamlit UI from the sidebar."
        )
    else:
        components.html(build_embedded_html(front_dir, BROWSER_API_URL), height=750, scrolling=True)
        st.caption(
            "The embedded page calls the API from your browser. If nothing loads, "
            "check the API is public HTTPS and that CORS allows this app's origin."
        )
else:
    with st.form("search_form"):
        query = st.text_input("Search products", placeholder="e.g. wireless headphones")
        submitted = st.form_submit_button("Search")

    if submitted and query.strip():
        try:
            with st.spinner("Searching..."):
                results = search_api(API_URL, query.strip())
        except requests.HTTPError as e:
            st.error(f"API error: {e.response.status_code} {e.response.reason}")
        except requests.RequestException as e:
            st.error(f"Could not reach the API at {API_URL}: {e}")
        else:
            if not results:
                st.info("No results found.")
            cols = st.columns(4)
            for i, item in enumerate(results):
                with cols[i % 4]:
                    if item["image"]:
                        st.image(item["image"], use_container_width=True)
                    st.markdown(f"**{item['name']}**")
                    if item["score"] is not None:
                        st.caption(f"Relevance: {float(item['score']):.3f}")