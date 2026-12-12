# DairyFlow Visual Assets & Credits

## Original Branding & Illustrations
All DairyFlow logos, milk-drop badges, organic blob/heart masks, milk jug & glass line-art, and fallback SVG scenes are original works created for DairyFlow using the `#1457A8` / `#EAF1FB` / `#E0F4EF` palette.

## Optional Royalty-Free Photos (`assets/photos/`)
You can drop your own royalty-free photos (for example from Unsplash or Pexels) into `assets/photos/` using these exact filenames. When present, `app/pages/landing.py` automatically embeds them as cached base64 data URIs (`@st.cache_data`) with SVG clip-path masks where specified; when absent, original SVG illustrations render cleanly as fallbacks:

- `assets/photos/hero-cow.jpg` — Hero cow photo (masked with organic blob SVG clip-path)
- `assets/photos/about.jpg` — Optional photo for "Why DairyFlow"
- `assets/photos/feature-intake.jpg` — Daily milk intake & FAT/SNF testing photo
- `assets/photos/feature-payments.jpg` — Payment cycles & statements photo (masked with heart/blob SVG clip-path)
- `assets/photos/tile-1.jpg` — Feature tile 1: Farmer directory
- `assets/photos/tile-2.jpg` — Feature tile 2: Milk collections
- `assets/photos/tile-3.jpg` — Feature tile 3: Payment cycles
- `assets/photos/tile-4.jpg` — Feature tile 4: Statements
- `assets/photos/tile-5.jpg` — Feature tile 5: Advances
- `assets/photos/tile-6.jpg` — Feature tile 6: Analytics
