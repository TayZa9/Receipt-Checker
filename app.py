from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from receipt_matcher import MatchRunSummary, build_receipts_dataframe, build_results_dataframe, run_matching


st.set_page_config(
    page_title="Receipt Matcher",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded",
)


def render_app() -> None:
    _apply_styles()

    st.title("Binance P2P Receipt Matcher")
    st.caption(
        "Match transfer receipt images to Binance orders with OCR, bounded multi-receipt search, and review-friendly outputs."
    )

    st.markdown(
        """
        <div class="hero-card">
            <div>
                <p class="eyebrow">Workflow</p>
                <h2>Review faster, not manually</h2>
                <p>
                    Point the app at a receipt folder and Binance CSV, run OCR once, then inspect exact, partial,
                    and unmatched orders in one place.
                </p>
            </div>
            <div class="hero-grid">
                <div class="hero-stat"><span>1-4</span><small>receipts per order</small></div>
                <div class="hero-stat"><span>+/-1000</span><small>default MMK tolerance</small></div>
                <div class="hero-stat"><span>2000+</span><small>image batch friendly</small></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    config = _render_sidebar()
    run_clicked = st.button("Run Matching", type="primary", use_container_width=True)

    if not run_clicked:
        _render_empty_state(config)
        return

    progress_bar = st.progress(0.0, text="Preparing run")
    status_box = st.empty()

    def progress_callback(message: str, progress: float) -> None:
        progress_bar.progress(progress, text=message)
        status_box.info(message)

    try:
        summary = run_matching(
            receipts_dir=config["receipts_dir"],
            orders_csv=config["orders_csv"],
            output_csv=config["output_csv"],
            tolerance=config["tolerance"],
            max_combo_size=config["max_combo_size"],
            move_files=config["move_files"],
            matched_dir=config["matched_dir"],
            unmatched_dir=config["unmatched_dir"],
            tesseract_cmd=config["tesseract_cmd"] or None,
            progress_callback=progress_callback,
        )
    except SystemExit as exc:
        progress_bar.empty()
        status_box.error(str(exc))
        return
    except Exception as exc:  # pragma: no cover - UI safeguard
        progress_bar.empty()
        status_box.error(f"Unexpected error: {exc}")
        return

    progress_bar.progress(1.0, text="Completed")
    status_box.success(f"Finished. Output written to {summary.output_csv}")
    _render_summary(summary)


def _render_sidebar() -> dict[str, object]:
    with st.sidebar:
        st.markdown("## Run Settings")
        receipts_dir = st.text_input("Receipts folder", placeholder="/path/to/receipt_images")
        orders_csv = st.text_input("Orders CSV file", placeholder="/path/to/orders.csv")
        output_csv = st.text_input("Output CSV file", value="match_results.csv")

        st.markdown("## Matching Rules")
        tolerance = st.number_input("Tolerance (MMK)", min_value=0, value=1000, step=100)
        max_combo_size = st.selectbox("Maximum receipts per order", options=[1, 2, 3, 4], index=3)

        st.markdown("## OCR")
        tesseract_cmd = st.text_input("Tesseract binary path", placeholder="/usr/bin/tesseract")

        st.markdown("## File Handling")
        move_files = st.checkbox("Move matched and unmatched images after run", value=False)
        matched_dir = st.text_input("Matched folder", value="")
        unmatched_dir = st.text_input("Unmatched folder", value="")

        st.markdown(
            """
            <div class="sidebar-note">
                <strong>Required CSV columns:</strong><br>
                <code>order_id</code>, <code>amount</code>, <code>datetime</code>
            </div>
            """,
            unsafe_allow_html=True,
        )

    matched_dir_value = matched_dir.strip() or None
    unmatched_dir_value = unmatched_dir.strip() or None

    return {
        "receipts_dir": receipts_dir.strip(),
        "orders_csv": orders_csv.strip(),
        "output_csv": output_csv.strip(),
        "tolerance": int(tolerance),
        "max_combo_size": int(max_combo_size),
        "move_files": move_files,
        "matched_dir": matched_dir_value,
        "unmatched_dir": unmatched_dir_value,
        "tesseract_cmd": tesseract_cmd.strip(),
    }


def _render_empty_state(config: dict[str, object]) -> None:
    col1, col2 = st.columns([1.2, 1], gap="large")
    with col1:
        st.markdown("### Before You Run")
        st.markdown(
            """
            - Put all `.jpg`, `.jpeg`, or `.png` receipts into one folder.
            - Prepare a Binance CSV with `order_id`, `amount`, and `datetime`.
            - Install Tesseract OCR and Python dependencies before launching the app.
            - Leave file moving off for the first run so you can review results safely.
            """
        )

    with col2:
        st.markdown("### Current Setup")
        st.dataframe(
            pd.DataFrame(
                [
                    {"Setting": "Receipts folder", "Value": config["receipts_dir"] or "Not set"},
                    {"Setting": "Orders CSV", "Value": config["orders_csv"] or "Not set"},
                    {"Setting": "Output CSV", "Value": config["output_csv"] or "Not set"},
                    {"Setting": "Tolerance", "Value": config["tolerance"]},
                    {"Setting": "Max receipts", "Value": config["max_combo_size"]},
                ]
            ),
            hide_index=True,
            use_container_width=True,
        )


def _render_summary(summary: MatchRunSummary) -> None:
    st.markdown("## Run Summary")
    metric_cols = st.columns(5)
    metric_cols[0].metric("Orders", len(summary.orders))
    metric_cols[1].metric("MATCH", summary.matched_count)
    metric_cols[2].metric("PARTIAL", summary.partial_count)
    metric_cols[3].metric("NO_MATCH", summary.no_match_count)
    metric_cols[4].metric("Parsed Receipts", summary.parsed_receipts)

    results_df = build_results_dataframe(summary.results)
    receipts_df = build_receipts_dataframe(summary.receipts)
    parse_errors_df = receipts_df[receipts_df["parse_error"].notna()].copy()

    csv_bytes = results_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download Results CSV",
        data=csv_bytes,
        file_name=Path(summary.output_csv).name,
        mime="text/csv",
        use_container_width=True,
    )

    tab_overview, tab_results, tab_receipts, tab_issues = st.tabs(
        ["Overview", "Matched Orders", "Receipts", "Parse Issues"]
    )

    with tab_overview:
        st.markdown("### Status Breakdown")
        status_counts = (
            results_df["status"].value_counts().rename_axis("status").reset_index(name="count")
            if not results_df.empty
            else pd.DataFrame(columns=["status", "count"])
        )
        left, right = st.columns([1, 1], gap="large")
        with left:
            st.dataframe(status_counts, hide_index=True, use_container_width=True)
        with right:
            unmatched = results_df[results_df["status"] != "MATCH"]
            st.dataframe(unmatched, hide_index=True, use_container_width=True)

    with tab_results:
        st.markdown("### Order Matching Results")
        st.dataframe(results_df, hide_index=True, use_container_width=True)

    with tab_receipts:
        st.markdown("### Parsed Receipts")
        st.dataframe(receipts_df, hide_index=True, use_container_width=True)

    with tab_issues:
        st.markdown("### Receipts Needing Manual Review")
        if parse_errors_df.empty:
            st.success("No parse issues detected in this run.")
        else:
            st.dataframe(parse_errors_df, hide_index=True, use_container_width=True)


def _apply_styles() -> None:
    st.markdown(
        """
        <style>
        .stApp {
            background:
                radial-gradient(circle at top right, rgba(204, 236, 255, 0.9), transparent 30%),
                radial-gradient(circle at bottom left, rgba(255, 235, 201, 0.9), transparent 28%),
                linear-gradient(180deg, #f8fafc 0%, #eef3f8 100%);
        }
        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #10233a 0%, #17314e 100%);
        }
        [data-testid="stSidebar"] * {
            color: #f5f8fb;
        }
        .hero-card {
            display: grid;
            grid-template-columns: 1.4fr 1fr;
            gap: 1.2rem;
            padding: 1.4rem;
            background: rgba(255, 255, 255, 0.86);
            border: 1px solid rgba(16, 35, 58, 0.08);
            border-radius: 24px;
            box-shadow: 0 20px 40px rgba(16, 35, 58, 0.08);
            margin-bottom: 1rem;
        }
        .hero-card h2 {
            margin: 0;
            color: #10233a;
        }
        .hero-card p {
            color: #405364;
            margin-bottom: 0;
        }
        .eyebrow {
            text-transform: uppercase;
            letter-spacing: 0.12em;
            font-size: 0.72rem;
            font-weight: 700;
            color: #0f766e;
            margin-bottom: 0.35rem;
        }
        .hero-grid {
            display: grid;
            grid-template-columns: repeat(1, minmax(0, 1fr));
            gap: 0.8rem;
        }
        .hero-stat {
            padding: 1rem;
            border-radius: 18px;
            background: linear-gradient(180deg, #10233a 0%, #17314e 100%);
            color: white;
        }
        .hero-stat span {
            display: block;
            font-size: 1.5rem;
            font-weight: 700;
        }
        .hero-stat small {
            color: rgba(255, 255, 255, 0.74);
        }
        .sidebar-note {
            margin-top: 1rem;
            padding: 0.9rem;
            border: 1px solid rgba(255, 255, 255, 0.14);
            border-radius: 16px;
            background: rgba(255, 255, 255, 0.08);
            line-height: 1.5;
        }
        @media (max-width: 900px) {
            .hero-card {
                grid-template-columns: 1fr;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    render_app()
