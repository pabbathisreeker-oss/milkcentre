"""Shared DairyFlow inline SVG illustrations extracted from landing.py."""

from __future__ import annotations

# Exact round blue badge with white milk drop & wave from landing.py
LOGO_MARK_BLUE = (
    '<svg class="mark" viewBox="0 0 40 40" width="38" height="38" aria-hidden="true">'
    '<circle cx="20" cy="20" r="19" fill="#1457A8"/>'
    '<path d="M20 7c6 7 9 11 9 16a9 9 0 0 1-18 0c0-5 3-9 9-16z" fill="#fff"/>'
    '<path d="M15 24c3-3 7 3 10 0" fill="none" stroke="#1457A8" stroke-width="2" stroke-linecap="round"/>'
    '</svg>'
)

# White version of the exact same logo badge for solid brand-blue panels
LOGO_MARK_WHITE = (
    '<svg class="mark" viewBox="0 0 40 40" width="38" height="38" aria-hidden="true">'
    '<circle cx="20" cy="20" r="19" fill="#fff"/>'
    '<path d="M20 7c6 7 9 11 9 16a9 9 0 0 1-18 0c0-5 3-9 9-16z" fill="#1457A8"/>'
    '<path d="M15 24c3-3 7 3 10 0" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round"/>'
    '</svg>'
)

# Standalone cartoon cow SVG (matching <symbol id="cow"> in landing.py)
COW_INLINE_SVG = (
    '<svg viewBox="0 0 200 200" preserveAspectRatio="xMidYMid slice" role="img" '
    'aria-label="Illustration of a friendly Holstein cow">'
    '<rect width="200" height="200" fill="#CFE2F9"/>'
    '<path d="M10 200c10-40 50-52 90-52s80 12 90 52z" fill="#8FCB9B"/>'
    '<path d="M58 40 40 14M142 40l18-26" stroke="#E3C48F" stroke-width="9" stroke-linecap="round"/>'
    '<ellipse cx="34" cy="76" rx="26" ry="13" transform="rotate(-20 34 76)" fill="#12263F"/>'
    '<ellipse cx="166" cy="76" rx="26" ry="13" transform="rotate(20 166 76)" fill="#fff" stroke="#12263F" stroke-width="3"/>'
    '<path d="M60 38Q100 18 140 38Q162 62 154 112Q150 152 130 172Q100 186 70 172Q50 152 46 112Q38 62 60 38Z" fill="#fff" stroke="#12263F" stroke-width="3"/>'
    '<path d="M50 62Q68 38 98 44Q94 82 72 94Q48 92 50 62Z" fill="#12263F"/>'
    '<path d="M132 46Q152 52 154 78Q142 86 130 72Z" fill="#12263F"/>'
    '<ellipse cx="100" cy="148" rx="36" ry="26" fill="#F7BDBD"/>'
    '<ellipse cx="88" cy="150" rx="5" ry="7" fill="#C97A7A"/>'
    '<ellipse cx="112" cy="150" rx="5" ry="7" fill="#C97A7A"/>'
    '<circle cx="76" cy="86" r="7" fill="#fff"/>'
    '<circle cx="77" cy="87" r="3.5" fill="#12263F"/>'
    '<circle cx="124" cy="90" r="7" fill="#fff" stroke="#12263F" stroke-width="2"/>'
    '<circle cx="123" cy="91" r="3.5" fill="#12263F"/>'
    '</svg>'
)

# Standalone milk jug SVG (matching <symbol id="jug"> in landing.py)
JUG_INLINE_SVG = (
    '<svg viewBox="0 0 100 130" aria-hidden="true">'
    '<path d="M34 8h28v14l22 18v76a10 10 0 0 1-10 10H22a10 10 0 0 1-10-10V40l22-18z" '
    'fill="#fff" stroke="#1457A8" stroke-width="3" stroke-linejoin="round"/>'
    '<rect x="32" y="2" width="32" height="12" rx="4" fill="#1457A8"/>'
    '<circle cx="48" cy="80" r="19" fill="#1457A8"/>'
    '<path d="M39 80l7 7 13-14" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>'
    '<path d="M62 22c14 2 24 10 24 22" fill="none" stroke="#1457A8" stroke-width="3"/>'
    '</svg>'
)

# Small jug icon for empty states
JUG_EMPTY_SVG = (
    '<svg viewBox="0 0 100 130" width="44" height="56" aria-hidden="true">'
    '<path d="M34 8h28v14l22 18v76a10 10 0 0 1-10 10H22a10 10 0 0 1-10-10V40l22-18z" '
    'fill="#fff" stroke="#1457A8" stroke-width="3" stroke-linejoin="round"/>'
    '<rect x="32" y="2" width="32" height="12" rx="4" fill="#1457A8"/>'
    '<circle cx="48" cy="80" r="19" fill="#1457A8"/>'
    '<path d="M39 80l7 7 13-14" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>'
    '<path d="M62 22c14 2 24 10 24 22" fill="none" stroke="#1457A8" stroke-width="3"/>'
    '</svg>'
)

