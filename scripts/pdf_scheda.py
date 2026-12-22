#!/usr/bin/env python3
"""Crea il PDF di una scheda (stesso contenuto della pagina, con note numerate e elenco delle fonti).

Uso: python3 scripts/pdf_scheda.py <id-scheda> [--radice PERCORSO]
     python3 scripts/pdf_scheda.py --tutte

Serve la libreria reportlab (licenza BSD) e il carattere Liberation Sans.
Il PDF è riproducibile: la stessa scheda dà sempre gli stessi byte, così in git non cambia senza motivo.
"""
import argparse
import json
import os
import sys
from pathlib import Path
from xml.sax.saxutils import escape

try:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
except ImportError:  # messaggio chiaro invece di un errore tecnico
    sys.exit("Manca la libreria reportlab: python3 -m pip install -r requirements.txt")

AUTORE = "rupi7800-blip"
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
        "settembre", "ottobre", "novembre", "dicembre"]
TIPI = {"patologia": "Patologia", "azione": "Azione o movimento", "sostanza": "Sostanza o molecola", "altro": "Altro"}
RISULTATI = (("biologici", "biologici"), ("fisiologici", "fisiologici"), ("chimici", "chimici"), ("biochimici", "biochimici"))
LIVELLI = (
    ("consolidato", "nozione da manuale o da rassegna"),
    ("umano", "studio su persone"),
    ("animale", "studio su animali"),
    ("provetta", "studio su cellule o in laboratorio"),
    ("ipotesi", "proposta non dimostrata"),
)
COLORE_LIVELLO = {"consolidato": "#14665a", "umano": "#1a4f8b", "animale": "#8a4b00",
                  "provetta": "#6b2f87", "ipotesi": "#a02a2a"}
TEAL = colors.HexColor("#14665a")
GRIGIO = colors.HexColor("#5d6863")
FONDO = colors.HexColor("#eef6f4")
CARATTERI = {
    "Sans": "LiberationSans-Regular.ttf", "Sans-Bold": "LiberationSans-Bold.ttf",
    "Sans-Italic": "LiberationSans-Italic.ttf", "Sans-BoldItalic": "LiberationSans-BoldItalic.ttf",
}
CARTELLE_CARATTERI = (
    os.environ.get("MECCANISMI_CARATTERI", ""),
    "/usr/share/fonts/truetype/liberation", "/usr/share/fonts/liberation", "/usr/share/fonts/liberation-sans",
    "/usr/share/fonts/TTF", "/Library/Fonts", "C:/Windows/Fonts",
)


def registra_caratteri():
    if "Sans" in pdfmetrics.getRegisteredFontNames():
        return
    for nome, file in CARATTERI.items():
        percorso = next((Path(c) / file for c in CARTELLE_CARATTERI if c and (Path(c) / file).exists()), None)
        if percorso is None:
            sys.exit(f"Manca il carattere {file} (pacchetto fonts-liberation). "
                     "Si può indicare la cartella con la variabile MECCANISMI_CARATTERI.")
        pdfmetrics.registerFont(TTFont(nome, str(percorso)))
    pdfmetrics.registerFontFamily("Sans", normal="Sans", bold="Sans-Bold", italic="Sans-Italic", boldItalic="Sans-BoldItalic")


def stili():
    base = dict(fontName="Sans", fontSize=9.5, leading=13.2, alignment=TA_LEFT, textColor=colors.HexColor("#1c2421"))
    return {
        "titolo": ParagraphStyle("titolo", **{**base, "fontName": "Sans-Bold", "fontSize": 20, "leading": 24, "textColor": TEAL, "spaceAfter": 4}),
        "sotto": ParagraphStyle("sotto", **{**base, "fontSize": 9, "textColor": GRIGIO, "spaceAfter": 2}),
        "sez": ParagraphStyle("sez", **{**base, "fontName": "Sans-Bold", "fontSize": 12.5, "leading": 16, "textColor": TEAL,
                                          "spaceBefore": 13, "spaceAfter": 2, "keepWithNext": 1}),
        "testo": ParagraphStyle("testo", **base),
        "voce": ParagraphStyle("voce", **{**base, "spaceBefore": 4, "spaceAfter": 2}),
        "passo": ParagraphStyle("passo", **{**base, "leftIndent": 14, "firstLineIndent": 0, "spaceBefore": 6}),
        "porta": ParagraphStyle("porta", **{**base, "fontName": "Sans-Italic", "fontSize": 8.5, "textColor": GRIGIO, "leftIndent": 14}),
        "punto": ParagraphStyle("punto", **{**base, "leftIndent": 12, "firstLineIndent": -9, "spaceBefore": 3}),
        "rif": ParagraphStyle("rif", **{**base, "fontSize": 8.5, "leading": 11.5, "leftIndent": 20, "firstLineIndent": -20, "spaceBefore": 3}),
        "box": ParagraphStyle("box", **{**base, "fontSize": 10, "leading": 14.2}),
        "avviso": ParagraphStyle("avviso", **{**base, "fontSize": 8, "leading": 11, "textColor": GRIGIO}),
    }


