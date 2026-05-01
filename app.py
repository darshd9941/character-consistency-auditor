"""Streamlit web app for Character Consistency Auditor."""

import json
import tempfile
from pathlib import Path

import streamlit as st

from auditor import audit_batch
from report_generator import generate_html

st.set_page_config(page_title="Character Consistency Auditor", layout="wide")

st.title("Character Consistency Auditor")
st.markdown("Upload a **reference** character image and a folder of **generated** images to detect visual drift.")

st.sidebar.header("Configuration")
model = st.sidebar.selectbox(
    "Claude Model",
    ["claude-sonnet-4-20250514", "claude-3-5-sonnet-20241022", "claude-3-haiku-20240307"],
    index=0,
)
drift_threshold = st.sidebar.slider("Drift threshold", 0.0, 1.0, 0.3, 0.05)
custom_checklist = st.sidebar.text_area(
    "Checklist (one per line, leave default for all)",
    value="\n".join([
        "face_shape", "hair_style", "hair_color", "eye_color", "skin_tone",
        "outfit", "accessories", "props", "lighting", "background",
    ]),
)
checklist_items = [c.strip() for c in custom_checklist.strip().split("\n") if c.strip()]

col_ref, col_gen = st.columns(2)
with col_ref:
    reference_file = st.file_uploader("Reference image", type=["png", "jpg", "jpeg", "webp"])
with col_gen:
    uploaded_files = st.file_uploader("Generated images", type=["png", "jpg", "jpeg", "webp"], accept_multiple_files=True)

run = st.button("Run Audit", type="primary", use_container_width=True)

if run and reference_file and uploaded_files:
    with tempfile.TemporaryDirectory() as tmpdir:
        ref_path = Path(tmpdir) / reference_file.name
        ref_path.write_bytes(reference_file.read())

        gen_dir = Path(tmpdir) / "generated"
        gen_dir.mkdir()
        for uf in uploaded_files:
            (gen_dir / uf.name).write_bytes(uf.read())

        st.info(f"Auditing {len(uploaded_files)} images against reference...")
        progress = st.progress(0, text="Starting audit...")

        report = audit_batch(
            str(ref_path),
            str(gen_dir),
            checklist_items=checklist_items,
            model=model,
        )
        progress.progress(100, text="Audit complete!")

        st.subheader("Summary")
        s = report["summary"]
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Images", s["total_images"])
        m2.metric("Avg Drift", f'{s["average_drift"]:.2f}')
        m3.metric("Max Drift", f'{s["max_drift"]:.2f}')
        m4.metric("Flagged", len(s["flagged_images"]))

        st.subheader("Results")
        for result in report["results"]:
            score = result.get("overall_score", 0.0)
            color = "green" if score <= 0.15 else ("yellow" if score <= 0.3 else "red")
            label = "Consistent" if score <= 0.15 else ("Drift" if score <= 0.3 else "Off-Model")

            with st.expander(f"{result['filename']}  —  {label} ({score:.2f})", expanded=score > drift_threshold):
                cols = st.columns(len(result.get("comparisons", [])) or 1)
                for i, comp in enumerate(result.get("comparisons", [])):
                    with cols[i % len(cols)]:
                        bar = "█" * int(comp["score"] * 10) + "░" * (10 - int(comp["score"] * 10))
                        st.metric(comp["item"].replace("_", " ").title(), f'{comp["score"]:.2f}')
                        st.caption(comp.get("description", ""))
                st.markdown(f"**{result.get('summary', '')}**")

        json_path = Path(tmpdir) / "report.json"
        html_path = Path(tmpdir) / "report.html"

        report["summary"]["drift_threshold"] = drift_threshold
        report["summary"]["flagged_images"] = [
            r["filename"] for r in report["results"] if r.get("overall_score", 0.0) > drift_threshold
        ]

        with open(json_path, "w") as f:
            json.dump(report, f, indent=2)
        generate_html(report, str(html_path))

        st.subheader("Download")
        dl1, dl2 = st.columns(2)
        with dl1:
            st.download_button("Download JSON Report", json_path.read_text(), file_name="consistency_report.json", mime="application/json")
        with dl2:
            st.download_button("Download HTML Dashboard", html_path.read_text(), file_name="consistency_report.html", mime="text/html")

        st.subheader("HTML Preview")
        st.components.v1.html(html_path.read_text(), height=800, scrolling=True)

elif run:
    st.warning("Please upload both a reference image and at least one generated image.")
