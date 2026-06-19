# -*- coding: utf-8 -*-
"""
VERSIUNE: 2026-05-05-v9-aviz-ultimele-6-cifre

Completeaza automat intr-un PDF:
1) NUMAR AVIZ cu ultimele 6 cifre din NUMAR COMANDA DE RIDICARE.
2) Pe fiecare ANEXA 3 pune X la:
   - Colectarii
   - Stocarii temporare

Metoda pentru X:
- cauta direct textul 'Colectării' si 'Stocării temporare' cu page.search_for();
- pune X la dreapta fata de inceputul textului, la offset in mm;
- scrie X intr-un textbox centrat vertical pe randul textului, nu cu baseline;
- curata zona X pentru toate cele 5 categorii, ca sa repare PDF-uri bifate gresit.

Utilizare:
    py -3.11 completeaza_numar_aviz_v9_ultimele_6.py input.pdf output.pdf

Ajustare pozitie X:
    py -3.11 completeaza_numar_aviz_v9_ultimele_6.py input.pdf output.pdf --x-offset-mm 31
    py -3.11 completeaza_numar_aviz_v9_ultimele_6.py input.pdf output.pdf --x-offset-mm 31 --y-offset-mm 0
"""

import re
import sys
import unicodedata
import fitz  # PyMuPDF

VERSION = "2026-05-05-v9-aviz-ultimele-6-cifre"
MM_TO_PT = 72 / 25.4
DEFAULT_X_OFFSET_MM = 31.0
DEFAULT_Y_OFFSET_MM = 0.0

RE_COMANDA = re.compile(r"NUM[ĂA]R\s+COMAND[ĂA]\s+DE\s+RIDICARE:\s*(RO\d+)", re.IGNORECASE)
RE_AVIZ_EXISTENT = re.compile(r"^(RO\d+|\d{4,})$", re.IGNORECASE)

ALL_LABELS = [
    "Colectării",
    "Stocării temporare",
    "Tratării",
    "Valorificării",
    "Eliminării",
]
LABELS_TO_CHECK = ["Colectării", "Stocării temporare"]


def norm(txt: str) -> str:
    txt = unicodedata.normalize("NFD", txt)
    txt = "".join(ch for ch in txt if unicodedata.category(ch) != "Mn")
    return txt.upper().strip()


def gaseste_numar_comanda(text: str) -> str | None:
    text = " ".join(text.split())
    m = RE_COMANDA.search(text)
    return m.group(1).upper() if m else None


def format_numar_aviz(comanda: str) -> str:
    """Returneaza doar ultimele 6 cifre din codul de comanda, ex. RO00321562 -> 321562."""
    cifre = "".join(ch for ch in comanda if ch.isdigit())
    if len(cifre) < 6:
        raise ValueError(f"Comanda nu are minimum 6 cifre: {comanda}")
    return cifre[-6:]


def coordonate_dupa_numar_aviz(page: fitz.Page) -> tuple[float, float] | None:
    words = page.get_text("words")
    for i in range(len(words) - 1):
        w1 = words[i]
        w2 = words[i + 1]
        txt1 = w1[4].upper().replace("Â", "Ă")
        txt2 = w2[4].upper().replace("Â", "Ă")
        if txt1 == "NUMĂR" and txt2.startswith("AVIZ") and abs(w1[1] - w2[1]) < 4:
            return w2[2] + 5, w2[3] - 0.5
    return None


def curata_numar_aviz_daca_exista(page: fitz.Page, x_dupa_label: float, y_label: float, valoare_corecta: str) -> bool:
    """
    Returneaza True daca valoarea corecta exista deja.
    Daca gaseste o valoare veche, de tip RO00321562 sau 321562, o acopera punctual,
    apoi functia apelanta va scrie valoarea corecta.
    """
    exista_corect = False
    for w in page.get_text("words"):
        x0, y0, x1, y1, txt = w[:5]
        if x0 >= x_dupa_label - 2 and abs(y1 - y_label) < 6 and RE_AVIZ_EXISTENT.match(txt):
            if txt.strip() == valoare_corecta:
                exista_corect = True
            else:
                page.draw_rect(
                    fitz.Rect(x0 - 1, y0 - 1, x1 + 1, y1 + 1),
                    color=(1, 1, 1),
                    fill=(1, 1, 1),
                    width=0,
                    overlay=True,
                )
    return exista_corect


def este_anexa_3(page: fitz.Page) -> bool:
    text = " ".join(page.get_text("text").split())
    nt = norm(text)
    return "ANEXA 3" in nt and "FORMULAR DE INCARCARE" in nt


def _cauta_label(page: fitz.Page, label: str) -> fitz.Rect | None:
    # 1) Cautare exacta, cea mai buna pentru PDF text-based.
    rects = page.search_for(label)
    if rects:
        # Alegem aparitia din zona tabelului, nu footer / alt text.
        rects = [r for r in rects if 150 <= r.x0 <= 450 and 250 <= r.y0 <= 700]
        if rects:
            return sorted(rects, key=lambda r: (r.y0, r.x0))[0]

    # 2) Fallback fara diacritice, pe linii extrase din dict.
    target = norm(label)
    d = page.get_text("dict")
    candidates: list[fitz.Rect] = []
    for block in d.get("blocks", []):
        for line in block.get("lines", []):
            line_text = "".join(span.get("text", "") for span in line.get("spans", []))
            if target in norm(line_text):
                r = fitz.Rect(line["bbox"])
                if 150 <= r.x0 <= 450 and 250 <= r.y0 <= 700:
                    candidates.append(r)
    if candidates:
        return sorted(candidates, key=lambda r: (r.y0, r.x0))[0]
    return None


