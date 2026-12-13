#!/usr/bin/env python3
"""Test offline di senior_analyst: dati sintetici + dati reali del repo.

Uso: python3 scripts/test_senior_analyst.py   (exit != 0 se un test fallisce)
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import senior_analyst as sa

RADICE = Path(__file__).resolve().parent.parent


def data_sintetica():
    return {
        "updated_at": "2026-12-12T00:00:00Z",
        "eurusd": 1.25,
        "portfolio": [{
            "ticker": "BTP-V28", "price": 102.0, "currency": "EUR",
            "gain_pct_pos": 2.0,
            "cds": {"stato": "quotato", "pb": 57.4, "data": "2026-12-11"},
        }],
        "watchlist": [
            {
                "ticker": "AAA", "price": 125.0, "currency": "USD",
                "price_asof": "2026-12-11", "earnings_date": "2026-12-17",
                "risk_contrib_pct": 40.0, "beta_ndx": 2.0, "avg_corr": 0.6,
                "gain_pct_pos": 25.0,
                "analisti": {"revisione_7g_pct": 1.5, "revisione_90g_pct": -3.0,
                             "su_30g": 4, "giu_30g": 1, "eps_n": 10,
                             "target_mediana": 150.0},
                "credito": {"debito_corrente": 1e9, "debito_lungo": 4e9,
                            "oneri_ttm": 2e8, "copertura": 5.0,
                            "conto_al": "2026-09-30", "valuta": "USD"},
                "combustione": {"fcf_ttm": 3e9, "cashflow_al": "2026-09-30",
                                "valuta": "USD"},
                "cds": {"stato": "assente", "verificato": "2026-10-17"},
                "short_interest": {"stato": "misurato", "data": "2026-11-30",
                                   "giorni": 2.5, "pct_flottante": 8.0,
                                   "pct_yahoo": 7.9},
            },
            {
                # Nome senza data earnings e senza misure pipeline (tipo ANT):
                # solo fatti, tutto il resto null dichiarato.
                "ticker": "ANT", "price": 110.0, "currency": "USD",
                "earnings_date": None,
                "analisti": {"revisione_7g_pct": -1.0, "revisione_90g_pct": None,
                             "su_30g": 0, "giu_30g": 0,
                             "target_mediana": 121.0},
                "credito": {"debito_lungo": 9e9, "conto_al": "2026-09-30",
                            "valuta": "USD"},
                "cds": {"stato": "assente", "verificato": "2026-10-17"},
                "short_interest": {"stato": "misurato", "data": "2026-11-30",
                                   "giorni": 0.4, "pct_flottante": 50.0,
                                   "pct_yahoo": 1.5},
            },
            {
                "ticker": "BBB", "price": 50.0, "currency": "USD",
                "earnings_date": "2027-02-01",
                "risk_contrib_pct": 10.0, "beta_ndx": 1.0, "avg_corr": 0.3,
                "analisti": {}, "credito": {}, "combustione": {},
            },
        ],
        "options": {
            "AAA": {"spot": 125.0, "expiries": [
                # Prima degli earnings: NON va scelta.
                {"date": "2026-12-16",
                 "calls": [{"strike": 125.0, "bid": 1.0, "ask": 1.2, "iv": 50.0}],
                 "puts": [{"strike": 125.0, "bid": 1.0, "ask": 1.2, "iv": 50.0}]},
                # Prima scadenza dopo gli earnings (17/12): questa.
                {"date": "2026-12-18",
                 "calls": [
                     {"strike": 118.75, "bid": 8.0, "ask": 8.4, "iv": 70.0},
                     {"strike": 125.0, "bid": 5.0, "ask": 5.5, "iv": 65.0},
                     {"strike": 131.25, "bid": 3.0, "ask": 3.4, "iv": 60.0}],
                 "puts": [
                     {"strike": 118.75, "bid": 2.0, "ask": 2.4, "iv": 80.0},
                     {"strike": 125.0, "bid": 4.5, "ask": 5.0, "iv": 66.0},
                     {"strike": 131.25, "bid": 9.0, "ask": 9.4, "iv": 62.0}]},
                {"date": "2026-12-24",
                 "calls": [{"strike": 125.0, "bid": 9.0, "ask": 9.5, "iv": 55.0}],
                 "puts": [{"strike": 125.0, "bid": 9.0, "ask": 9.5, "iv": 55.0}]},
            ]},
            "ANT": {"spot": 110.0, "expiries": [
                {"date": "2026-12-18",
                 "calls": [{"strike": 110.0, "bid": 5.0, "ask": 5.5, "iv": 90.0}],
                 "puts": [{"strike": 110.0, "bid": 5.0, "ask": 5.5, "iv": 90.0}]},
            ]},
        },
    }


POSIZIONI = {"posizioni": [
    {"ticker": "BTP-V28", "qta": 40000, "pmc": 100.0, "valuta": "EUR"},
    {"ticker": "AAA", "qta": 100, "pmc": 100.0, "valuta": "USD"},
    {"ticker": "ANT", "qta": 100, "pmc": 100.0, "valuta": "USD"},
    {"ticker": "BBB", "qta": 100, "pmc": 80.0, "valuta": "USD"},
]}
STATO = {"cash": {"v": 5000.0, "at": "2026-12-11"}}


class TestTabellaPosizioni(unittest.TestCase):
    def setUp(self):
        self.tab = sa.tabella_posizioni(data_sintetica(), POSIZIONI, STATO)
        self.righe = {r["ticker"]: r for r in self.tab["righe"]}

    def test_valori_eur(self):
        # BTP: 40000 * 102 / 100; USD: qta*prezzo/eurusd (1,25).
        self.assertAlmostEqual(self.righe["BTP-V28"]["valore_eur"], 40800.0)
        self.assertAlmostEqual(self.righe["AAA"]["valore_eur"], 10000.0)
        self.assertAlmostEqual(self.righe["ANT"]["valore_eur"], 8800.0)
        self.assertAlmostEqual(self.righe["BBB"]["valore_eur"], 4000.0)
        self.assertAlmostEqual(self.righe["AAA"]["controvalore"], 12500.0)

    def test_denominatori_e_pesi(self):
        den = self.tab["denominatori"]
        self.assertAlmostEqual(den["azionario_eur"], 22800.0)
        self.assertAlmostEqual(den["btp_eur"], 40800.0)
        self.assertAlmostEqual(den["liquidita_eur"], 5000.0)
        self.assertAlmostEqual(den["patrimonio_eur"], 68600.0)
        self.assertAlmostEqual(self.righe["AAA"]["peso_patrimonio_pct"],
                               10000.0 / 68600.0 * 100)
        self.assertAlmostEqual(self.righe["AAA"]["peso_azionario_pct"],
                               10000.0 / 22800.0 * 100)
        self.assertIsNone(self.righe["BTP-V28"]["peso_azionario_pct"])

    def test_impatto_eur_e_punti(self):
        imp = self.righe["AAA"]["impatto"]
        self.assertAlmostEqual(imp["+10%"]["eur"], 1000.0)
        self.assertAlmostEqual(imp["-20%"]["eur"], -2000.0)
        self.assertAlmostEqual(imp["+10%"]["punti_patrimonio"],
                               1000.0 / 68600.0 * 100)
        self.assertAlmostEqual(imp["+20%"]["punti_patrimonio"],
                               2000.0 / 68600.0 * 100)

    def test_misure_pipeline_e_gain(self):
        self.assertEqual(self.righe["AAA"]["contributo_rischio_pct"], 40.0)
        self.assertEqual(self.righe["AAA"]["beta_ndx"], 2.0)
        self.assertEqual(self.righe["AAA"]["avg_corr"], 0.6)
        self.assertEqual(self.righe["AAA"]["gain_pct_pos"], 25.0)
        # ANT: misure pipeline assenti -> None; gain calcolato da prezzo/pmc.
        self.assertIsNone(self.righe["ANT"]["contributo_rischio_pct"])
        self.assertIsNone(self.righe["ANT"]["beta_ndx"])
        self.assertIsNone(self.righe["ANT"]["avg_corr"])
        self.assertAlmostEqual(self.righe["ANT"]["gain_pct_pos"], 10.0)
        self.assertAlmostEqual(self.righe["BBB"]["guadagno_latente_eur"],
                               100 * (50.0 - 80.0) / 1.25)

    def test_liquidita_assente_patrimonio_null(self):
        tab = sa.tabella_posizioni(data_sintetica(), POSIZIONI, {})
        self.assertIsNone(tab["denominatori"]["patrimonio_eur"])
        self.assertIsNone(tab["righe"][1]["peso_patrimonio_pct"])
        self.assertTrue(any("liquidita" in a for a in tab["assenze"]))


class TestRevisioniDebitoPosizionamento(unittest.TestCase):
    def setUp(self):
        self.data = data_sintetica()
        self.tickers = ["BTP-V28", "AAA", "ANT", "BBB"]

    def test_revisioni_e_target(self):
        righe = {r["ticker"]: r for r in sa.revisioni(self.data, self.tickers)}
        self.assertEqual(righe["AAA"]["revisione_7g_pct"], 1.5)
        self.assertEqual(righe["AAA"]["revisione_90g_pct"], -3.0)
        self.assertEqual((righe["AAA"]["su_30g"], righe["AAA"]["giu_30g"]), (4, 1))
        self.assertAlmostEqual(righe["AAA"]["target_vs_prezzo_pct"], 20.0)
        self.assertIn("opinion di terzi", righe["AAA"]["natura_target"])
        self.assertIsNone(righe["ANT"]["revisione_90g_pct"])

    def test_guidance_bridge_null_se_assente(self):
        bridge = sa.guidance_bridge(None, "AAA")
        for campo in sa.CAMPI_GUIDANCE_BRIDGE:
            self.assertIsNone(bridge[campo], campo)
        self.assertEqual(bridge["stato"], "assente dichiarata")
        config = {"guidance": {"AAA": {"periodo": "Q1", "ricavi_min": 10.0,
                                       "ricavi_max": 12.0, "fonte": "10-Q"}}}
        bridge = sa.guidance_bridge(config, "AAA")
        self.assertEqual(bridge["ricavi_mid"], 11.0)
        self.assertIsNone(bridge["eps_min"])

    def test_debito_cds_e_null_dichiarati(self):
        righe = {r["ticker"]: r for r in sa.debito(self.data, self.tickers)}
        self.assertEqual(righe["AAA"]["debito_corrente"], 1e9)
        self.assertEqual(righe["AAA"]["debito_lungo"], 4e9)
        self.assertEqual(righe["AAA"]["oneri_ttm"], 2e8)
        self.assertEqual(righe["AAA"]["copertura"], 5.0)
        self.assertEqual(righe["AAA"]["conto_al"], "2026-09-30")
        self.assertIsNone(righe["AAA"]["cds_pb"])
        self.assertEqual(righe["AAA"]["cds_stato"], "assente dichiarato")
        self.assertEqual(righe["BTP-V28"]["cds_pb"], 57.4)
        self.assertIsNone(righe["AAA"]["scadenze"])
        self.assertIsNone(righe["AAA"]["covenant"])
        self.assertEqual(righe["AAA"]["fcf_ttm"], 3e9)
        self.assertIsNone(righe["BBB"]["fcf_ttm"])
        self.assertIn("null", righe["BBB"]["fcf_stato"])
        config = {"debito_extra": {"AAA": {"scadenze": [{"anno": 2030}],
                                           "covenant": "n.d. in config"}}}
        righe = {r["ticker"]: r for r in sa.debito(self.data, self.tickers, config)}
        self.assertEqual(righe["AAA"]["scadenze"], [{"anno": 2030}])

    def test_posizionamento_short_e_opzioni(self):
        righe = {r["ticker"]: r
                 for r in sa.posizionamento(self.data, self.tickers)}
        self.assertEqual(righe["AAA"]["short_interest_pct"], 8.0)
        self.assertEqual(righe["AAA"]["short_interest_giorni"], 2.5)
        self.assertEqual(righe["AAA"]["short_interest_data"], "2026-11-30")
        opz = righe["AAA"]["opzioni"]
        self.assertEqual(opz["scadenza"], "2026-12-18")  # dopo earnings 17/12
        self.assertEqual(opz["strike_atm"], 125.0)
        # mid call 5,25 + mid put 4,75 = 10,00; 10/125 = 8%.
        self.assertAlmostEqual(opz["implied_move_pct"], 8.0)
        # skew: IV put 118,75 (80) - IV call 131,25 (60) = 20 punti IV.
        self.assertAlmostEqual(opz["skew_iv_put_meno_call"], 20.0)
        self.assertIsNone(righe["AAA"]["insider"])
        self.assertIsNone(righe["AAA"]["flussi_etf"])
        self.assertIn("null", righe["AAA"]["insider_stato"])

    def test_opzioni_senza_earnings_null(self):
        righe = {r["ticker"]: r
                 for r in sa.posizionamento(self.data, self.tickers)}
        opz = righe["ANT"]["opzioni"]
        self.assertIsNone(opz["implied_move_pct"])
        self.assertIsNone(opz["skew_iv_put_meno_call"])
        self.assertIn("null dichiarati", opz["stato"])

    def test_opzioni_skew_non_calcolabile(self):
        opzioni = {"spot": 100.0, "expiries": [{"date": "2027-01-15",
                   "calls": [{"strike": 100.0, "bid": 4.0, "ask": 4.4}],
                   "puts": [{"strike": 100.0, "bid": 4.0, "ask": 4.4}]}]}
        opz = sa.opzioni_post_earnings(opzioni, "2027-01-10")
        self.assertAlmostEqual(opz["implied_move_pct"], 8.4)
        self.assertIsNone(opz["skew_iv_put_meno_call"])


class TestValoreAtteso(unittest.TestCase):
    def test_ev_valido(self):
        scenari = [{"probabilita": 0.5, "rendimento_pct": 20.0},
                   {"probabilita": 0.5, "rendimento_pct": -10.0}]
        self.assertAlmostEqual(sa.valore_atteso(scenari), 5.0)
        self.assertAlmostEqual(sa.valore_atteso([(0.25, 40.0), (0.75, 0.0)]), 10.0)

    def test_ev_null_mai_inventato(self):
        self.assertIsNone(sa.valore_atteso(None))
        self.assertIsNone(sa.valore_atteso([]))
        self.assertIsNone(sa.valore_atteso(
            [{"probabilita": None, "rendimento_pct": 10.0},
             {"probabilita": 1.0, "rendimento_pct": 0.0}]))
        self.assertIsNone(sa.valore_atteso(
            [{"probabilita": 0.5, "rendimento_pct": None},
             {"probabilita": 0.5, "rendimento_pct": 0.0}]))
        self.assertIsNone(sa.valore_atteso(  # somma != 1: nessuna normalizzazione
            [{"probabilita": 0.5, "rendimento_pct": 10.0},
             {"probabilita": 0.4, "rendimento_pct": 0.0}]))
        # Dentro la tolleranza dichiarata: calcolato.
        self.assertIsNotNone(sa.valore_atteso(
            [{"probabilita": 0.5, "rendimento_pct": 10.0},
             {"probabilita": 0.5000001, "rendimento_pct": 0.0}]))

    def test_scenari_dict_bear_base_bull_e_config_titoli_lista(self):
        # Schema reale config v554: titoli lista, scenari dict con null.
        config = {"titoli": [{"ticker": "AAA", "scenari": {
            "bear": {"probabilita": None, "rendimento_pct": None},
            "base": {"probabilita": None, "rendimento_pct": None},
            "bull": {"probabilita": None, "rendimento_pct": None}}}]}
        righe = sa.scenari_ev(["AAA"], config)
        self.assertIsNone(righe[0]["valore_atteso_pct"])
        self.assertIn("null", righe[0]["stato"])
        config["titoli"][0]["scenari"] = {
            "bear": {"probabilita": 0.25, "rendimento_pct": -20.0},
            "base": {"probabilita": 0.5, "rendimento_pct": 10.0},
            "bull": {"probabilita": 0.25, "rendimento_pct": 40.0}}
        righe = sa.scenari_ev(["AAA"], config)
        self.assertAlmostEqual(righe[0]["valore_atteso_pct"], 10.0)


class TestCapitale(unittest.TestCase):
    def test_fonti_imposta_e_unita(self):
        tab = sa.tabella_posizioni(data_sintetica(), POSIZIONI, STATO)
        cap = sa.capitale(tab)
        fonti = cap["fonti"]
        self.assertEqual(fonti["liquidita_eur"], 5000.0)
        self.assertAlmostEqual(fonti["btp_eur"], 40800.0)
        positivi = {p["ticker"]: p for p in fonti["guadagni_latenti_positivi"]}
        self.assertEqual(set(positivi), {"AAA", "ANT"})  # BBB in perdita, BTP fuori
        # AAA: 100*(125-100)/1,25 = 2000 EUR; imposta illustrativa 26%.
        self.assertAlmostEqual(positivi["AAA"]["guadagno_latente_eur"], 2000.0)
        self.assertAlmostEqual(positivi["AAA"]["imposta_stimata_eur"], 520.0)
        self.assertAlmostEqual(positivi["AAA"]["netto_stimato_eur"], 1480.0)
        self.assertEqual([p["ticker"] for p in
                          fonti["perdite_latenti_non_compensate"]], ["BBB"])
        self.assertTrue(any("minus assente" in n for n in cap["note"]))
        unita = {u["unita_eur"]: u for u in cap["unita"]}
        self.assertEqual(set(unita), {1000.0, 2500.0, 5000.0})
        self.assertAlmostEqual(unita[5000.0]["quota_liquidita_pct"], 100.0)
        self.assertAlmostEqual(unita[1000.0]["impatto"]["+10%"]["eur"], 100.0)
        self.assertAlmostEqual(unita[5000.0]["impatto"]["-20%"]["eur"], -1000.0)
        self.assertAlmostEqual(
            unita[5000.0]["impatto"]["-20%"]["punti_patrimonio"],
            -1000.0 / 68600.0 * 100)


class TestAttribuzione(unittest.TestCase):
    INI = {"seduta": "2026-10-09", "eurusd": 1.25, "cassa_eur": 5000.0,
           "posizioni": {"AAA": 100.0, "BBB": 100.0},
           "prezzi": {"AAA": 125.0, "BBB": 50.0},
           "obbligazioni": {"BTP-V28": 40000.0},
           "prezzi_obbligazioni": {"BTP-V28": {"prezzo": 102.0}},
           "qqq": 100.0}
    FIN = {"seduta": "2026-12-11", "eurusd": 1.25, "cassa_eur": 5000.0,
           "posizioni": {"AAA": 100.0, "BBB": 100.0},
           "prezzi": {"AAA": 150.0, "BBB": 50.0},
           "obbligazioni": {"BTP-V28": 40000.0},
           "prezzi_obbligazioni": {"BTP-V28": {"prezzo": 102.0}},
           "qqq": 110.0}

    def test_con_benchmark_da_snapshot(self):
        out = sa.attribuzione(self.INI, self.FIN)
        righe = {r["ticker"]: r for r in out["righe"]}
        self.assertAlmostEqual(righe["AAA"]["rendimento_prezzo_eur_pct"], 20.0)
        self.assertAlmostEqual(righe["AAA"]["variazione_eur"], 2000.0)
        # Pesi iniziali azionari: AAA 10000/14000, BBB 4000/14000.
        self.assertAlmostEqual(out["rendimento_azionario_prezzi_pct"],
                               10000.0 / 14000.0 * 20.0)
        self.assertAlmostEqual(out["benchmark"]["qqq"]["rendimento_pct"], 10.0)
        self.assertAlmostEqual(
            out["benchmark"]["qqq"]["differenza_punti_vs_azionario_prezzi"],
            10000.0 / 14000.0 * 20.0 - 10.0)
        self.assertAlmostEqual(out["patrimonio_iniziale_eur"],
                               14000.0 + 40800.0 + 5000.0)

    def test_benchmark_fornito_e_assente(self):
        ini = {k: v for k, v in self.INI.items() if k != "qqq"}
        fin = {k: v for k, v in self.FIN.items() if k != "qqq"}
        out = sa.attribuzione(ini, fin, benchmark={"SOX": {"rendimento_pct": 4.0}})
        self.assertAlmostEqual(out["benchmark"]["SOX"]["rendimento_pct"], 4.0)
        out = sa.attribuzione(ini, fin)
        self.assertIsNone(out["benchmark"])
        self.assertTrue(any("benchmark assente" in l for l in out["limiti"]))

    def test_quantita_cambiata_dichiarata(self):
        fin = dict(self.FIN, posizioni={"AAA": 150.0, "BBB": 100.0})
        out = sa.attribuzione(self.INI, fin)
        righe = {r["ticker"]: r for r in out["righe"]}
        self.assertTrue(righe["AAA"]["quantita_cambiata"])
        self.assertTrue(any("quantita' cambiate" in l for l in out["limiti"]))


class TestAlertEConfigAssente(unittest.TestCase):
    def test_definizioni_senza_soglie(self):
        categorie = {a["categoria"] for a in sa.ALERT_MATERIALI}
        self.assertEqual(categorie, {"guidance", "revisioni_analisti",
                                     "debito_cds", "kpi_tesi", "macro"})
        for alert in sa.ALERT_MATERIALI:
            self.assertIn("nessuna soglia imposta", alert["nota"])
            self.assertIn("cambio del fatto", alert["nota"])

    def test_config_senior_assente_gestita(self):
        with tempfile.TemporaryDirectory() as tmp:
            radice = Path(tmp)
            (radice / "data").mkdir()
            (radice / "config").mkdir()
            (radice / "data" / "data.json").write_text(
                json.dumps(data_sintetica()), encoding="utf-8")
            (radice / "config" / "posizioni.json").write_text(
                json.dumps(POSIZIONI), encoding="utf-8")
            (radice / "config" / "portfolio_state.json").write_text(
                json.dumps(STATO), encoding="utf-8")
            report = sa.analizza(radice)
        self.assertFalse(report["config_senior_presente"])
        self.assertTrue(any("senior_analyst.json assente" in a
                            for a in report["assenze"]))
        self.assertTrue(all(r["valore_atteso_pct"] is None
                            for r in report["scenari_ev"]))
        testo = sa.formatta_testo(report)
        self.assertIn("Denominatori EUR", testo)
        self.assertIn("ASSENZE DICHIARATE", testo)
        self.assertIn("ANT", testo)


@unittest.skipUnless((RADICE / "data" / "data.json").exists()
                     and (RADICE / "config" / "posizioni.json").exists(),
                     "dati reali del repo assenti")
class TestDatiRealiRepo(unittest.TestCase):
    def setUp(self):
        self.report = sa.analizza(RADICE)
        self.tab = self.report["tabella_posizioni"]
        self.righe = {r["ticker"]: r for r in self.tab["righe"]}

    def test_posizioni_e_denominatori_coerenti(self):
        posizioni = json.loads(
            (RADICE / "config" / "posizioni.json").read_text(encoding="utf-8"))
        attesi = {p["ticker"] for p in posizioni["posizioni"]}
        self.assertEqual(set(self.righe), attesi)
        den = self.tab["denominatori"]
        if den["liquidita_eur"] is not None:
            self.assertAlmostEqual(
                den["patrimonio_eur"],
                den["azionario_eur"] + den["btp_eur"] + den["liquidita_eur"])
            somma_pesi = sum(r["peso_patrimonio_pct"] or 0
                             for r in self.tab["righe"])
            atteso = (den["azionario_eur"] + den["btp_eur"]) \
                / den["patrimonio_eur"] * 100
            self.assertAlmostEqual(somma_pesi, atteso, places=6)
        for r in self.tab["righe"]:
            if r["valore_eur"] is not None:
                self.assertAlmostEqual(r["impatto"]["+10%"]["eur"],
                                       r["valore_eur"] * 0.10)

    def test_ant_riga_senza_rating_imposto(self):
        if "ANT" not in self.righe:
            self.skipTest("ANT non in portafoglio")
        # Nessun rating imposto nella riga misure ANT; tesi in config senior. Opzioni null senza
        # data earnings (se la data resta assente nello snapshot).
        for chiave in self.righe["ANT"]:
            self.assertNotIn("rating", chiave)
            self.assertNotIn("giudizio", chiave)
        posizionamento = {r["ticker"]: r
                          for r in self.report["posizionamento"]}
        if self.righe["ANT"]["earnings_date"] is None:
            self.assertIsNone(
                posizionamento["ANT"]["opzioni"]["implied_move_pct"])

    def test_cli_testo(self):
        testo = sa.formatta_testo(self.report)
        for sezione in ("POSIZIONI", "REVISIONI ANALISTI", "DEBITO",
                        "POSIZIONAMENTO", "CAPITALE", "ALERT MATERIALI",
                        "ASSENZE DICHIARATE", "Denominatori EUR"):
            self.assertIn(sezione, testo)
        self.assertIn("opinion di terzi", testo)


if __name__ == "__main__":
    unittest.main(verbosity=2)
