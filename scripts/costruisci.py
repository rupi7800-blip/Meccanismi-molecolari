#!/usr/bin/env python3
"""Controlla le schede in data/schede/, crea il PDF di ciascuna in reports/ e scrive data/archivio.json
(l'unico file letto dalla pagina).

Uso: python3 scripts/costruisci.py [--radice PERCORSO] [--senza-pdf]
"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import quote

TIPI = {"patologia", "azione", "sostanza", "altro"}
LIVELLI = {"consolidato", "umano", "animale", "provetta", "ipotesi"}
RISULTATI = ("biologici", "fisiologici", "chimici", "biochimici")
ELENCHI = ("funzionamento_normale", "alterazione", "precursori", "bersagli")
CON_NOME = {"precursori", "bersagli"}
CAMPI = {"id", "titolo", "domanda", "tipo", "data", "sintesi", "catena", "risultati", "lacune",
         "conclusioni", "note", *ELENCHI}
CAMPI_VOCE = {"nome", "testo", "livello", "fonti"}
CAMPI_PASSO = {"id", "passo", "verso"} | CAMPI_VOCE
CAMPI_FONTE = {"tipo", "id", "titolo", "verificata", "url", "doi", "url_doi"}
ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
FONTI = {
    "PMID": (r"\d{1,9}", "https://pubmed.ncbi.nlm.nih.gov/{}/"),
    "PMCID": (r"PMC\d+", "https://pmc.ncbi.nlm.nih.gov/articles/{}/"),
    "DOI": (r"10\.\d{4,9}/\S+", "https://doi.org/{}"),
    "NCT": (r"NCT\d{8}", "https://clinicaltrials.gov/study/{}"),
    "URL": (r"https?://[^\s<>\"']+", "{}"),
    "libro": (None, None),
}


def pieno(x):
    return isinstance(x, str) and bool(x.strip())


def campi_ignoti(oggetto, ammessi, dove, errori):
    """Un campo scritto male sparirebbe dalla pagina senza avviso."""
    for c in sorted(set(oggetto) - ammessi):
        errori.append(f"{dove}: campo non previsto: {c}")


def controlla_voce(v, dove, errori, con_nome=False, ammessi=CAMPI_VOCE):
    if not isinstance(v, dict):
        errori.append(f"{dove}: non è un oggetto")
        return
    campi_ignoti(v, ammessi, dove, errori)
    if not pieno(v.get("testo")):
        errori.append(f"{dove}: testo mancante")
    if con_nome and not pieno(v.get("nome")):
        errori.append(f"{dove}: nome mancante")
    livello = v.get("livello")
    if not isinstance(livello, str) or livello not in LIVELLI:
        errori.append(f"{dove}: livello non valido ({livello!r})")
    fonti = v.get("fonti", [])
    if not isinstance(fonti, list):
        errori.append(f"{dove}: 'fonti' deve essere una lista")
        return
    if livello != "ipotesi" and not any(isinstance(f, dict) and pieno(f.get("id")) for f in fonti):
        errori.append(f"{dove}: senza una fonte identificata è ammessa solo un'ipotesi")
    for f in fonti:
        controlla_fonte(f, dove, errori)


def controlla_fonte(f, dove, errori):
    """Controlla una fonte e le aggiunge il collegamento 'url'."""
    if not isinstance(f, dict):
        errori.append(f"{dove}: fonte non è un oggetto")
        return
    f.pop("url", None)
    f.pop("url_doi", None)
    campi_ignoti(f, CAMPI_FONTE, f"{dove}: fonte", errori)
    tipo, ident = f.get("tipo"), f.get("id", "")
    if not isinstance(tipo, str) or tipo not in FONTI:
        errori.append(f"{dove}: tipo di fonte non valido ({tipo!r})")
        return
    if not isinstance(ident, str):
        errori.append(f"{dove}: l'identificativo deve essere testo")
        return
    if not isinstance(f.get("verificata"), bool):
        errori.append(f"{dove}: 'verificata' deve essere vero o falso")
    elif f["verificata"] and not ident.strip():
        errori.append(f"{dove}: fonte verificata senza identificativo")
    doi = f.get("doi", "")
    if doi:
        forma_doi, indirizzo_doi = FONTI["DOI"]
        if not isinstance(doi, str) or not re.fullmatch(forma_doi, doi, re.ASCII):
            errori.append(f"{dove}: DOI non valido: {doi!r}")
        else:
            f["url_doi"] = indirizzo_doi.format(quote(doi, safe="/()-._;:"))
    forma, indirizzo = FONTI[tipo]
    if ident and forma:
        if not re.fullmatch(forma, ident, re.ASCII):
            errori.append(f"{dove}: identificativo {tipo} non valido: {ident!r}")
        else:
            f["url"] = indirizzo.format(quote(ident, safe="/()-._;:") if tipo == "DOI" else ident)


def controlla(s, nome):
    if not isinstance(s, dict):
        return [f"{nome}: il file deve contenere un oggetto"]
    errori = []
    campi_ignoti(s, CAMPI, nome, errori)
    for c in ("id", "titolo", "domanda", "tipo", "data", "sintesi"):
        if not pieno(s.get(c)):
            errori.append(f"{nome}: campo obbligatorio mancante: {c}")
    if errori:
        return errori
    if s["id"] != nome or not ID_RE.fullmatch(nome):
        errori.append(f"{nome}: l'id deve essere minuscolo con trattini e uguale al nome del file")
    if s["tipo"] not in TIPI:
        errori.append(f"{nome}: tipo non valido ({s['tipo']!r})")
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s["data"], re.ASCII):
            raise ValueError
        date.fromisoformat(s["data"])
    except ValueError:
        errori.append(f"{nome}: data non valida (AAAA-MM-GG)")

    for campo in ELENCHI:
        lista = s.get(campo, [])
        if not isinstance(lista, list):
            errori.append(f"{nome}: '{campo}' deve essere una lista")
            continue
        for i, v in enumerate(lista):
            controlla_voce(v, f"{nome}: {campo} {i}", errori, campo in CON_NOME)

    risultati = s.get("risultati", {})
    if not isinstance(risultati, dict) or set(risultati) - set(RISULTATI):
        errori.append(f"{nome}: 'risultati' ammette solo {', '.join(RISULTATI)}")
    else:
        for campo, lista in risultati.items():
            if not isinstance(lista, list):
                errori.append(f"{nome}: risultati {campo} deve essere una lista")
                continue
            for i, v in enumerate(lista):
                controlla_voce(v, f"{nome}: risultati {campo} {i}", errori)

    catena = s.get("catena", [])
    if not isinstance(catena, list):
        errori.append(f"{nome}: 'catena' deve essere una lista")
    else:
        passi = [p for p in catena if isinstance(p, dict)]
        ids = [p["id"] for p in passi if pieno(p.get("id"))]
        if len(ids) != len(set(ids)):
            errori.append(f"{nome}: nella catena ci sono id ripetuti")
        for i, p in enumerate(catena):
            dove = f"{nome}: catena {i}"
            controlla_voce(p, dove, errori, ammessi=CAMPI_PASSO)
            if not isinstance(p, dict):
                continue
            if not pieno(p.get("id")) or not pieno(p.get("passo")):
                errori.append(f"{dove}: servono 'id' e 'passo'")
            verso = p.get("verso", [])
            if not isinstance(verso, list) or any(x not in ids for x in verso):
                errori.append(f"{dove}: 'verso' indica passi che non esistono")

    lacune = s.get("lacune")
    if not isinstance(lacune, list) or not lacune or not all(pieno(x) for x in lacune):
        errori.append(f"{nome}: 'lacune' è obbligatoria: ciò che non si sa va dichiarato")
    for c in ("conclusioni", "note"):
        if not isinstance(s.get(c, ""), str):
            errori.append(f"{nome}: '{c}' deve essere testo")
    return errori


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--radice", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--senza-pdf", action="store_true", help="non crea i PDF (le prove sull'archivio)")
    a = ap.parse_args(argv)
    radice = Path(a.radice)
    schede, errori = [], []
    for p in sorted((radice / "data" / "schede").glob("*.json")):
        try:
            s = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            errori.append(f"{p.name}: file non valido ({e})")
            continue
        errori += controlla(s, p.stem)
        schede.append(s)
    if errori:
        print("\n".join(errori), file=sys.stderr)
        return 1
    schede.sort(key=lambda s: (s["data"], s["id"]), reverse=True)
    if not a.senza_pdf:
        import pdf_scheda  # richiede reportlab: se manca, si ferma con un messaggio chiaro
        cartella_pdf = radice / "reports"
        for s in schede:
            pdf_scheda.genera(s, cartella_pdf / f"{s['id']}.pdf")
            s["pdf"] = f"reports/{s['id']}.pdf"
        for vecchio in cartella_pdf.glob("*.pdf"):  # schede tolte: via anche il loro PDF
            if vecchio.stem not in {s["id"] for s in schede}:
                print(f"tolgo {vecchio.name}: non c'è la scheda corrispondente")
                vecchio.unlink()
    else:  # prove senza PDF: il collegamento resta per i PDF già presenti
        for s in schede:
            if (radice / "reports" / f"{s['id']}.pdf").exists():
                s["pdf"] = f"reports/{s['id']}.pdf"
    (radice / "data" / "archivio.json").write_text(
        json.dumps({"schede": schede}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"ok: {len(schede)} schede" + ("" if a.senza_pdf else ", PDF creati"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