# Line-art jug + glass from landing.py About section
ABOUT_JUG_GLASS_SVG = (
    '<svg class="line" viewBox="0 0 300 280" fill="none" stroke="#1457A8" stroke-width="3" '
    'stroke-linecap="round" stroke-linejoin="round" role="img" '
    'aria-label="Line drawing of a milk jug and a glass of milk">'
    '<circle cx="140" cy="160" r="104" fill="#EAF1FB" stroke="none"/>'
    '<path d="M100 52h46v22l32 26v110a14 14 0 0 1-14 14H82a14 14 0 0 1-14-14V100l32-26z" fill="#fff"/>'
    '<rect x="98" y="40" width="50" height="16" rx="5" fill="#fff"/>'
    '<rect x="94" y="130" width="58" height="46" rx="8"/>'
    '<path d="M110 148h26M110 160h18"/>'
    '<path d="M186 130c28 4 34 40 8 52" />'
    '<path d="M206 168l66-8-10 80h-46z" fill="#fff"/>'
    '<path d="M212 190h50" />'
    '<path d="M232 128c4-12 14-14 18-22M252 132c6-8 14-8 20-14M222 116l-4-12"/>'
    '</svg>'
)

# Shared SVG symbol definitions used by landing.py
SVG_DEFS = (
    '<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>'
    '<symbol id="cow" viewBox="0 0 200 200">'
    '<rect width="200" height="200" fill="#CFE2F9"/>'
    '<path d="M10 200c10-40 50-52 90-52s80 12 90 52z" fill="#8FCB9B"/>'
    '<path d="M58 40 40 14M142 40l18-26" stroke="#E3C48F" stroke-width="9" stroke-linecap="round"/>'
    '<ellipse cx="34" cy="76" rx="26" ry="13" transform="rotate(-20 34 76)" fill="#12263F"/>'
    '<ellipse cx="166" cy="76" rx="26" ry="13" transform="rotate(20 166 76)" fill="#fff" stroke="#12263F" stroke-width="3"/>'
    '<path d="M60 38Q100 18 140 38Q162 62 154 112Q150 152 130 172Q100 186 70 172Q50 152 46 112Q38 62 60 38Z" fill="#fff" stroke="#12263F" stroke-width="3"/>'
    '<path d="M50 62Q68 38 98 44Q94 82 72 94Q48 92 50 62Z" fill="#12263F"/>'
    '<path d="M132 46Q152 52 154 78Q142 86 130 72Z" fill="#12263F"/>'
    '<ellipse cx="100" cy="148" rx="36" ry="26" fill="#F7BDBD"/>'
    '<ellipse cx="88" cy="150" rx="5" ry="7" fill="#C97A7A"/>'
    '<ellipse cx="112" cy="150" rx="5" ry="7" fill="#C97A7A"/>'
    '<circle cx="76" cy="86" r="7" fill="#fff"/>'
    '<circle cx="77" cy="87" r="3.5" fill="#12263F"/>'
    '<circle cx="124" cy="90" r="7" fill="#fff" stroke="#12263F" stroke-width="2"/>'
    '<circle cx="123" cy="91" r="3.5" fill="#12263F"/>'
    '</symbol>'
    '<symbol id="jug" viewBox="0 0 100 130">'
    '<path d="M34 8h28v14l22 18v76a10 10 0 0 1-10 10H22a10 10 0 0 1-10-10V40l22-18z" fill="#fff" stroke="#1457A8" stroke-width="3" stroke-linejoin="round"/>'
    '<rect x="32" y="2" width="32" height="12" rx="4" fill="#1457A8"/>'
    '<circle cx="48" cy="80" r="19" fill="#1457A8"/>'
    '<path d="M39 80l7 7 13-14" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>'
    '<path d="M62 22c14 2 24 10 24 22" fill="none" stroke="#1457A8" stroke-width="3"/>'
    '</symbol>'
    '<symbol id="heart" viewBox="0 0 24 24">'
    '<path d="M12 21C5 15 3 11 3 8a5 5 0 0 1 9-3 5 5 0 0 1 9 3c0 3-2 7-9 13z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/>'
    '</symbol>'
    '</defs></svg>'
)

# 6 feature icons from landing.py
FEATURE_ICONS: dict[str, str] = {
    "farmers": '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-4 3-6 6.5-6s6.5 2 6.5 6"/><circle cx="17.5" cy="9" r="2.5"/></svg>',
    "collections": '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3c4 5 6 8 6 11a6 6 0 0 1-12 0c0-3 2-6 6-11z"/></svg>',
    "cycles": '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4M16 3v4"/></svg>',
    "statements": '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h9l4 4v14H6z"/><path d="M9 12h7M9 16h7"/></svg>',
    "advances": '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="6" width="18" height="14" rx="3"/><path d="M3 10h18"/><circle cx="16.5" cy="15" r="1"/></svg>',
    "analytics": '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20V10M10 20V4M16 20v-8M22 20H2"/></svg>',
}
