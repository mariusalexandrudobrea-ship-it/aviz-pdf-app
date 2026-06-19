# -*- coding: utf-8 -*-
"""
Interfata web (Streamlit) pentru completeaza_numar_aviz.py

Acest fisier NU contine logica de procesare PDF — doar o "imbraca" pe cea
din completeaza_numar_aviz.py (neschimbata) intr-o interfata de tip
upload -> proceseaza -> download, ca sa poata fi folosita doar din browser.
"""

import contextlib
import io
import os
import tempfile
import zipfile

import streamlit as st

import completeaza_numar_aviz as core

st.set_page_config(page_title="Completare Aviz PDF", page_icon="📄", layout="centered")

st.title("📄 Completare automată Aviz PDF")
st.caption(f"Motor procesare: {core.VERSION}")

st.write(
    "Încarcă unul sau mai multe fișiere PDF. Aplicația completează automat "
    "**NUMĂR AVIZ** (ultimele 6 cifre din NUMĂR COMANDĂ DE RIDICARE) și bifează "
    "**Colectării** / **Stocării temporare** pe paginile ANEXA 3 — exact ca scriptul original."
)

with st.expander("⚙️ Setări avansate (offset poziție X)"):
    x_offset = st.number_input(
        "X offset (mm)", value=core.DEFAULT_X_OFFSET_MM, step=0.5, format="%.1f"
    )
    y_offset = st.number_input(
        "Y offset (mm)", value=core.DEFAULT_Y_OFFSET_MM, step=0.5, format="%.1f"
    )

uploaded_files = st.file_uploader(
    "Fișiere PDF de procesat", type=["pdf"], accept_multiple_files=True
)

if uploaded_files and st.button("🚀 Procesează", type="primary"):
    results = []  # (nume_fisier, bytes, log)
    errors = []  # (nume_fisier, eroare, log)

    progress = st.progress(0, text="Pornesc procesarea...")

    with tempfile.TemporaryDirectory() as tmpdir:
        for i, uploaded in enumerate(uploaded_files):
            in_path = os.path.join(tmpdir, uploaded.name)
            out_name = os.path.splitext(uploaded.name)[0] + "_completat.pdf"
            out_path = os.path.join(tmpdir, out_name)

            with open(in_path, "wb") as f:
                f.write(uploaded.getbuffer())

            log_buffer = io.StringIO()
            try:
                with contextlib.redirect_stdout(log_buffer):
                    core.completeaza_pdf(in_path, out_path, x_offset, y_offset)
                with open(out_path, "rb") as f:
                    results.append((out_name, f.read(), log_buffer.getvalue()))
            except Exception as e:
                errors.append((uploaded.name, str(e), log_buffer.getvalue()))

            progress.progress(
                (i + 1) / len(uploaded_files),
                text=f"Procesat {i + 1}/{len(uploaded_files)}",
            )

    progress.empty()

    if results:
        st.success(f"✅ Gata: {len(results)} fișier(e) procesat(e) cu succes.")

        if len(results) == 1:
            name, data, _ = results[0]
            st.download_button(
                "⬇️ Descarcă PDF-ul procesat",
                data=data,
                file_name=name,
                mime="application/pdf",
            )
        else:
            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                for name, data, _ in results:
                    zf.writestr(name, data)
            st.download_button(
                "⬇️ Descarcă toate (.zip)",
                data=zip_buffer.getvalue(),
                file_name="pdf_uri_completate.zip",
                mime="application/zip",
            )

        with st.expander("📋 Detalii procesare (log)"):
            for name, _, log in results:
                st.markdown(f"**{name}**")
                st.code(log or "(fără mesaje)", language="text")

    if errors:
        st.error(f"❌ {len(errors)} fișier(e) au eșuat.")
        for name, err, log in errors:
            with st.expander(f"❌ {name}"):
                st.write(err)
                if log:
                    st.code(log, language="text")

elif not uploaded_files:
    st.info("👆 Încarcă cel puțin un fișier PDF pentru a începe.")
