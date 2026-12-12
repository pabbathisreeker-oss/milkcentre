"""Central DairyFlow design system tokens and CSS injector."""

from __future__ import annotations

import streamlit as st

TOKENS = {
    "primary": "#1457A8",
    "primary_hover": "#0F4485",
    "primary_soft": "#DCE8F8",
    "sky": "#EAF1FB",
    "mint": "#E0F4EF",
    "bg": "#F8FAFC",
    "surface": "#FFFFFF",
    "border": "#DCE4EE",
    "ink": "#12263F",
    "muted": "#5B6B80",
    "amber_bg": "#FEF5E4",
    "amber_fg": "#8A5308",
    "amber_border": "#F3D9A4",
    "blue_bg": "#EAF1FB",
    "blue_fg": "#1457A8",
    "blue_border": "#C3D7F2",
    "green_bg": "#E6F4EE",
    "green_fg": "#186A45",
    "green_border": "#BBE0CE",
    "red_bg": "#FDECEC",
    "red_fg": "#A52828",
    "red_border": "#F4C2C2",
    "grey_bg": "#EEF2F6",
    "grey_fg": "#475569",
    "grey_border": "#D3DCE6",
}


def inject_theme(*, public: bool = False) -> None:
    """Inject the unified DairyFlow CSS variables and component styles."""
    public_css = ""
    if public:
        public_css = """
            [data-testid="stSidebar"],
            [data-testid="stSidebarCollapsedControl"],
            [data-testid="stHeader"],
            [data-testid="stToolbar"],
            [data-testid="stDecoration"],
            #MainMenu,
            footer {
                display: none !important;
            }
            .block-container,
            [data-testid="stMainBlockContainer"] {{
                padding: 0 !important;
                max-width: 100% !important;
            }}
            html, body,
            [data-testid="stAppViewContainer"],
            [data-testid="stMain"],
            section.main {{
                scroll-behavior: smooth !important;
                overflow-x: clip !important;
            }}
        """
    else:
        public_css = f"""
            [data-testid="stHeader"] {{
                background: rgba(248, 250, 252, 0.92);
                border-bottom: 1px solid var(--df-border);
            }}
            [data-testid="stAppDeployButton"] {{
                display: none;
            }}
            .block-container {{
                padding: 24px 32px 48px 32px;
                max-width: 1280px;
            }}
        """

    st.markdown(
        f"""
        <style>
            @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;600;700&family=Montserrat:wght@700;800&family=Work+Sans:wght@400;500;600&display=swap');

            :root {{
                --df-primary: {TOKENS['primary']};
                --df-primary-hover: {TOKENS['primary_hover']};
                --df-primary-soft: {TOKENS['primary_soft']};
                --df-head: {TOKENS['primary']};
                --df-sky: {TOKENS['sky']};
                --df-mint: {TOKENS['mint']};
                --df-bg: {TOKENS['bg']};
                --df-surface: {TOKENS['surface']};
                --df-border: {TOKENS['border']};
                --df-ink: {TOKENS['ink']};
                --df-muted: {TOKENS['muted']};
                --df-font-head: 'Montserrat', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
                --df-font-body: 'Work Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
                --df-font-num: 'JetBrains Mono', 'Work Sans', ui-monospace, SFMono-Regular, monospace;
            }}

            @media (prefers-color-scheme: dark) {{
                :root:not([data-theme="light"]) {{
                    --df-head: #8DBAF2;
                    --df-sky: #132640;
                    --df-mint: #11302E;
                    --df-bg: #0C1626;
                    --df-surface: #111F33;
                    --df-border: #243752;
                    --df-ink: #E8EEF7;
                    --df-muted: #A3B3C8;
                    --df-primary-soft: #1B3558;
                }}
            }}

            html, body, [class*="css"] {{
                font-family: var(--df-font-body);
                color: var(--df-ink);
            }}

            .stApp {{
                background-color: var(--df-bg);
                overflow-x: clip;
            }}

            h1, h2, h3, h4, .df-heading {{
                font-family: var(--df-font-head);
                color: var(--df-head);
                letter-spacing: -0.02em;
            }}

            .df-num {{
                font-family: var(--df-font-num);
                font-variant-numeric: tabular-nums;
            }}

            /* Slim Sky-Tinted Sidebar */
            [data-testid="stSidebar"] {{
                background-color: var(--df-sky);
                border-right: 1px solid var(--df-border);
                min-width: 244px !important;
                max-width: 264px !important;
            }}
            [data-testid="stSidebar"] [data-testid="stNavSectionHeader"] {{
                font-family: var(--df-font-body);
                font-size: 11px;
                font-weight: 600;
                letter-spacing: 0.08em;
                text-transform: uppercase;
                color: var(--df-muted);
                padding: 12px 12px 4px 12px;
            }}
            [data-testid="stSidebar"] [data-testid="stSidebarNavLink"] {{
                border-radius: 10px;
                margin: 2px 8px;
                padding: 8px 12px;
                min-height: 40px;
                font-weight: 500;
                color: var(--df-ink);
            }}
            [data-testid="stSidebar"] [data-testid="stSidebarNavLink"]:hover {{
                background-color: var(--df-surface);
                color: var(--df-head);
            }}
            [data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"] {{
                background-color: var(--df-primary-soft);
                color: var(--df-head);
                font-weight: 600;
                box-shadow: inset 3px 0 0 var(--df-primary);
            }}

            .df-sidebar-brand {{
                display: flex;
                align-items: center;
                gap: 12px;
                padding: 4px 4px 12px 4px;
                border-bottom: 1px solid var(--df-border);
                margin-bottom: 8px;
            }}
            .df-sidebar-title {{
                font-family: var(--df-font-head);
                font-size: 18px;
                font-weight: 800;
                color: var(--df-primary);
                line-height: 1.1;
            }}
            .df-sidebar-sub {{
                font-size: 12px;
                color: var(--df-muted);
                margin-top: 2px;
            }}
            .df-sidebar-user {{
                background-color: var(--df-bg);
                border: 1px solid var(--df-border);
                border-radius: 12px;
                padding: 12px;
                margin-top: 8px;
                margin-bottom: 8px;
                font-size: 13px;
            }}
            .df-sidebar-user-name {{
                font-weight: 600;
                color: var(--df-ink);
            }}
            .df-sidebar-user-role {{
                font-size: 12px;
                color: var(--df-muted);
                margin-top: 2px;
            }}

            /* Slim Page Header (No hero banner) */
            .df-page-header {{
                display: flex;
                justify-content: space-between;
                align-items: center;
                gap: 16px;
                padding-bottom: 16px;
                margin-bottom: 24px;
                border-bottom: 1px solid var(--df-border);
            }}
            .df-page-title {{
                font-family: var(--df-font-head);
                font-size: 24px;
                font-weight: 800;
                color: var(--df-ink);
                margin: 0;
                line-height: 1.2;
            }}
            .df-page-subtitle {{
                font-size: 14px;
                color: var(--df-muted);
                margin: 4px 0 0 0;
            }}

            /* Section Header */
            .df-section-header {{
                display: flex;
                justify-content: space-between;
                align-items: center;
                gap: 12px;
                margin: 24px 0 12px 0;
                padding-bottom: 8px;
                border-bottom: 1px solid var(--df-border);
            }}
            .df-section-title {{
                font-family: var(--df-font-head);
                font-size: 16px;
                font-weight: 700;
                color: var(--df-ink);
                margin: 0;
            }}
            .df-section-sub {{
                font-size: 13px;
                color: var(--df-muted);
                margin: 2px 0 0 0;
            }}

            /* Flat White Cards (14-16px radius, 1px soft border, no heavy shadows) */
            .df-card,
            .df-detail-card,
            .dairy-card,
            [data-testid="stVerticalBlockBorderWrapper"],
            [data-testid="stForm"],
            [data-testid="stDataFrame"] {{
                background-color: var(--df-surface);
                border: 1px solid var(--df-border) !important;
                border-radius: 14px !important;
                box-shadow: none !important;
            }}
            .df-card,
            .df-detail-card,
            .dairy-card {{
                padding: 16px 20px;
                margin-bottom: 16px;
            }}
            [data-testid="stForm"] {{
                padding: 20px;
            }}

            /* KPI Cards */
            .df-kpi-card {{
                background-color: var(--df-surface);
                border: 1px solid var(--df-border);
                border-radius: 14px;
                padding: 16px;
                margin-bottom: 12px;
            }}
            .df-kpi-card--amber {{
                border-left: 4px solid {TOKENS['amber_fg']};
                background-color: #FFFDF8;
            }}
            .df-kpi-card--blue {{
                border-left: 4px solid var(--df-primary);
            }}
            .df-kpi-label {{
                font-size: 12px;
                font-weight: 600;
                text-transform: uppercase;
                letter-spacing: 0.05em;
                color: var(--df-muted);
                margin-bottom: 8px;
            }}
            .df-kpi-value {{
                font-family: var(--df-font-num);
                font-variant-numeric: tabular-nums;
                font-size: 24px;
                font-weight: 700;
                color: var(--df-ink);
                line-height: 1.15;
            }}
            .df-kpi-delta {{
                display: inline-block;
                margin-top: 8px;
                font-family: var(--df-font-num);
                font-size: 12px;
                font-weight: 600;
                color: var(--df-primary);
                background-color: var(--df-sky);
                padding: 2px 8px;
                border-radius: 9999px;
            }}
            .df-kpi-hint {{
                font-size: 12px;
                color: var(--df-muted);
                margin-top: 6px;
            }}
            .df-progress-track {{
                width: 100%;
                height: 6px;
                background-color: var(--df-sky);
                border-radius: 9999px;
                overflow: hidden;
                margin-top: 10px;
            }}
            .df-progress-fill {{
                height: 100%;
                background-color: var(--df-primary);
                border-radius: 9999px;
            }}

            /* Detail Key-Value Grid */
            .df-detail-title {{
                font-family: var(--df-font-head);
                font-size: 15px;
                font-weight: 700;
                color: var(--df-ink);
                margin: 0 0 12px 0;
            }}
            .df-detail-grid {{
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
                gap: 12px 16px;
            }}
            .df-detail-item-label {{
                font-size: 11px;
                font-weight: 600;
                text-transform: uppercase;
                letter-spacing: 0.05em;
                color: var(--df-muted);
            }}
            .df-detail-item-val {{
                font-size: 14px;
                font-weight: 600;
                color: var(--df-ink);
                margin-top: 4px;
            }}
            .df-detail-footer {{
                margin-top: 12px;
                padding-top: 12px;
                border-top: 1px solid var(--df-border);
                font-size: 13px;
                color: var(--df-muted);
            }}

            /* Semantic Status Badges */
            .df-badge {{
                display: inline-block;
                padding: 3px 10px;
                border-radius: 9999px;
                font-size: 12px;
                font-weight: 600;
                line-height: 1.3;
                border: 1px solid transparent;
                white-space: nowrap;
            }}

            /* Empty State & Inline Alerts */
            .df-empty-state {{
                background-color: var(--df-surface);
                border: 1px dashed var(--df-border);
                border-radius: 16px;
                padding: 32px 24px;
                text-align: center;
                margin: 12px 0 16px 0;
            }}
            .df-empty-icon {{
                margin-bottom: 12px;
                color: var(--df-primary);
            }}
            .df-empty-title {{
                font-family: var(--df-font-head);
                font-size: 16px;
                font-weight: 700;
                color: var(--df-ink);
                margin-bottom: 4px;
            }}
            .df-empty-text {{
                font-size: 14px;
                color: var(--df-muted);
            }}

            .df-alert {{
                border-radius: 12px;
                padding: 12px 16px;
                margin: 8px 0 16px 0;
                border: 1px solid var(--df-border);
                font-size: 14px;
            }}
            .df-alert-title {{
                font-weight: 700;
                margin-bottom: 2px;
            }}

            /* Pill Buttons (min 44px touch height) */
            .stButton > button,
            [data-testid="stFormSubmitButton"] > button,
            .stDownloadButton > button {{
                border-radius: 9999px !important;
                min-height: 44px !important;
                padding: 8px 20px !important;
                font-family: var(--df-font-body) !important;
                font-weight: 600 !important;
                font-size: 14px !important;
                transition: background-color 0.15s ease, border-color 0.15s ease;
            }}
            .stButton > button[kind="primary"],
            [data-testid="stFormSubmitButton"] > button[kind="primary"] {{
                background-color: var(--df-primary) !important;
                border: 1px solid var(--df-primary) !important;
                color: #FFFFFF !important;
            }}
            .stButton > button[kind="primary"]:hover,
            [data-testid="stFormSubmitButton"] > button[kind="primary"]:hover {{
                background-color: var(--df-primary-hover) !important;
                border-color: var(--df-primary-hover) !important;
            }}
            .stButton > button[kind="secondary"],
            [data-testid="stFormSubmitButton"] > button[kind="secondary"],
            .stDownloadButton > button {{
                background-color: var(--df-primary-soft) !important;
                border: 1px solid #C3D7F2 !important;
                color: var(--df-primary) !important;
            }}
            .df-destructive-zone .stButton > button,
            .df-destructive-zone [data-testid="stFormSubmitButton"] > button {{
                background-color: #FFFFFF !important;
                border: 1.5px solid {TOKENS['red_fg']} !important;
                color: {TOKENS['red_fg']} !important;
            }}
            .df-destructive-zone .stButton > button:hover,
            .df-destructive-zone [data-testid="stFormSubmitButton"] > button:hover {{
                background-color: {TOKENS['red_bg']} !important;
            }}

            /* Quiet Underline Tabs */
            .stTabs [data-baseweb="tab-list"] {{
                gap: 16px;
                background-color: transparent;
                border-bottom: 1px solid var(--df-border);
                margin-bottom: 16px;
                padding: 0;
            }}
            .stTabs [data-baseweb="tab"] {{
                background-color: transparent !important;
                border-radius: 0 !important;
                padding: 8px 4px 12px 4px !important;
                font-weight: 600;
                font-size: 14px;
                color: var(--df-muted);
            }}
            .stTabs [aria-selected="true"] {{
                color: var(--df-primary) !important;
            }}
            .stTabs [data-baseweb="tab-highlight"] {{
                background-color: var(--df-primary) !important;
                height: 2px !important;
            }}

            {public_css}
        </style>
        """,
        unsafe_allow_html=True,
    )