def data_italiana(iso):
    anno, mese, giorno = iso.split("-")
    return f"{int(giorno)} {MESI[int(mese) - 1]} {anno}"


def etichetta_fonte(f):
    """Testo breve e collegamenti di una fonte, già protetti per il PDF."""
    tipo, ident = f.get("tipo", ""), f.get("id", "")
    nome = escape(f"{tipo} {ident}" if ident else f"{tipo}: fonte non reperita")
    if f.get("url"):
        nome = f'<a href="{escape(f["url"], {chr(34): "&quot;"})}" color="#14665a">{nome}</a>'
    doi = ""
    if f.get("url_doi"):
        doi = f' · <a href="{escape(f["url_doi"], {chr(34): "&quot;"})}" color="#14665a">DOI {escape(f.get("doi", ""))}</a>'
    return nome + doi


class Costruttore:
    def __init__(self, scheda):
        self.s = scheda
        self.st = stili()
        self.numeri = {}   # chiave fonte -> numero
        self.fonti = []    # fonti nell'ordine di prima comparsa

    def numero(self, f):
        chiave = (f.get("tipo"), f.get("id") or f.get("titolo") or "")
        if chiave not in self.numeri:
            self.numeri[chiave] = len(self.fonti) + 1
            self.fonti.append(dict(f))
        elif not f.get("verificata"):  # stesso identificativo con stati diversi: si dichiara il più prudente
            self.fonti[self.numeri[chiave] - 1]["verificata"] = False
        return self.numeri[chiave]

    def note(self, v):
        numeri = sorted({self.numero(f) for f in v.get("fonti", [])})
        return "".join(f' <a href="#rif{n}" color="#14665a"><font size="7.5">[{n}]</font></a>' for n in numeri)

    def voce(self, v, stile="voce", titolo=None):
        livello = v["livello"]
        testa = f"<b>{escape(titolo)}</b> " if titolo else ""
        etichetta = f'<font size="7" color="{COLORE_LIVELLO[livello]}"><b>{livello.upper()}</b></font> '
        return Paragraph(f"{testa}{etichetta}{escape(v['testo'])}{self.note(v)}", self.st[stile])

    def sezione(self, titolo, elementi):
        if not elementi:
            return []
        elementi = list(elementi)
        # il titolo resta unito alla prima voce
        return [KeepTogether([Paragraph(escape(titolo), self.st["sez"]), elementi[0]]), *elementi[1:]]

    def catena(self):
        passi = self.s.get("catena", [])
        nomi = {p["id"]: p["passo"] for p in passi}
        elementi = []
        for p in passi:
            blocco = [self.voce(p, "passo", titolo=p["passo"])]
            if p.get("verso"):
                blocco.append(Paragraph("porta a: " + "; ".join(escape(nomi[i]) for i in p["verso"]), self.st["porta"]))
            elementi.append(KeepTogether(blocco))
        return elementi

    def riferimenti(self):
        righe = []
        for n, f in enumerate(self.fonti, 1):
            titolo = escape(f.get("titolo", ""))
            stato = "verificata" if f.get("verificata") else "non verificata"
            colore = "#1d6b35" if f.get("verificata") else "#9a5200"
            righe.append(Paragraph(
                f'<a name="rif{n}"/>[{n}] {etichetta_fonte(f)}' + (f" — {titolo}" if titolo else "")
                + f' <font color="{colore}">({stato})</font>', self.st["rif"]))
        return self.sezione("Fonti", righe)

    def corpo(self):
        s, st = self.s, self.st
        sotto = f"{TIPI.get(s['tipo'], s['tipo'])} · {data_italiana(s['data'])}"
        if s["domanda"].strip() != s["titolo"].strip():
            sotto += f" · domanda: {s['domanda']}"
        box = Table([[Paragraph(escape(s["sintesi"]), st["box"])]], colWidths=[A4[0] - 36 * mm - 12])
        box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), FONDO), ("LINEBEFORE", (0, 0), (0, -1), 3, TEAL),
                                 ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                                 ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
        legenda = "; ".join(f'<font color="{COLORE_LIVELLO[k]}"><b>{k}</b></font> = {d}' for k, d in LIVELLI)
        elementi = [
            Paragraph(escape(s["titolo"]), st["titolo"]),
            Paragraph(escape(sotto), st["sotto"]),
            HRFlowable(width="100%", thickness=1.2, color=TEAL, spaceBefore=4, spaceAfter=8),
            box, Spacer(1, 4),
            Paragraph(f"Livello di ogni affermazione: {legenda}. «Verificata» indica una fonte riletta; "
                      "«non verificata» una fonte non riletta.", st["avviso"]),
        ]
        voci = lambda campo: [self.voce(v, titolo=v.get("nome")) for v in s.get(campo, [])]
        elementi += self.sezione("Funzionamento normale", voci("funzionamento_normale"))
        elementi += self.sezione("Che cosa si altera", voci("alterazione"))
        elementi += self.sezione("Catena dei meccanismi", self.catena())
        elementi += self.sezione("Precursori", voci("precursori"))
        elementi += self.sezione("Bersagli molecolari", voci("bersagli"))
        for campo, nome in RISULTATI:
            elementi += self.sezione(f"Risultati {nome}", [self.voce(v, titolo=v.get("nome")) for v in s.get("risultati", {}).get(campo, [])])
        elementi += self.sezione("Che cosa non si sa", [Paragraph("• " + escape(x), st["punto"]) for x in s.get("lacune", [])])
        if s.get("conclusioni"):
            elementi += self.sezione("Conclusioni", [Paragraph(escape(s["conclusioni"]), st["testo"])])
        if s.get("note"):
            elementi += self.sezione("Note", [Paragraph(escape(s["note"]), st["testo"])])
        elementi += self.riferimenti()
        elementi += [Spacer(1, 10), Paragraph(
            "Questa scheda descrive meccanismi e studi a scopo di esplorazione e studio: non è un'indicazione di cura "
            "e non sostituisce il parere di un professionista.", st["avviso"])]
        return elementi


