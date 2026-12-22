import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "scripts"))
import costruisci  # noqa: E402

MODELLO = json.loads((RADICE / "modelli" / "scheda.modello.json").read_text(encoding="utf-8"))


class Controlli(unittest.TestCase):
    def setUp(self):
        self.s = copy.deepcopy(MODELLO)
        self.s["precursori"][0]["fonti"] = [{"tipo": "PMID", "id": "", "titolo": "", "verificata": False}]

    def errori(self):
        return "\n".join(costruisci.controlla(self.s, "nome-scheda"))

    def test_modello_valido(self):
        self.assertEqual(self.errori(), "")

    def test_senza_fonti_solo_ipotesi(self):
        self.s["funzionamento_normale"][0]["livello"] = "umano"
        self.assertIn("solo un'ipotesi", self.errori())

    def test_fonte_vuota_non_basta(self):
        self.s["precursori"][0]["livello"] = "umano"
        self.assertIn("solo un'ipotesi", self.errori())

    def test_campo_scritto_male(self):
        self.s["bersaglio"] = []
        self.assertIn("non previsto: bersaglio", self.errori())

    def test_verificata_senza_identificativo(self):
        self.s["precursori"][0]["fonti"][0]["verificata"] = True
        self.assertIn("senza identificativo", self.errori())

    def test_identificativo_non_valido(self):
        self.s["precursori"][0]["fonti"][0]["id"] = "abc"
        self.assertIn("non valido", self.errori())

    def test_doi_accanto_al_pmid(self):
        f = self.s["precursori"][0]["fonti"][0]
        f.update(id="1", doi="10.1000/prova")
        self.assertEqual(self.errori(), "")
        self.assertEqual(f["url_doi"], "https://doi.org/10.1000/prova")
        f["doi"] = "sbagliato"
        self.assertIn("DOI non valido", self.errori())

    def test_cifre_non_latine(self):
        self.s["precursori"][0]["fonti"][0]["id"] = "\u0661\u0662"
        self.assertIn("non valido", self.errori())

    def test_collegamento_calcolato_e_non_accettato_dal_file(self):
        f = self.s["precursori"][0]["fonti"][0]
        f["url"] = "javascript:alert(1)"
        self.errori()
        self.assertNotIn("url", f)
        f["id"] = "1"
        self.errori()
        self.assertEqual(f["url"], "https://pubmed.ncbi.nlm.nih.gov/1/")

    def test_catena_verso_passo_inesistente(self):
        self.s["catena"][0]["verso"] = ["p9"]
        self.assertIn("non esistono", self.errori())

    def test_lacune_obbligatorie(self):
        self.s["lacune"] = []
        self.assertIn("lacune", self.errori())

    def test_tipi_sbagliati_non_fanno_cadere_lo_script(self):
        self.s["funzionamento_normale"][0]["livello"] = []
        self.s["precursori"][0]["fonti"][0]["tipo"] = {}
        self.s["risultati"]["chimici"] = "x"
        self.assertTrue(self.errori())

    def test_archivio(self):
        with tempfile.TemporaryDirectory() as d:
            cartella = Path(d) / "data" / "schede"
            cartella.mkdir(parents=True)
            (cartella / "nome-scheda.json").write_text(json.dumps(self.s), encoding="utf-8")
            self.assertEqual(costruisci.main(["--radice", d, "--senza-pdf"]), 0)
            arch = json.loads((Path(d) / "data" / "archivio.json").read_text(encoding="utf-8"))
            self.assertEqual([s["id"] for s in arch["schede"]], ["nome-scheda"])


if __name__ == "__main__":
    unittest.main()
