"""Public DairyFlow landing page — exact port of dairyflow_landing.html."""

from __future__ import annotations

import base64
import html
import os
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv
import streamlit as st

from app.illustrations import (
    ABOUT_JUG_GLASS_SVG,
    FEATURE_ICONS,
    LOGO_MARK_BLUE,
    SVG_DEFS,
)

# ---------------------------------------------------------------------------
# CONTACT DETAILS — loaded from environment variables (.env)
# Leave unset/blank to hide public contact links and mailto/WhatsApp actions.
# ---------------------------------------------------------------------------
_PLACEHOLDER_CONTACTS = {
    "hello@dairyflow.example",
    "+91 00000 00000",
    "910000000000",
}


def load_landing_contact() -> dict[str, str]:
    """Load optional public contact details from environment / .env."""
    load_dotenv(override=False)
    def _clean(key: str) -> str:
        val = (os.getenv(key) or "").strip()
        return "" if val in _PLACEHOLDER_CONTACTS else val

    return {
        "email": _clean("CONTACT_EMAIL"),
        "phone": _clean("CONTACT_PHONE"),
        "whatsapp": _clean("CONTACT_WHATSAPP"),
    }
# ---------------------------------------------------------------------------

_PHOTOS_DIR = Path(__file__).resolve().parents[2] / "assets" / "photos"
_MIME_BY_EXT = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


@st.cache_data(show_spinner=False)
def _load_photo_data_uri(filename: str) -> str | None:
    """Read an optional photo from assets/photos/ and return a cached data: URI."""
    path = _PHOTOS_DIR / filename
    if not path.is_file():
        return None
    mime = _MIME_BY_EXT.get(path.suffix.lower(), "image/jpeg")
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _ph_style(filename: str) -> str:
    """Return inline background-image style if photo exists, else empty string."""
    uri = _load_photo_data_uri(filename)
    if not uri:
        return ""
    return f' style="background-image:url({uri})"'


def render_landing_page() -> None:
    """Render the DairyFlow landing page via st.html."""
    contact = load_landing_contact()
    email = contact["email"]
    phone = contact["phone"]
    whatsapp = contact["whatsapp"]

    safe_email = html.escape(email)
    safe_phone = html.escape(phone)
    safe_wa = html.escape("".join(ch for ch in whatsapp if ch.isdigit()))
    mailto_href = f"mailto:{quote(email)}" if email else ""
    wa_href = f"https://wa.me/{safe_wa}" if safe_wa else ""

    direct_parts: list[str] = []
    if email:
        direct_parts.append(f'<a href="{mailto_href}">{safe_email}</a>')
    if phone:
        direct_parts.append(safe_phone)
    if wa_href:
        direct_parts.append(f'<a href="{wa_href}" target="_blank" rel="noopener noreferrer">WhatsApp</a>')

    if email:
        contact_form_html = (
            f'<form action="{mailto_href}" method="post" enctype="text/plain">'
            '<div><label for="n">Name</label><input id="n" name="Name" autocomplete="name"></div>'
            '<div><label for="p">Phone</label><input id="p" name="Phone" autocomplete="tel"></div>'
            '<div class="wide"><label for="m">Message</label><input id="m" name="Message"></div>'
            '<button class="btn" type="submit">Send</button>'
            '</form>'
        )
    else:
        contact_form_html = ""

    if direct_parts:
        contact_alt_html = f'<p class="alt">Or reach us directly: {" · ".join(direct_parts)}</p>'
    else:
        contact_alt_html = (
            '<p class="alt">Contact details are not configured yet. '
            'Please reach out to your local collection centre administrator.</p>'
        )

    soc_links: list[str] = []
    if mailto_href:
        soc_links.append(
            f'<a href="{mailto_href}" aria-label="Email DairyFlow">'
            '<svg viewBox="0 0 24 24"><path d="M4 6h16v12H4z"/><path d="M4 7l8 6 8-6"/></svg></a>'
        )
    if wa_href:
        soc_links.append(
            f'<a href="{wa_href}" target="_blank" rel="noopener noreferrer" aria-label="Message DairyFlow on WhatsApp">'
            '<svg viewBox="0 0 24 24"><path d="M21 11.5a8.5 8.5 0 0 1-12.5 7.5L4 20l1.1-4.3A8.5 8.5 0 1 1 21 11.5z"/></svg></a>'
        )
    footer_soc_html = f'<div class="soc">{"".join(soc_links)}</div>'

    landing_html = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Montserrat:wght@700;800&family=Work+Sans:wght@400;500;600&display=swap');