def pie_pagina(canvas, doc):
    canvas.saveState()
    canvas.setFont("Sans", 7.5)
    canvas.setFillColor(GRIGIO)
    canvas.drawString(18 * mm, 10 * mm, f"Meccanismi molecolari · autore {AUTORE} · uso privato")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"pagina {doc.page}")
    canvas.restoreState()


def genera(scheda, destinazione):
    """Scrive il PDF di una scheda già controllata (con i collegamenti calcolati da costruisci)."""
    registra_caratteri()
    destinazione = Path(destinazione)
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(destinazione), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=18 * mm, title=scheda["titolo"], author=AUTORE,
                            subject=f"Scheda di Meccanismi molecolari: {scheda['domanda']}",
                            creator="Meccanismi molecolari", invariant=1)
    doc.build(Costruttore(scheda).corpo(), onFirstPage=pie_pagina, onLaterPages=pie_pagina)
    return destinazione


def main(argv=None):
    import costruisci
    ap = argparse.ArgumentParser()
    ap.add_argument("id", nargs="?")
    ap.add_argument("--tutte", action="store_true")
    ap.add_argument("--radice", default=str(Path(__file__).resolve().parent.parent))
    a = ap.parse_args(argv)
    if bool(a.id) == a.tutte:
        ap.error("indica l'id di una scheda oppure --tutte")
    radice = Path(a.radice)
    nomi = [p.stem for p in sorted((radice / "data" / "schede").glob("*.json"))] if a.tutte else [a.id]
    for nome in nomi:
        percorso = radice / "data" / "schede" / f"{nome}.json"
        if not percorso.exists():
            print(f"{nome}: scheda non trovata", file=sys.stderr)
            return 1
        scheda = json.loads(percorso.read_text(encoding="utf-8"))
        errori = costruisci.controlla(scheda, nome)  # controlla e calcola i collegamenti
        if errori:
            print("\n".join(errori), file=sys.stderr)
            return 1
        print("creato", genera(scheda, radice / "reports" / f"{nome}.pdf"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
