import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "scripts"))
import costruisci  # noqa: E402

try:
    import pdf_scheda
except SystemExit:  # reportlab o caratteri mancanti: queste prove non si possono fare
    pdf_scheda = None
try:
    import pypdf
except ImportError:
    pypdf = None

MODELLO = json.loads((RADICE / "modelli" / "scheda.modello.json").read_text(encoding="utf-8"))


def scheda_prova():
    s = copy.deepcopy(MODELLO)
    s["precursori"][0]["fonti"] = [{"tipo": "PMID", "id": "123", "doi": "10.1000/prova", "titolo": "Titolo <b>della</b> fonte & altro", "verificata": False}]
    s["precursori"][0]["livello"] = "umano"
    s["conclusioni"] = "Prova con <b>tag</b>, & commerciale, α β ≥ e accenti àèìòù."
    assert costruisci.controlla(s, "nome-scheda") == []
    return s


@unittest.skipIf(pdf_scheda is None, "reportlab o Liberation Sans non disponibili")
class Pdf(unittest.TestCase):
    def crea(self, s, nome="x.pdf"):
        d = tempfile.mkdtemp()
        return pdf_scheda.genera(s, Path(d) / nome)

    def test_file_pdf_e_riproducibile(self):
        s = scheda_prova()
        a, b = self.crea(s, "a.pdf"), self.crea(s, "b.pdf")
        self.assertTrue(a.read_bytes().startswith(b"%PDF"))
        self.assertEqual(hashlib.sha256(a.read_bytes()).hexdigest(), hashlib.sha256(b.read_bytes()).hexdigest())

    @unittest.skipIf(pypdf is None, "pypdf non disponibile")
    def test_contenuto_e_testo_non_trattato_come_codice(self):
        testo = "\n".join(p.extract_text() for p in pypdf.PdfReader(self.crea(scheda_prova())).pages)
        for atteso in ("Titolo della scheda", "Fonti", "Prova con <b>tag</b>, & commerciale", "α β ≥", "àèìòù",
                       "PMID 123", "non verificata", "autore rupi7800-blip", "non è un'indicazione di cura"):
            self.assertIn(atteso, testo)

    @unittest.skipIf(pypdf is None, "pypdf non disponibile")
    def test_collegamenti_alle_fonti(self):
        lettore = pypdf.PdfReader(self.crea(scheda_prova()))
        indirizzi = {a.get_object().get("/A", {}).get("/URI") for p in lettore.pages for a in p.get("/Annots", [])}
        self.assertIn("https://pubmed.ncbi.nlm.nih.gov/123/", indirizzi)
        self.assertIn("https://doi.org/10.1000/prova", indirizzi)

    def test_scheda_lunga_e_senza_parti_facoltative(self):
        s = scheda_prova()
        s["funzionamento_normale"] = s["funzionamento_normale"] * 60
        s["alterazione"] = s["bersagli"] = []
        s["note"] = ""
        self.assertTrue(self.crea(s).stat().st_size > 1000)

    def test_costruzione_dell_archivio_crea_i_pdf(self):
        with tempfile.TemporaryDirectory() as d:
            cartella = Path(d) / "data" / "schede"
            cartella.mkdir(parents=True)
            (cartella / "nome-scheda.json").write_text(json.dumps(MODELLO), encoding="utf-8")
            (Path(d) / "reports").mkdir()
            (Path(d) / "reports" / "vecchia.pdf").write_bytes(b"%PDF-vecchio")
            self.assertEqual(costruisci.main(["--radice", d]), 0)
            arch = json.loads((Path(d) / "data" / "archivio.json").read_text(encoding="utf-8"))
            self.assertEqual(arch["schede"][0]["pdf"], "reports/nome-scheda.pdf")
            self.assertTrue((Path(d) / "reports" / "nome-scheda.pdf").read_bytes().startswith(b"%PDF"))
            self.assertFalse((Path(d) / "reports" / "vecchia.pdf").exists(), "il PDF di una scheda tolta va via")

    def test_il_campo_pdf_non_si_scrive_a_mano(self):
        s = copy.deepcopy(MODELLO)
        s["pdf"] = "reports/altro.pdf"
        self.assertIn("campo non previsto: pdf", "\n".join(costruisci.controlla(s, "nome-scheda")))


if __name__ == "__main__":
    unittest.main()
