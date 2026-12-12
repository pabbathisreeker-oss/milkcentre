"""Split-layout DairyFlow Login page matching the public landing aesthetic."""

from __future__ import annotations

import streamlit as st

from app.auth import authenticate, is_authenticated, login_session
from app.components import inline_alert
from app.illustrations import COW_INLINE_SVG, JUG_INLINE_SVG, LOGO_MARK_WHITE
from app.theme import TOKENS


def render_login_page() -> None:
    """Render the split-layout Login page backed by app.auth."""
    if is_authenticated():
        st.success("Signed in.", icon="✅")
        return

    st.markdown(
        "\n".join(
            line.lstrip()
            for line in f"""
            <style>
                .df-login-shell {{
                    max-width: 980px;
                    margin: 40px auto 32px auto;
                    padding: 0 24px;
                }}
                .df-login-panel {{
                    background: {TOKENS['primary']};
                    color: #FFFFFF;
                    border-radius: 16px;
                    padding: 32px;
                    height: 100%;
                    display: flex;
                    flex-direction: column;
                    justify-content: space-between;
                }}
                .df-login-logo {{
                    display: inline-flex;
                    align-items: center;
                    gap: 10px;
                    font-family: var(--df-font-head);
                    font-size: 22px;
                    font-weight: 800;
                    color: #FFFFFF;
                    margin-bottom: 24px;
                }}
                .df-login-h1 {{
                    font-family: var(--df-font-head);
                    font-size: 32px;
                    font-weight: 800;
                    line-height: 1.12;
                    color: #FFFFFF !important;
                    margin: 0 0 12px 0;
                }}
                .df-login-sub {{
                    font-size: 16px;
                    color: #EAF1FB;
                    margin: 0 0 24px 0;
                    max-width: 34ch;
                }}
                .df-login-art {{
                    position: relative;
                    width: 100%;
                    max-width: 280px;
                    aspect-ratio: 1 / 1;
                    margin: 8px auto 0 auto;
                }}
                .df-login-blob {{
                    position: absolute;
                    inset: 4% 12% 4% 0;
                    overflow: hidden;
                    background: #CFE2F9;
                    border-radius: 58% 42% 55% 45% / 52% 46% 54% 48%;
                }}
                .df-login-blob svg {{
                    width: 100%;
                    height: 100%;
                    display: block;
                }}
                .df-login-jug {{
                    position: absolute;
                    right: 0;
                    bottom: -2%;
                    width: 38%;
                }}
                .df-login-jug svg {{
                    width: 100%;
                    height: auto;
                    display: block;
                }}
                .df-login-back {{
                    margin-top: 16px;
                    text-align: center;
                    font-size: 14px;
                }}
                .df-login-back a {{
                    color: {TOKENS['primary']};
                    font-weight: 600;
                    text-decoration: none;
                }}
                .df-login-back a:hover {{
                    text-decoration: underline;
                }}
                @media (max-width: 768px) {{
                    .df-login-shell {{
                        margin: 16px auto;
                        padding: 0 16px;
                    }}
                    .df-login-panel {{
                        padding: 16px 20px;
                    }}
                    .df-login-logo {{
                        margin-bottom: 0;
                    }}
                    .df-login-copy,
                    .df-login-art {{
                        display: none;
                    }}
                }}
            </style>
            """.splitlines()
        ),
        unsafe_allow_html=True,
    )

    st.markdown('<div class="df-login-shell">', unsafe_allow_html=True)
    left_col, right_col = st.columns([1.05, 1], gap="large")

    with left_col:
        panel_html = "\n".join(
            line.lstrip()
            for line in f"""
            <div class="df-login-panel">
                <div>
                    <div class="df-login-logo">
                        {LOGO_MARK_WHITE}
                        <span>DairyFlow</span>
                    </div>
                    <div class="df-login-copy">
                        <h1 class="df-login-h1">Welcome back</h1>
                        <p class="df-login-sub">Sign in to record milk and settle farmer payments.</p>
                    </div>
                </div>
                <div class="df-login-art">
                    <div class="df-login-blob">
                        {COW_INLINE_SVG}
                    </div>
                    <div class="df-login-jug">
                        {JUG_INLINE_SVG}
                    </div>
                </div>
            </div>
            """.splitlines()
        )
        st.markdown(panel_html, unsafe_allow_html=True)

    with right_col:
        with st.container(border=True):
            st.markdown("### Sign in")
            st.caption("Administrator access for the DairyFlow collection centre ledger.")
            show_pw = st.checkbox("Show password", value=False, key="login_show_pw")
            with st.form("login_form", border=False):
                username = st.text_input("Username", key="login_username")
                password = st.text_input(
                    "Password",
                    type="default" if show_pw else "password",
                    key="login_password",
                )
                submitted = st.form_submit_button(
                    "Login",
                    type="primary",
                    use_container_width=True,
                )
            st.markdown(
                '<div class="df-login-back">'
                '<a href="?view=home" target="_self">← Back to home</a>'
                "</div>",
                unsafe_allow_html=True,
            )

        if submitted:
            ok, err = authenticate(username=username, password=password)
            if not ok:
                inline_alert(err or "Invalid username or password.", kind="error")
                return
            login_session(username)
            st.session_state.pop("login_password", None)
            if "view" in st.query_params:
                del st.query_params["view"]
            st.rerun()

    st.markdown("</div>", unsafe_allow_html=True)


render_login_page()
