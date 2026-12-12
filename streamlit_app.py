"""Main Streamlit entry point and routing gate for DairyFlow."""

from __future__ import annotations

import html
from pathlib import Path

import streamlit as st

from app.auth import get_current_username, is_authenticated, logout_session
from app.components import render_db_status_badge
from app.theme import inject_theme

_LOGO_SVG_PATH = Path(__file__).resolve().parent / "assets" / "dairyflow_logo.svg"

authenticated = is_authenticated()

st.set_page_config(
    page_title="DairyFlow · Collection Centre Ledger",
    page_icon=":material/water_drop:",
    layout="wide",
    initial_sidebar_state="expanded" if authenticated else "collapsed",
)

inject_theme(public=not authenticated)

if not authenticated:
    view = str(st.query_params.get("view", "home")).strip().lower()
    if view == "login":
        public_pages = [
            st.Page("app/pages/login.py", title="Login", icon=":material/lock:", default=True)
        ]
    else:
        public_pages = [
            st.Page("app/pages/landing.py", title="DairyFlow", icon=":material/water_drop:", default=True)
        ]
    nav = st.navigation(public_pages, position="hidden")
    nav.run()
else:
    if _LOGO_SVG_PATH.is_file():
        st.logo(str(_LOGO_SVG_PATH), size="large")

    pages = {
        "DAILY": [
            st.Page("app/pages/dashboard.py", title="Dashboard", icon=":material/dashboard:", default=True),
            st.Page("app/pages/collections.py", title="Milk Collections", icon=":material/water_drop:"),
            st.Page("app/pages/farmers.py", title="Farmers", icon=":material/groups:"),
        ],
        "MONEY": [
            st.Page("app/pages/payment_cycles.py", title="Payment Cycles", icon=":material/calendar_month:"),
            st.Page("app/pages/statements.py", title="Statements", icon=":material/receipt_long:"),
            st.Page("app/pages/payments.py", title="Payments", icon=":material/payments:"),
            st.Page("app/pages/advances.py", title="Advances", icon=":material/account_balance_wallet:"),
        ],
        "INSIGHTS": [
            st.Page("app/pages/analytics.py", title="Analytics", icon=":material/bar_chart:"),
            st.Page("app/pages/centre_report.py", title="Centre Performance Report", icon=":material/picture_as_pdf:"),
        ],
        "SYSTEM": [
            st.Page("app/pages/system_status.py", title="System Status", icon=":material/monitor_heart:"),
        ],
    }

    nav = st.navigation(pages, position="sidebar")

    with st.sidebar:
        uname = html.escape(get_current_username() or "admin")
        st.markdown(
            "\n".join(
                line.lstrip()
                for line in f"""
                <div class="df-sidebar-user">
                    <div class="df-sidebar-user-name">{uname}</div>
                    <div class="df-sidebar-user-role">Signed in</div>
                </div>
                """.splitlines()
                if line.strip()
            ),
            unsafe_allow_html=True,
        )
        if st.button(
            "Logout",
            type="secondary",
            icon=":material/logout:",
            use_container_width=True,
            key="sidebar_logout_btn",
        ):
            logout_session()
            st.rerun()
        render_db_status_badge()

    nav.run()