def gaseste_labeluri(page: fitz.Page) -> dict[str, fitz.Rect]:
    result: dict[str, fitz.Rect] = {}
    missing = []
    for label in ALL_LABELS:
        r = _cauta_label(page, label)
        if r is None:
            missing.append(label)
        else:
            result[label] = r
    if missing:
        raise RuntimeError("Nu am gasit labelurile: " + ", ".join(missing))
    return result


def sterge_x(page: fitz.Page, label_rect: fitz.Rect, x_offset_mm: float, y_offset_mm: float) -> None:
    x_center = label_rect.x0 + x_offset_mm * MM_TO_PT
    y_center = (label_rect.y0 + label_rect.y1) / 2 + y_offset_mm * MM_TO_PT
    # Stergem doar interiorul casutei / zona X. Nu atingem textul din stanga.
    page.draw_rect(
        fitz.Rect(x_center - 4.7, y_center - 5.4, x_center + 4.7, y_center + 5.4),
        color=(1, 1, 1),
        fill=(1, 1, 1),
        width=0,
        overlay=True,
    )


def pune_x(page: fitz.Page, label_rect: fitz.Rect, x_offset_mm: float, y_offset_mm: float) -> None:
    x_center = label_rect.x0 + x_offset_mm * MM_TO_PT
    y_center = (label_rect.y0 + label_rect.y1) / 2 + y_offset_mm * MM_TO_PT
    # Desenam X din doua linii, nu ca text. Asa nu exista probleme de baseline/font.
    dx = 3.2
    dy = 3.2
    page.draw_line(
        fitz.Point(x_center - dx, y_center - dy),
        fitz.Point(x_center + dx, y_center + dy),
        color=(0, 0, 0),
        width=0.8,
        overlay=True,
    )
    page.draw_line(
        fitz.Point(x_center - dx, y_center + dy),
        fitz.Point(x_center + dx, y_center - dy),
        color=(0, 0, 0),
        width=0.8,
        overlay=True,
    )


def bifeaza_colectare_si_stocare(page: fitz.Page, x_offset_mm: float, y_offset_mm: float) -> None:
    labels = gaseste_labeluri(page)
    for label in ALL_LABELS:
        sterge_x(page, labels[label], x_offset_mm, y_offset_mm)
    for label in LABELS_TO_CHECK:
        pune_x(page, labels[label], x_offset_mm, y_offset_mm)
    print(f"  X dupa text: Colectarii si Stocarii temporare | x-offset={x_offset_mm} mm | y-offset={y_offset_mm} mm")


def completeaza_pdf(input_pdf: str, output_pdf: str, x_offset_mm: float = DEFAULT_X_OFFSET_MM, y_offset_mm: float = DEFAULT_Y_OFFSET_MM) -> None:
    print(f"Rulez script versiunea: {VERSION}")
    print(f"Offset X: x={x_offset_mm} mm, y={y_offset_mm} mm")

    doc = fitz.open(input_pdf)
    ultima_comanda = None

    for page_index, page in enumerate(doc):
        text = page.get_text("text")
        comanda_pe_pagina = gaseste_numar_comanda(text)
        if comanda_pe_pagina:
            ultima_comanda = comanda_pe_pagina

        if ultima_comanda:
            poz = coordonate_dupa_numar_aviz(page)
            if poz:
                x, y = poz
                numar_aviz = format_numar_aviz(ultima_comanda)
                if not curata_numar_aviz_daca_exista(page, x, y, numar_aviz):
                    page.insert_text((x, y), numar_aviz, fontsize=8.5, fontname="helv", color=(0, 0, 0), overlay=True)
                    print(f"Pagina {page_index + 1}: completat NUMAR AVIZ = {numar_aviz} din {ultima_comanda}")
                else:
                    print(f"Pagina {page_index + 1}: NUMAR AVIZ deja este {numar_aviz}; sar peste.")

        if este_anexa_3(page):
            try:
                bifeaza_colectare_si_stocare(page, x_offset_mm, y_offset_mm)
                print(f"Pagina {page_index + 1}: bifat ANEXA 3")
            except Exception as e:
                print(f"Pagina {page_index + 1}: EROARE la bifare ANEXA 3: {e}")

    doc.save(output_pdf, garbage=4, deflate=True)
    doc.close()
    print(f"Gata: {output_pdf}")


def parse_args(argv: list[str]) -> tuple[str, str, float, float]:
    if len(argv) < 3:
        print("Utilizare: py -3.11 script.py input.pdf output.pdf [--x-offset-mm 31] [--y-offset-mm 0]")
        sys.exit(1)
    input_pdf = argv[1]
    output_pdf = argv[2]
    x_offset_mm = DEFAULT_X_OFFSET_MM
    y_offset_mm = DEFAULT_Y_OFFSET_MM
    i = 3
    while i < len(argv):
        if argv[i] == "--x-offset-mm" and i + 1 < len(argv):
            x_offset_mm = float(argv[i + 1].replace(",", "."))
            i += 2
        elif argv[i] == "--y-offset-mm" and i + 1 < len(argv):
            y_offset_mm = float(argv[i + 1].replace(",", "."))
            i += 2
        else:
            print(f"Parametru necunoscut: {argv[i]}")
            sys.exit(1)
    return input_pdf, output_pdf, x_offset_mm, y_offset_mm


if __name__ == "__main__":
    inp, out, xo, yo = parse_args(sys.argv)
    completeaza_pdf(inp, out, xo, yo)