:root{{--blue:#1457A8;--blue-d:#0F4485;--head:#1457A8;--sky:#EAF1FB;--mint:#E0F4EF;--bg:#fff;--ink:#12263F;--muted:#5B6B80;--line:#DCE4EE;--chip:#fff}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--head:#8DBAF2;--sky:#132640;--mint:#11302E;--bg:#0C1626;--ink:#E8EEF7;--muted:#A3B3C8;--line:#243752;--chip:#0C1626}}}}
:root[data-theme="dark"]{{--head:#8DBAF2;--sky:#132640;--mint:#11302E;--bg:#0C1626;--ink:#E8EEF7;--muted:#A3B3C8;--line:#243752;--chip:#0C1626}}
html,body,[data-testid="stMain"],[data-testid="stAppViewContainer"],section.main{{scroll-behavior:smooth !important}}
.df-land *{{box-sizing:border-box;margin:0}}
.df-land{{font:400 16px/1.65 'Work Sans',system-ui,-apple-system,'Segoe UI',sans-serif;color:var(--ink);background:var(--bg);width:100%}}
.df-land h1,.df-land h2,.df-land h3,.df-land .logo{{font-family:'Montserrat','Segoe UI',system-ui,sans-serif;color:var(--head);line-height:1.12}}
.df-land a{{color:inherit;text-decoration:none}}
.df-land :focus-visible{{outline:3px solid var(--blue);outline-offset:3px;border-radius:8px}}
.df-land .wrap{{max-width:1100px;margin:0 auto;padding:0 24px}}
.df-land .btn{{display:inline-flex;align-items:center;min-height:44px;padding:0 24px;border-radius:999px;font-weight:600;font-size:15px;background:var(--blue);color:#fff !important;border:0;cursor:pointer;transition:background .15s}}
.df-land .btn:hover{{background:var(--blue-d)}}
.df-land .btn.soft{{background:var(--sky);color:var(--head) !important;border:1px solid var(--line)}}
.df-land .btn.soft:hover{{background:var(--line)}}
/* nav */
.df-land .nav{{position:sticky;top:0;z-index:20;background:var(--bg);border-bottom:1px solid var(--line)}}
.df-land .nav .wrap{{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;min-height:76px;gap:16px}}
.df-land .grp{{display:flex;gap:28px;align-items:center;font-weight:600;font-size:14px}}
.df-land .grp.r{{justify-content:flex-end}}
.df-land .grp a:not(.btn):hover{{color:var(--head)}}
.df-land .logo{{display:flex;align-items:center;gap:10px;font-size:22px;font-weight:800}}
.df-land .mark{{width:40px;height:40px}}
/* hero */
.df-land .hero{{background:var(--sky);padding:56px 0 72px;overflow:hidden}}
.df-land .hero .wrap{{display:grid;grid-template-columns:1fr 1fr;gap:32px;align-items:center}}
.df-land h1{{font-size:clamp(40px,6vw,68px);font-weight:800;letter-spacing:-.02em}}
.df-land .hero p{{margin:20px 0 28px;max-width:46ch;color:var(--muted);font-size:18px}}
.df-land .btns{{display:flex;gap:12px;flex-wrap:wrap}}
.df-land .art{{position:relative;aspect-ratio:1/1;max-width:480px;width:100%;justify-self:center}}
.df-land .blob{{position:absolute;inset:4% 14% 4% 0;overflow:hidden;background:#CFE2F9;border-radius:58% 42% 55% 45%/52% 46% 54% 48%}}
.df-land .blob svg,.df-land .frame svg{{position:absolute;inset:0;width:100%;height:100%}}
.df-land .ph{{position:absolute;inset:0;background-size:cover;background-position:center}}
.df-land .jug{{position:absolute;right:-2%;bottom:-3%;width:40%;filter:drop-shadow(0 10px 14px rgba(18,38,63,.18))}}
.df-land .dot{{position:absolute;border-radius:50%;background:#9DC2F0}}
/* sections */
.df-land section{{padding:80px 0;scroll-margin-top:80px}}
.df-land #top{{scroll-margin-top:80px}}
.df-land h2{{font-size:clamp(28px,3.6vw,40px);font-weight:800;margin-bottom:16px}}
.df-land .two{{display:grid;grid-template-columns:1fr 1fr;gap:56px;align-items:center}}
.df-land .two p{{color:var(--muted);max-width:52ch;margin-bottom:24px}}
.df-land .line{{width:100%;max-width:340px;justify-self:center}}
.df-land .mint{{background:var(--mint)}}
.df-land .mint .two+.two{{margin-top:80px}}
.df-land .frame{{position:relative;overflow:hidden;background:var(--sky);aspect-ratio:1/1;width:100%;max-width:400px;justify-self:center;border-radius:46% 54% 50% 50%/55% 45% 55% 45%}}
.df-land .frame.b{{border-radius:50% 50% 46% 54%/46% 54% 50% 50%;background:var(--chip)}}
.df-land .q{{position:absolute;inset:0;display:grid;place-content:center;gap:10px;padding:32px;font-size:15px}}
.df-land .q b{{font-family:'Montserrat',sans-serif;color:var(--head);font-size:34px;line-height:1;font-variant-numeric:tabular-nums}}
.df-land .q span{{color:var(--muted)}}
.df-land .q hr{{border:0;border-top:1px solid var(--line)}}
.df-land .q small{{color:var(--muted);font-size:12px}}
.df-land .heart{{position:absolute;width:34px;color:var(--blue);z-index:2}}
/* tiles */
.df-land .tiles{{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;margin-top:40px}}
.df-land .tile{{position:relative;aspect-ratio:1/1;border-radius:16px;overflow:hidden;background:var(--sky);display:grid;place-items:center;padding-bottom:64px}}
.df-land .tile:nth-child(even){{background:var(--mint)}}
.df-land .tile:nth-child(3n){{background:var(--chip);border:1px solid var(--line)}}
.df-land .ic{{width:64px;height:64px;fill:none;stroke:var(--head);stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}}
.df-land .tile figcaption{{position:absolute;left:12px;right:12px;bottom:12px;background:var(--chip);border:1px solid var(--line);border-radius:12px;padding:10px 14px;font-size:13px;color:var(--muted);line-height:1.4}}
.df-land .tile figcaption b{{display:block;font:700 15px 'Montserrat',sans-serif;color:var(--head);margin-bottom:2px}}
/* contact */
.df-land .contact{{background:var(--sky);text-align:center}}
.df-land .contact p{{color:var(--muted);margin-bottom:32px}}
.df-land form{{display:grid;grid-template-columns:1fr 1fr 2fr auto;gap:20px;align-items:end;text-align:left}}
.df-land label{{font-size:13px;font-weight:600;color:var(--head);display:block}}
.df-land input,.df-land textarea{{width:100%;font:inherit;color:var(--ink);background:transparent;border:0;border-bottom:2px solid var(--line);padding:8px 0;border-radius:0}}
.df-land input:focus,.df-land textarea:focus{{outline:0;border-color:var(--blue)}}
.df-land .alt{{margin-top:20px;font-size:14px;color:var(--muted)}}
.df-land .alt a{{color:var(--head);font-weight:600;text-decoration:underline}}
.df-land footer{{padding:32px 0}}
.df-land footer .wrap{{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:16px;font-size:14px;color:var(--muted)}}
.df-land .soc{{display:flex;gap:16px}}
.df-land .soc svg,.df-land .up svg{{width:22px;height:22px;fill:none;stroke:var(--head);stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}}
.df-land .up{{justify-self:end;width:40px;height:40px;border-radius:50%;background:var(--blue);display:grid;place-items:center}}
.df-land .up svg{{stroke:#fff}}
@media (max-width:900px){{
 .df-land .tiles{{grid-template-columns:repeat(2,1fr)}}
 .df-land form{{grid-template-columns:1fr 1fr}}.df-land form .wide{{grid-column:1/-1}}
}}
@media (max-width:760px){{
 .df-land .nav .wrap{{grid-template-columns:auto auto}}.df-land .lk{{display:none}}
 .df-land .hero .wrap,.df-land .two{{grid-template-columns:1fr;gap:32px}}
 .df-land .hero{{padding:40px 0 56px}}.df-land section{{padding:56px 0}}
 .df-land .two.flip .frame{{order:-1}}
 .df-land footer .wrap{{grid-template-columns:1fr auto}}.df-land footer .mid{{display:none}}
}}
@media (max-width:520px){{.df-land .tiles{{grid-template-columns:1fr}}.df-land form{{grid-template-columns:1fr}}}}
@media (prefers-reduced-motion:reduce){{html,body,[data-testid="stMain"]{{scroll-behavior:auto}}}}
</style>

<div class="df-land" id="top">
{SVG_DEFS}

<header class="nav"><div class="wrap">
 <nav class="grp" aria-label="Primary"><a class="lk" href="#top">Home</a><a class="lk" href="#about">About</a><a class="lk" href="#features">Features</a></nav>
 <a class="logo" href="#top" aria-label="DairyFlow home">{LOGO_MARK_BLUE}DairyFlow</a>
 <nav class="grp r" aria-label="Secondary"><a class="lk" href="#how">How it works</a><a class="lk" href="#contact">Contact</a><a class="btn" href="?view=login" target="_self">Login</a></nav>
</div></header>

<main>
<div class="hero"><div class="wrap">
 <div>
  <h1>Fair milk.<br>Fair payments.</h1>
  <p>DairyFlow is the ledger for your milk collection centre. Log every delivery with its FAT and SNF reading, then pay each farmer from a clear, itemised statement.</p>
  <div class="btns"><a class="btn" href="?view=login" target="_self">Login</a><a class="btn soft" href="#how">See how it works</a></div>
 </div>
 <div class="art">
  <span class="dot" style="width:34px;height:34px;right:6%;top:6%"></span><span class="dot" style="width:16px;height:16px;right:0;top:20%"></span><span class="dot" style="width:22px;height:22px;left:2%;bottom:4%;background:#CFE2F9"></span>
  <div class="blob"><svg viewBox="0 0 200 200" preserveAspectRatio="xMidYMid slice" role="img" aria-label="Illustration of a friendly Holstein cow"><use href="#cow"/></svg><div class="ph"{_ph_style("hero-cow.jpg")} role="img" aria-label="A Holstein cow standing in a green field"></div></div>
  <svg class="jug" viewBox="0 0 100 130" aria-hidden="true"><use href="#jug"/></svg>
 </div>
</div></div>

<section id="about"><div class="wrap two">
 {ABOUT_JUG_GLASS_SVG}
 <div>
  <h2>Built for the collection counter</h2>
  <p>Twice a day a queue forms: cans, a testing machine, a notebook. DairyFlow replaces the notebook with a ledger that keeps every delivery, rate and advance on record, so nothing gets rubbed out and nobody gets short-changed.</p>
  <a class="btn soft" href="#how">See how it works</a>
 </div>
</div></section>

<section class="mint" id="how"><div class="wrap">
 <div class="two">
  <div>
   <h2>Every delivery, measured and recorded</h2>
   <p>Pick the farmer, then enter litres, FAT, SNF and the rate for that shift. The total is worked out as you type and saved with the rate it was paid at, so old deliveries never change when rates do.</p>
   <a class="btn" href="?view=login" target="_self">Open the ledger</a>
  </div>
  <div class="frame b">
   <div class="q" role="img" aria-label="Sample delivery card showing litres, FAT and SNF">
    <span>Sample delivery · morning · cow</span><b>12.5 L</b><hr><span>FAT 5.4% &nbsp;·&nbsp; SNF 8.8%</span><small>Illustration only</small>
   </div>
   <div class="ph"{_ph_style("feature-intake.jpg")} role="img" aria-label="Milk being collected at the dairy"></div>
  </div>
 </div>
 <div class="two flip">
  <div style="position:relative;justify-self:center;width:100%;max-width:400px">
   <svg class="heart" viewBox="0 0 24 24" style="left:-6px;top:6px"><use href="#heart"/></svg><svg class="heart" viewBox="0 0 24 24" style="right:2px;top:-8px;width:26px"><use href="#heart"/></svg><svg class="heart" viewBox="0 0 24 24" style="left:10px;bottom:2px;width:22px"><use href="#heart"/></svg>
   <div class="frame" style="border-radius:50% 50% 46% 54%/62% 62% 38% 38%"><svg viewBox="0 0 200 200" preserveAspectRatio="xMidYMid slice" role="img" aria-label="Illustration of a cow"><use href="#cow"/></svg><div class="ph"{_ph_style("about.jpg")} role="img" aria-label="Close-up portrait of a cow"></div></div>
  </div>
  <div>
   <h2>Fair cycles, clear statements</h2>
   <p>Close a payment cycle and DairyFlow builds one statement per farmer. Advances are recovered oldest-first and never push a payout below zero. Mistakes are voided or adjusted, never deleted.</p>
   <a class="btn" href="?view=login" target="_self">Sign in</a>
  </div>
 </div>
</div></section>

<section id="features"><div class="wrap">
 <h2>Everything the centre runs on</h2>
 <div class="tiles">
  <figure class="tile">{FEATURE_ICONS["farmers"]}<div class="ph"{_ph_style("tile-1.jpg")} role="img" aria-label="Farmer with cattle"></div><figcaption><b>Farmer directory</b>Every supplier and their herd in one searchable list.</figcaption></figure>
  <figure class="tile">{FEATURE_ICONS["collections"]}<div class="ph"{_ph_style("tile-2.jpg")} role="img" aria-label="Fresh milk"></div><figcaption><b>Milk collections</b>Morning and evening intake in seconds.</figcaption></figure>
  <figure class="tile">{FEATURE_ICONS["cycles"]}<div class="ph"{_ph_style("tile-3.jpg")} role="img" aria-label="Calf in a barn"></div><figcaption><b>Payment cycles</b>Non-overlapping cycles, from open to paid.</figcaption></figure>
  <figure class="tile">{FEATURE_ICONS["statements"]}<div class="ph"{_ph_style("tile-4.jpg")} role="img" aria-label="Glass of milk"></div><figcaption><b>Statements</b>Itemised per farmer, from draft to paid.</figcaption></figure>
  <figure class="tile">{FEATURE_ICONS["advances"]}<div class="ph"{_ph_style("tile-5.jpg")} role="img" aria-label="Cows grazing"></div><figcaption><b>Advances</b>Cash, feed or vet advances, recovered oldest-first.</figcaption></figure>
  <figure class="tile">{FEATURE_ICONS["analytics"]}<div class="ph"{_ph_style("tile-6.jpg")} role="img" aria-label="Dairy farm landscape"></div><figcaption><b>Analytics</b>Supply and quality trends, exportable to CSV.</figcaption></figure>
 </div>
</div></section>

<section class="contact" id="contact"><div class="wrap">
 <h2>Get in touch</h2>
 <p>Want DairyFlow at your centre? Send us a note and we’ll reply.</p>
 {contact_form_html}
 {contact_alt_html}
</div></section>
</main>

<footer><div class="wrap">
 {footer_soc_html}
 <span class="mid">© DairyFlow · Built for dairy collection centres</span>
 <a class="up" href="#top" aria-label="Back to top"><svg viewBox="0 0 24 24"><path d="M6 15l6-6 6 6"/></svg></a>
</div></footer>
</div>
"""
    # Strip leading line indentation so st.markdown never treats HTML lines as code blocks,
    # while preserving all <svg>, <symbol>, <use>, and <style> elements unstripped.
    clean_html = "\n".join(line.lstrip() for line in landing_html.splitlines())
    st.markdown(clean_html, unsafe_allow_html=True)


render_landing_page()
