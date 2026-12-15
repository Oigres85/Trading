"""I numeri dell'analisi del libro: attribuzione, rischio, fattori, stress, tecnica, catalizzatori.

Uso:  python3 scripts/numeri_libro.py [--sedute N] [--json FILE] [--registra]
      --sedute 1  -> l'ultima seduta (analisi giornaliera, il default)
      --sedute 5  -> la settimana
      --registra  -> scrive la riga della seduta CONCLUSA nel registro della performance
                     (memoria/registro_performance.jsonl). Mai durante la seduta. Lo passa
                     scripts/analisi.py a ogni «Aggiorna analisi».

Lo script CALCOLA, il modello SCRIVE (regola v448): qui non c'e' nessuna frase di giudizio,
solo grandezze col proprio denominatore. Il formato della lettura sta in memoria/FORMATO_ANALISI.md.

Posizioni da memoria/LIBRO.md (mai dalla pipeline, v439); barre giornaliere vere da
stockanalysis.com via brief.barre(); macro dalla pipeline via brief.macro_dalla_pipeline().

v474 (decisioni del CEO del 09/10/2026) — tre blocchi nuovi, tutti CALCOLATI qui:
  SEGNALI MACRO   il colore di LIBRO.md §1ter dalle sue sei famiglie, con le soglie che il
                      libro dichiara convenzioni; la reazione si legge dal libro parola per parola;
  DECISIONI APERTE    per ogni decisione confermata e non eseguita (LIBRO.md §1quinquies) quanto
                      e' costato o ha fatto guadagnare aspettare dalla chiusura della conferma;
  REGISTRO            il libro in dollari e il patrimonio in euro contro QQQ, il riferimento
                      scelto dal CEO, a rendimento ponderato per il tempo (LIBRO.md §0).

v484 (decisioni del CEO del 14/10/2026, sera) — tre blocchi nuovi, anche questi CALCOLATI qui:
  CALO DAL MASSIMO    il calo dell'azionario dal suo massimo sul rendimento ponderato per il tempo del
                      registro: una MISURA (fino al 14/11/2026 era il «salvavita», con una vendita a -30%);
  PIANO DI RIDUZIONE  un terzo dei semiconduttori del libro in proporzione al rischio di ciascuno: dal
                      14/11/2026 NON si stampa piu' (era il gradino del salvavita); resta il calcolo, che
                      da' alla sintesi il peso dei semiconduttori;
  SCADENZE            ogni CONFLITTO con i suoi conti successivi e l'esame scritto prima (§1quinquies).

v486 (decisione del CEO del 15/10/2026, «non vendi sui ribassi ma sui massimi») — al primo arancione
il gradino non e' stato eseguito e la regola e' cambiata: arancione e rosso restano COLORI (un segnale,
e una prova CONTRO nella tenuta) ma non vendono piu'. Il piano si esegue solo col salvavita scattato.

v543 (decisione del CEO del 14/11/2026, «andiamo in ottica di analisi finanziaria non regole rigide») — il
salvavita a -30% e' ELIMINATO come regola: nessuna vendita automatica, in nessuno stato. Il calo dal massimo
resta una misura, e il suo vecchio gradino non si stampa piu'.
"""
import argparse, json, math, re, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
from comuni import art, r2_rumore  # noqa: E402 — v510: l'articolo davanti a un numero; il pavimento del rumore

FATTORI = ["QQQ", "SMH", "SPY", "TLT", "HYG", "IBIT", "RSP"]
# Uno shock alla volta, propagato coi beta di ciascun titolo. Non si sommano: si sovrappongono.
SCENARI = {"Nasdaq 100 -10%": ("QQQ", -0.10), "Semiconduttori -15%": ("SMH", -0.15),
           "Credito HY -3%": ("HYG", -0.03), "Bitcoin -20%": ("IBIT", -0.20),
           "Treasury lunghi -8%": ("TLT", -0.08)}
MIN_BARRE_MATRICE = 200   # sotto, il titolo esce dalla matrice e si NOMINA (v406)


def misure_rischio(R, w):
    """R: rendimenti log (sedute x titoli), w: pesi che sommano a 1.
    Contributo al rischio di Euler (somma 1 per costruzione), VaR/ES storici, scommesse
    effettive 1/((1-rho)H + rho) con H l'Herfindahl dei pesi VERI (v430)."""
    w = np.asarray(w, float)
    port = R @ w
    cov = np.cov(R, rowvar=False)
    var_p = float(w @ cov @ w)
    mcr = w * (cov @ w) / var_p
    corr = np.corrcoef(R, rowvar=False)
    iu = np.triu_indices(R.shape[1], 1)
    rho = float(corr[iu].mean())
    H = float((w ** 2).sum())
    cum = np.cumsum(port)
    q5 = np.percentile(port, 5)
    r5 = np.convolve(port, np.ones(5), "valid")
    return {"vol_ann": math.sqrt(var_p * 252), "mcr": [float(x) for x in mcr],
            "var95": -float(q5), "var99": -float(np.percentile(port, 1)),
            "es95": -float(port[port <= q5].mean()),
            "maxdd": float(math.exp((cum - np.maximum.accumulate(cum)).min()) - 1),
            "rho": rho, "scommesse_eff": 1 / ((1 - rho) * H + rho),
            "peggior_seduta": float(math.exp(port.min()) - 1),
            "peggior_settimana": float(math.exp(r5.min()) - 1)}


def beta(y, x):
    c = np.cov(y, x)
    return float(c[0, 1] / c[1, 1]), float(c[0, 1] ** 2 / (c[0, 0] * c[1, 1]))


def attribuzione(qty, prezzo_ini, prezzo_fine):
    """P&L per titolo a quantita' costanti. Un titolo senza prezzo iniziale e' None, mai 0:
    uno zero direbbe 'fermo', un buco dice 'non misurabile' (v205)."""
    pnl = {t: (qty[t] * (prezzo_fine[t] - prezzo_ini[t]) if prezzo_ini.get(t) else None) for t in qty}
    base = sum(qty[t] * prezzo_ini[t] for t in qty if prezzo_ini.get(t))
    tot = sum(v for v in pnl.values() if v is not None)
    return pnl, (tot / base if base else None)


def _barre_o_vuoto(tk):
    """Le barre dei nomi ACCESSORI (leader non posseduti, decisioni su nomi fuori dal libro, posizioni
    chiuse dopo l'ultima riga del registro): un nome che non risponde diventa un buco dichiarato a
    valle, non porta via l'intera analisi."""
    import brief
    try:
        return brief.barre(tk)
    except Exception:
        return []


def seduta_comune(S, date_rif):
    """v507 — L'ULTIMA SEDUTA CHE TUTTE LE SERIE PORTANO. A seduta aperta la fonte aggiunge allo storico la barra in
    formazione in tempi diversi per titoli diversi: il 23/10/2026 alle 13:43 di New York QQQ, SMH, SPY, SKHY e BE
    avevano gia' la barra del giorno e le altre sette posizioni no, e la fine presa da QQQ faceva cadere l'INTERO
    strumento (KeyError) — semaforo, salvavita, tenuta e ordini compresi. La classe v186: le date non dipendono da noi,
    ma un risultato si misura su UNA seduta sola, e chi va piu' avanti si nomina invece di sparire.
    S: {nome: {data: chiusura}}; date_rif: le date del riferimento (QQQ), in ordine. Restituisce (le date del
    riferimento fino alla seduta comune, {nome: la sua ultima data} di chi va oltre)."""
    comuni = set(date_rif)
    for v in S.values():
        comuni &= set(v)
    if not comuni:
        return [], {}
    fine = max(comuni)
    return [d for d in date_rif if d <= fine], {t: max(v) for t, v in S.items() if v and max(v) > fine}


def calcola(sedute=1, registra=False, adesso=None):
    import brief
    pos, cassa_eur, sorv = brief.leggi_libro()
    az = [p for p in pos if p["valuta"] == "USD"]
    TK = [p["tk"] for p in az]
    decisioni = leggi_decisioni()
    ordini = leggi_ordini()               # v489 — gli ordini con limite aperti (LIBRO.md §1septies)
    reg_righe, _ = leggi_registro()
    aperte = [d["tk"] for d in (decisioni or []) if d["aperta"]]
    in_ordine = list(dict.fromkeys(o["tk"] for o in (ordini or []) if o["attivo"]))
    extra = sorted((set(aperte) | set(in_ordine) | set(LEADER)
                    | set((reg_righe[-1].get("posizioni") or {}) if reg_righe else ())) - set(TK) - set(FATTORI))
    with ThreadPoolExecutor(6) as ex:
        B = dict(zip(TK + FATTORI, ex.map(brief.barre, TK + FATTORI)))
        B.update(zip(extra, ex.map(_barre_o_vuoto, extra)))
        TEC = dict(zip(TK, ex.map(brief.tecnica, TK)))
        fuori = [t for t in dict.fromkeys(aperte + in_ordine) if t not in TK]
        TEC.update(zip(fuori, ex.map(lambda t: brief.tecnica(t, d=B.get(t) or None), fuori)))
    S = {t: {x["t"]: (x.get("a") or x["c"]) for x in B[t]} for t in TK + FATTORI}
    dq, avanti = seduta_comune(S, [x["t"] for x in B["QQQ"]])     # v507 — una seduta sola per tutti
    fine, ini, ini21 = dq[-1], dq[-1 - sedute], dq[-22]
    qty = {p["tk"]: p["qta"] for p in az}
    pmc = {p["tk"]: p["pmc"] for p in az}
    px = {t: S[t][fine] for t in TK}
    # ⚠⚠ v516 — chi ha un'OPERAZIONE DOPO la seduta del blocco (LIBRO.md §1decies): la chiusura di `fine` e' di PRIMA
    #   dell'operazione, e misurarci contro il carico afferma un guadagno o una perdita mai avvenuti (INTC il 30/10/2026,
    #   comprata a 64,50 il giorno del -29,7%: la chiusura comune era quella del 29/10, 92,07, e il blocco scriveva «+43%
    #   sul carico»). Si valuta al prezzo di ADESSO (la quota, con la sua seduta), e il periodo non la conta: in quelle
    #   quantita' non era in portafoglio. Un nome senza quota resta alla chiusura e il confronto col carico non si fa.
    ops = leggi_operazioni()
    dopo = dopo_la_seduta(ops, qty, fine)
    for t in dopo:
        q_ora = (TEC.get(t) or {}).get("px")
        if q_ora:
            px[t] = q_ora
            dopo[t]["quota"] = (TEC.get(t) or {}).get("seduta_quota")
    val = {t: qty[t] * px[t] for t in TK}
    tot = sum(val.values())
    w = {t: val[t] / tot for t in TK}

    # ⚠⚠ v519 — e chi ha un'operazione DURANTE il periodo, dopo la chiusura d'inizio: alla chiusura d'inizio non era in
    #   portafoglio in quelle quantita'. Il 30/10/2026 INTC e ORCL, comprate quel giorno, entravano nel risultato della
    #   seduta come se fossero state tenute dalla chiusura del 29/10: INTC -3.420 $ per un calo avvenuto PRIMA
    #   dell'acquisto a 64,50, e il libro «-7,78%» contava 3.953 $ di perdite mai avute. La v516 escludeva solo le
    #   operazioni dopo la seduta del blocco. Restano fuori dal periodo, e si dice cosa hanno fatto dal prezzo d'acquisto
    durante = entrate_nel_periodo(ops, qty, ini, fine)
    durante21 = entrate_nel_periodo(ops, qty, ini21, fine)
    for t, x in durante.items():
        if x["da_zero"]:
            x["dall_acquisto"] = qty[t] * px[t] - x["spesa"]
    pnl, ret = attribuzione(qty, {t: (None if t in dopo or t in durante else S[t].get(ini)) for t in TK}, px)
    pnl21, ret21 = attribuzione(qty, {t: (None if t in dopo or t in durante21 else S[t].get(ini21)) for t in TK}, px)
    out = {"fine": fine, "inizio": ini, "sedute": sedute, "tot_usd": tot, "cassa_eur": cassa_eur,
           "ret_libro": ret, "pnl_libro": sum(v for v in pnl.values() if v is not None),
           "ret_21": ret21, "pnl_21": sum(v for v in pnl21.values() if v is not None), "avanti": avanti,
           "bench": {f: S[f][fine] / S[f][ini] - 1 for f in FATTORI},
           "bench_21": {f: S[f][fine] / S[f][ini21] - 1 for f in FATTORI},
           "titoli": [{"tk": t, "peso": w[t], "pnl": pnl[t], "pnl_21": pnl21[t],
                       "vs_pmc": (None if t in dopo and not dopo[t].get("quota") else px[t] / pmc[t] - 1),
                       "latente": (None if t in dopo and not dopo[t].get("quota") else qty[t] * (px[t] - pmc[t]))}
                      for t in TK],
           "dopo_seduta": dopo, "durante": durante, "durante_21": sorted(durante21)}

    lunghi = [t for t in TK if len(B[t]) >= MIN_BARRE_MATRICE]
    out["esclusi_matrice"] = [t for t in TK if t not in lunghi]
    date = sorted(set.intersection(*[set(S[t]) for t in lunghi + FATTORI]))
    rend = lambda t: np.array([math.log(S[t][date[i]] / S[t][date[i - 1]]) for i in range(1, len(date))])
    R = np.column_stack([rend(t) for t in lunghi])
    F = {f: rend(f) for f in FATTORI}
    wl = np.array([w[t] for t in lunghi]); wl = wl / wl.sum()
    ris = misure_rischio(R, wl)
    ris["mcr"] = dict(zip(lunghi, ris["mcr"]))
    ris["n_sedute"] = len(date) - 1
    port = R @ wl
    ris["beta_libro"] = {f: beta(port, F[f]) for f in FATTORI if f != "RSP"}
    out["rischio"] = ris

    bt = {t: {f: beta(R[:, i], F[f])[0] for f in F} for i, t in enumerate(lunghi)}
    st = {}
    for nome, (f, s) in SCENARI.items():
        # chi e' fuori dalla matrice non ha un beta proprio: usa quello del LIBRO, e si dichiara.
        # Non un nome scelto a mano: un registro di somiglianze invecchia da solo (C10).
        det = {t: val[t] * (bt[t][f] if t in bt else ris["beta_libro"][f][0]) * s for t in TK}
        st[nome] = {"pnl": sum(det.values()), "pct": sum(det.values()) / tot,
                    "r2": ris["beta_libro"][f][1], "peggiori": sorted(det.items(), key=lambda x: x[1])[:3]}
    out["stress"] = st
    out["stress_proxy"] = {"fuori_matrice": out["esclusi_matrice"], "usa": "beta del libro"}

    out["tecnica"] = [{"tk": t, **{k: TEC[t].get(k) for k in
                       ("px", "d50_atr", "d200_atr", "supporto20", "supp_atr", "resistenza20", "res_atr",
                        "atr_pct", "dmax52_pct", "seduta_quota")}} for t in TK]
    out["calendario"] = brief.calendario_trimestrali(TK + [s["tk"] for s in sorv] + fuori, giorni=45)
    # v474 — semaforo, decisioni aperte, registro. Il file della pipeline si apre in una funzione
    #   propria: le POSIZIONI di questo corpo restano quelle del libro (v439, gate v460).
    pipe = _carica_pipeline()
    # v511 — le serie macro lette ALLA FONTE una volta per giro (scripts/fonti_dirette.py), la pipeline come ripiego
    #   dichiarato: il credito e i tassi del semaforo, il credito sul libro e il cambio del patrimonio non aspettano
    #   piu' la coda del cron di GitHub (decisione del CEO del 25/10/2026)
    import fonti_dirette
    giro = fonti_dirette.del_giro(pipe)
    out["fonti"] = giro
    out["macro"] = brief.macro_del_giorno(giro)
    out["attesa"] = costo_attesa(tot, ris["vol_ann"], ris["var95"], ris["es95"], out["calendario"], TK)
    _fcf, _ccc = credito_dalla_pipeline(TK, giro["scelta"])
    out["credito"] = dipendenti_credito([{**x, "valore": val[x["tk"]]} for x in out["titoli"]], out["tecnica"], _fcf, _ccc)
    out["semaforo"] = semaforo(B["SMH"], {t: B.get(t) for t in LEADER}, segnali_pipeline(pipe, giro["scelta"]), adesso)
    out["semaforo"]["reazioni"] = reazioni_libro(testo_libro())
    # v481-v482 — la tenuta di ogni posizione (LIBRO.md §1sexies): la stessa funzione dei sorvegliati, e
    #   per le posizioni in perdita l'aritmetica della media con le funzioni degli ingressi (v161)
    import rotazione
    eur = {p["tk"]: p for p in pos if p["valuta"] == "EUR"}
    pat_pipe = patrimonio_pipeline(pipe, {t: p["pmc"] for t, p in eur.items()}, giro["scelta"])
    _broker = leggi_conto_broker()
    # v516 — il cambio euro/dollaro del libro e delle operazioni col loro cambio (LIBRO.md §1decies, CEO 30/10/2026):
    #   lo STESSO cambio del patrimonio e del registro (una lettura sola, v161), l'anno dalla BCE letta adesso
    out["cambio"] = cambio_libro(ops, qty, {t: (None if t in dopo and not dopo[t].get("quota") else px[t]) for t in TK},
                                 pat_pipe[0], pat_pipe[1], ((giro["scelta"] or {}).get("eurusd") or {}).get("anno"),
                                 cassa_eur, sum(p["qta"] * pat_pipe[2].get(t, (p["pmc"], ""))[0] / 100
                                                for t, p in eur.items()),
                                 broker=_broker, pmc=pmc,
                                 commissione_usd=(leggi_rendiconti() or {}).get("commissione_usd"))
    # v520 — il ROI del conto dalla fotografia del broker (LIBRO.md §1duodecies), con lo stesso cambio del blocco
    out["conto"] = roi_conto(_broker, qty, pmc, pat_pipe[0], cassa_eur)
    # v523 — il rendimento del deposito titoli dai rendiconti del broker (LIBRO.md §1terdecies), con QQQ e la BCE
    #   del giro: le stesse barre del periodo e lo stesso storico del cambio (v161)
    out["rendiconti"] = rendimenti_rendiconti(leggi_rendiconti(), B.get("QQQ"),
                                              ((giro["scelta"] or {}).get("eurusd") or {}).get("anno"))
    prima_trim = {}
    for a in out["calendario"].get("attesi") or []:
        prima_trim.setdefault(a["tk"], a.get("giorni"))       # gli attesi arrivano gia' in ordine di data
    media = {"fx": pat_pipe[0], "valore": tot, "trim": prima_trim,
             "rlibro": rotazione.serie_libro({t: B[t] for t in TK if B.get(t)}, qty),
             "rqqq": rotazione.rendimenti_per_data(B["QQQ"]),
             "rend": {t: rotazione.rendimenti_per_data(B[t]) for t in TK if B.get(t)}}
    # v489 — i pavimenti delle posizioni (la media sui pavimenti) e dei nomi con un ordine aperto, sullo
    #   storico di cinque anni e sul prezzo di adesso, come quelli dei sorvegliati (rotazione.py)
    con_pav = list(dict.fromkeys(TK + in_ordine))
    with ThreadPoolExecutor(6) as ex:
        BL = dict(zip(con_pav, ex.map(rotazione.barre_lunghe, con_pav)))
    # v492 — la serie della societa' di oggi: il veicolo di quotazione (SPAC) si taglia, dal registro SEC letto
    #   dalla pipeline (rotazione.veicolo_pipeline); un nome non verificato lo dichiara
    storia = {t: rotazione.veicolo_pipeline(pipe, t) for t in con_pav}
    pav = {t: rotazione.pavimenti(BL.get(t), (TEC.get(t) or {}).get("px"), (TEC.get(t) or {}).get("atr"), adesso,
                                  veicolo=storia.get(t))
           for t in TK}
    # v492 — la lettura a 5 anni accompagna ogni INGRESSO: qui la media sulle posizioni in perdita
    cinque = {t: rotazione.lettura_5anni(BL.get(t), (TEC.get(t) or {}).get("px"), adesso, veicolo=storia.get(t))
              for t in TK}
    # v494 — la struttura delle oscillazioni di ogni posizione (richiesta del CEO del 17/10/2026): sulla stessa serie
    #   della societa' dei pavimenti, un'informazione accanto alla tenuta e non una prova in piu' (B3)
    strutt = {t: rotazione.struttura(BL.get(t), (TEC.get(t) or {}).get("px"), (TEC.get(t) or {}).get("atr"), adesso,
                                     veicolo=storia.get(t))
              for t in TK}
    out["tenuta"] = tenuta_posizioni(TK, B, righe_pipeline(pipe), out["semaforo"], px, pmc, qty, w, adesso,
                                     decisioni, media, pav, cinque=cinque, storia=storia, struttura=strutt)
    out["ordini"] = valuta_ordini(ordini, B, TEC, BL, out["calendario"], righe_pipeline(pipe), out["semaforo"],
                                  media["rlibro"], media["rqqq"], tot, media["fx"], adesso, cassa_eur=cassa_eur,
                                  intraday=brief.barre_5min, storia=storia)
    out["rimandate"] = leggi_rimandate()          # v483 — le decisioni che aspettano un evento
    # v484 — ogni CONFLITTO con la sua scadenza (i conti successivi) e l'esame scritto prima (LIBRO.md §1sexies)
    scad = {}
    for a in out["calendario"].get("attesi") or []:
        scad.setdefault(a["tk"], a)                       # gli attesi arrivano gia' in ordine di data
    out["esami"] = leggi_esami()
    out["tenuta"] = con_scadenze(out["tenuta"], scad, out["esami"], out["calendario"].get("finestra"), adesso)
    # v500 — il VWAP dall'ultima trimestrale (decisione del CEO del 18/10/2026) accanto ai pavimenti di ogni posizione
    #   e di ogni ordine: la data del comunicato da Nasdaq, l'ora dai depositi SEC che la pipeline pubblica, la serie
    #   della societa' dei pavimenti (rotazione.vwap_conti, una funzione per i tre blocchi: v161)
    ultime = rotazione.ultime_sicure(con_pav)
    ore_sec = rotazione.ore_depositi_pipeline(pipe)
    vw = {t: rotazione.vwap_conti(BL.get(t), ultime.get(t), None if ore_sec is None else ore_sec.get(t, []),
                                  (TEC.get(t) or {}).get("px"), (TEC.get(t) or {}).get("atr"), adesso,
                                  veicolo=storia.get(t))
          for t in con_pav}
    # v511 — gli oscillatori coi loro estremi, il supporto e l'accumulo, la stagionalita' del titolo (domanda del CEO del
    #   24/10, «Ok» del 25/10): informazione accanto alla tenuta, attaccata DOPO il bilancio dell'evidenza — che quindi
    #   non la vede, come la struttura (v495)
    _rp511 = righe_pipeline(pipe)
    for r in (out["tenuta"] or {}).get("righe") or []:
        r["vwap"] = vw.get(r["tk"])
        r["oscillatori"] = rotazione.oscillatori(B.get(r["tk"]), adesso)
        r["stagionalita"] = ((_rp511.get(r["tk"]) or {}).get("tv") or {}).get("stagionalita")
        # v525 — i volumi della seduta conclusa nel loro anno (la stessa funzione dei sorvegliati, v472): la sintesi li
        #   mette nel cruscotto della posizione, e prima non li calcolava nessuno per le posizioni
        r["volumi"] = rotazione.volumi(B.get(r["tk"]) or [], adesso)
    for x in (out["ordini"] or {}).get("righe") or []:
        if not x.get("errore"):
            x["vwap"] = vw.get(x["tk"])
    # v494 — le ULTIMISSIME notizie dei nomi con un parametro d'uscita acceso o un ordine d'acquisto attivo (CEO,
    #   17/10/2026: «fermo restando che anche le ultimissime news sono importanti»)
    out["segnali"] = segnali_libro(out["tenuta"], out["ordini"])
    # v499 — le notizie di TUTTE le posizioni (e degli ordini attivi), non solo di chi ha un segnale: con il semaforo
    #   verde una posizione da lasciar correre non avrebbe avuto notizie, e un evento non aspetta un segnale
    out["nomi_notizie"] = rotazione.nomi_notizie(out["segnali"], TK)
    out["notizie"] = rotazione.notizie_recenti(list(out["nomi_notizie"]), adesso=adesso)
    out["decisioni"] = (None if decisioni is None else
                        costo_decisioni(decisioni, B, {t: (TEC.get(t) or {}).get("px") for t in aperte},
                                        out["calendario"], adesso))
    out["registro"] = aggiorna_registro(B, {p["tk"]: p["qta"] for p in az}, {t: p["qta"] for t, p in eur.items()},
                                        cassa_eur, pat_pipe, out["semaforo"]["colore"], registra, adesso)
    # v484 — il gradino di riduzione calcolato PRIMA, e il salvavita sul registro (con la seduta conclusa non
    #   ancora registrata, costruita come una riga vera e non scritta)
    out["piano"] = piano_riduzione(semiconduttori_libro(), val, qty, px, pmc, ris["mcr"], R, lunghi)
    reg_ora, _ = leggi_registro()
    conc = concluse(B.get("QQQ") or [], adesso)
    out["salvavita"] = salvavita(reg_ora, nuova_riga(conc[-1]["t"], qty, {t: p["qta"] for t, p in eur.items()}, B,
                                                     cassa_eur, pat_pipe, out["semaforo"]["colore"],
                                                     reg_ora[-1] if reg_ora else None, adesso) if conc else None)
    return out


def _da_emittente(e):
    """v489 — ', dichiarata dall'emittente' quando la data viene da LIBRO.md §1octies e non dal calendario
    Nasdaq: chi legge la scadenza deve sapere da dove viene. Vuoto per Nasdaq e per le voci senza fonte."""
    f = (e or {}).get("fonte") or "calendario Nasdaq"
    import riserve                              # v542 — una riserva non e' l'emittente: la data dice da dove viene
    if riserve.etichetta(e):
        return ", " + riserve.etichetta(e)
    return "" if f == "calendario Nasdaq" else ", dichiarata dall'emittente"


def costo_attesa(tot, vol_ann, var95, es95, calendario, nomi):
    """Quanto costa ASPETTARE a decidere, e fino a quando si puo' (v464, decisione del CEO del 06/10).
    Il costo e' il rischio del libro in dollari: oscillazione tipica di una seduta e di una
    settimana, perdita di una seduta cattiva (VaR) e media delle sedute peggiori (ES).
    ⚠ La settimana e' la seduta per radice di 5: CONVENZIONE (sedute indipendenti), e si dichiara.
    La scadenza di ogni nome e' la sua PRIMA trimestrale dichiarata DALLA FONTE: nessuna data
    proiettata (v396). Un nome senza data nella finestra si NOMINA (v406): 'nessuna uscita' e
    'la fonte non la dichiara' si leggono uguali e sono cose diverse."""
    sig = vol_ann / math.sqrt(252)
    prime = {}
    for e in (calendario or {}).get("attesi") or []:
        if e["tk"] in nomi and e["tk"] not in prime:
            prime[e["tk"]] = e
    scad = sorted(prime.values(), key=lambda e: e["data"])
    return {"seduta_1s": tot * sig, "settimana_1s": tot * sig * math.sqrt(5),
            "var_usd": tot * var95, "es_usd": tot * es95,
            "scadenze": [{"tk": e["tk"], "data": e["data"], "giorni": e.get("giorni"), "fonte": e.get("fonte"),
                          "riserva": e.get("riserva")} for e in scad],
            "senza_data": [t for t in nomi if t not in prime],
            "prima": scad[0] if scad else None,
            "finestra": (calendario or {}).get("finestra"),
            "giorni_non_letti": (calendario or {}).get("giorni_non_letti") or []}


SOGLIA_CCC_PP = 1.5   # la stessa convenzione del semaforo (LIBRO.md §1ter), non una seconda


def _carica_pipeline():
    """data/data.json una volta sola, o None. Un file illeggibile non diventa mai un default: chi lo
    usa dichiara il buco (v396).
    v512 — con la lettura alla fonte del giro sovrapposta dove e' piu' recente (scripts/fonti_titoli.py: analisti,
    FedWatch, CDS, vendite allo scoperto, trimestri), come la leggono le schede e la rotazione."""
    import brief
    import fonti_titoli
    try:
        d = json.loads((Path(brief.RADICE) / "data" / "data.json").read_text(encoding="utf-8").replace("NaN", "null"))
    except (OSError, ValueError):
        return None
    return fonti_titoli.carica(d)


def fcf_di(riga):
    """Il flusso di cassa libero su 12 mesi di una riga della pipeline, o None. Se ne usa SOLO il
    segno (v404): l'importo e' nella valuta di bilancio dell'emittente. Una lettura sola (v161)."""
    return ((riga or {}).get("combustione") or {}).get("fcf_ttm")


def credito_dalla_pipeline(nomi, sc=None):
    """Da data.json: il SEGNO del flusso di cassa libero di ciascun nome (v404: solo segni e
    rapporti, mai grandezze fra titoli — SKHY pubblica in won) e macro.credit_ccc.
    None = la pipeline non lo ha; un file illeggibile da' None ovunque, mai un default.
    v511 — lo spread CCC dalla fonte letta adesso (sc = fonti_dirette.scegli), la pipeline come ripiego: lo stesso
    numero del semaforo, nello stesso giro (v161)."""
    ccc = (sc or {}).get("ccc")
    d = _carica_pipeline()
    if d is None:
        return {t: None for t in nomi}, ccc
    righe = righe_pipeline(d)
    return ({t: fcf_di(righe.get(t)) for t in nomi},
            ccc or (d.get("macro") or {}).get("credit_ccc"))


def dipendenti_credito(titoli, tecnica, fcf, ccc):
    """Il CCC dice se il credito peggiore si chiude NEL MERCATO; questo blocco dice se la chiusura
    sta ARRIVANDO AL LIBRO (v467). Il gruppo e' chi ha flusso di cassa libero negativo, cioe' chi
    deve finanziarsi fuori: il registro si muove col libro, non e' un elenco di nomi (C10).
    ⚠ E' la STESSA famiglia del semaforo (credito): una conferma sul libro non e' un secondo
    segnale (B3). Cambia la PRIORITA' delle protezioni su quei nomi, non il colore.
    titoli: [{tk, peso, pnl_21}] · tecnica: [{tk, d50_atr}] · fcf: {tk: fcf o None} · ccc: macro.credit_ccc"""
    d50 = {x["tk"]: x.get("d50_atr") for x in tecnica}
    dip = [t for t in titoli if fcf.get(t["tk"]) is not None and fcf[t["tk"]] < 0]
    aut = [t for t in titoli if fcf.get(t["tk"]) is not None and fcf[t["tk"]] >= 0]
    ignoti = [t["tk"] for t in titoli if fcf.get(t["tk"]) is None]

    def rend(gr):
        # rendimento a 21 sedute del gruppo, pesato: P&L su valore iniziale (valore - P&L).
        # Un nome senza P&L a 21 sedute e' un buco, non uno zero (v205): esce dalla base.
        ok = [t for t in gr if t.get("pnl_21") is not None]
        if not ok:
            return None
        pnl = sum(t["pnl_21"] for t in ok)
        tot = sum(t["valore"] for t in ok)
        return pnl / (tot - pnl) if tot - pnl else None

    peso_dip = sum(t["peso"] for t in dip)
    misurati = [t for t in dip if d50.get(t["tk"]) is not None]
    sotto = [t for t in misurati if d50[t["tk"]] < 0]
    quota_sotto = (sum(t["peso"] for t in sotto) / sum(t["peso"] for t in misurati)) if misurati else None
    r_dip, r_aut = rend(dip), rend(aut)
    salita = (ccc or {}).get("salita_60_pp")
    cond = {"ccc": salita is not None and salita >= SOGLIA_CCC_PP,
            "sotto_media": quota_sotto is not None and quota_sotto > 0.5,
            "peggio": r_dip is not None and r_aut is not None and r_dip < r_aut}
    misurabile = salita is not None and quota_sotto is not None and r_dip is not None and r_aut is not None
    return {"dipendenti": [{"tk": t["tk"], "peso": t["peso"], "d50_atr": d50.get(t["tk"])} for t in dip],
            "peso_dipendenti": peso_dip, "ignoti": ignoti, "quota_sotto_50": quota_sotto,
            "ret21_dipendenti": r_dip, "ret21_autofinanziati": r_aut, "salita_ccc": salita,
            "condizioni": cond, "misurabile": misurabile,
            "arrivato_al_libro": misurabile and all(cond.values())}


def righe_credito(c):
    # v500 — i numeri nella convenzione del resto dell'uscita (virgola decimale, punto per le migliaia,
    #   v442, v443): accanto a "62.640 $" un "8,205 $" all'inglese si legge 8 dollari
    p = lambda x: "n.d." if x is None else _sg(x * 100, 1) + "%"
    if not c["dipendenti"]:
        L = ["CREDITO SUL LIBRO: nessuna posizione con flusso di cassa libero negativo"]
    else:
        L = [f"CREDITO SUL LIBRO — chi brucia cassa (flusso di cassa libero negativo, deve finanziarsi fuori): "
             f"{_it(c['peso_dipendenti'] * 100, 1)}% dell'azionario · "
             + " · ".join(f"{d['tk']} {_it(d['peso'] * 100, 1)}% ({_sg(d['d50_atr'], 1)} ATR dalla media 50)"
                          for d in c["dipendenti"]),
             f"  21 sedute: chi brucia cassa {p(c['ret21_dipendenti'])} · chi si autofinanzia {p(c['ret21_autofinanziati'])}"
             f" · peso sotto la propria media 50: {'n.d.' if c['quota_sotto_50'] is None else _it(c['quota_sotto_50'] * 100, 0) + '%'}"
             f" · spread CCC {'n.d.' if c['salita_ccc'] is None else _sg(c['salita_ccc'], 2) + ' pp dal minimo di 60 sedute'}"]
        if not c["misurabile"]:
            L.append("  conferma sul libro NON MISURABILE: manca uno dei tre ingressi (non vuol dire 'non arrivata')")
        else:
            si = [k for k, v in c["condizioni"].items() if v]
            L.append(f"  conferma sul libro (CCC in salita + oltre meta' del peso sotto la media 50 + rendimento peggiore "
                     f"di chi si autofinanzia): {'ACCESA' if c['arrivato_al_libro'] else 'spenta'} "
                     f"({len(si)} condizioni su 3: {', '.join(si) or 'nessuna'}) · stessa famiglia del CCC, non un secondo segnale")
    if c["ignoti"]:
        L.append(f"  senza flusso di cassa nella pipeline (fuori dal conto, non 'si autofinanzia'): {', '.join(c['ignoti'])}")
    return L


def righe_attesa(a):
    L = [f"COSTO DELL'ATTESA: seduta tipica ±{_it(a['seduta_1s'], 0)} $ · settimana tipica ±{_it(a['settimana_1s'], 0)} $"
         f" (seduta x radice di 5, convenzione) · seduta cattiva (VaR95) -{_it(a['var_usd'], 0)} $ · media delle peggiori (ES95) -{_it(a['es_usd'], 0)} $"]
    if a["scadenze"]:
        L.append("SCADENZE (prima trimestrale dichiarata dalla fonte): "
                 + " · ".join(f"{s['tk']} {s['data']} ({s['giorni']} g{_da_emittente(s)})" for s in a["scadenze"]))
    else:
        L.append(f"SCADENZE: nessuna trimestrale dichiarata dalla fonte nei prossimi {a['finestra']} giorni")
    if a["senza_data"]:
        L.append(f"  senza data nella finestra di {a['finestra']} giorni (la fonte non la dichiara, non 'nessuna uscita'): "
                 + ", ".join(a["senza_data"]))
    if a["giorni_non_letti"]:
        L.append(f"  ⚠ {len(a['giorni_non_letti'])} giorni del calendario NON letti: le scadenze possono essere incomplete")
    return L


# ════════════════════════════════════════════════════════════════ v474 — SEMAFORO CALCOLATO
# Decisione del CEO del 09/10/2026: il colore lo calcola lo script invece di leggerlo a mano da sei
# fonti. Le soglie sono quelle di LIBRO.md §1ter, CONVENZIONI scelte col CEO il 06/10/2026 e non
# dati (v240): stanno qui come numeri perche' il codice le confronta, e un gate verifica che
# coincidano con quelle scritte nel libro — una regola in due posti diverge al primo ritocco
# (v161, v207). La REAZIONE di ogni colore invece non sta qui: si legge dal libro (v436).
SOGLIA_HY = 3.5
SOGLIA_HY_ROSSO = 4.0
SOGLIA_T10 = 5.4
SOGLIA_VOL_ALTI = 50          # percentile dell'anno: la stessa soglia della conferma d'ingresso (v473)
LEADER = ("NVDA", "AMD", "MU")        # nominati dalla regola del CEO, non un registro di somiglianze
REVISIONI_AI = ("NVDA", "MU")
# Prezzo e Leader sono il prezzo che parla due volte (LIBRO.md §1ter, B3): per il colore contano UNA.
GRUPPI_COLORE = (("prezzo", ("prezzo", "leader")), ("credito", ("credito",)), ("tassi", ("tassi",)),
                 ("fondamentali AI", ("fondamentali",)), ("leva", ("leva",)))
COLORI = {"verde": "🟢", "giallo": "🟡", "arancione": "🟠", "rosso": "🔴"}
ARTICOLO = {"verde": "del verde", "giallo": "del giallo", "arancione": "dell'arancione", "rosso": "del rosso"}
MESI = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
        "settembre", "ottobre", "novembre", "dicembre")


def _it(x, d=2):
    """Convenzione del pacchetto: virgola decimale, punto per le migliaia (v442, v443)."""
    return "n.d." if x is None else f"{x:,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def testo_beta(f, b, r2, n):
    """Il beta del libro su un fattore, col SUO R²; sotto il pavimento del rumore (comuni.r2_rumore, lo stesso delle
    schede e della pipeline) il numero non si pubblica. ⚠ v510 — «TLT 0,53 (R² 0,01)» usciva qui mentre le schede, sullo
    stesso canale, dicevano «non misurabile»: un beta sotto il rumore non e' un numero piccolo, non e' un numero (v316,
    v401, v415)."""
    pav = r2_rumore(n)
    if pav is not None and r2 is not None and r2 < pav:
        return f"{f} non misurabile (R² {_it(r2, 2)}, sotto il rumore {_it(pav, 3)} su {n} sedute)"
    return f"{f} {_it(b, 2)} (R² {_it(r2, 2)})"


def _sg(x, d=1):
    """Il segno si mette sul valore GIA' arrotondato (v496): -0,04 a una cifra e' 0,0, non "-0,0"."""
    if x is None:
        return "n.d."
    s = _it(x, d)
    nullo = not any(ch in "123456789" for ch in s)
    if nullo:
        s = s.lstrip("-")
    return ("+" if x > 0 and not nullo else "") + s


def _conta(n, uno, molti):
    return f"{n} {uno if n == 1 else molti}"


def _mese(data):
    try:
        a, m = str(data).split("-")[:2]
        return f"{MESI[int(m) - 1]} {a}"
    except (ValueError, IndexError):
        return str(data or "n.d.")


def concluse(barre, adesso=None):
    """Le barre senza quella in formazione: il semaforo legge CHIUSURE, e a seduta aperta l'ultima
    barra non lo e' ancora (v471). La stessa funzione dei volumi, non una seconda (v161)."""
    import rotazione
    return barre[:-1] if rotazione.seduta_in_corso(barre, adesso) else barre


def famiglia_prezzo(smh, adesso=None):
    """SMH sotto la propria media a 50 (primo gradino) o a 200 (secondo, quello del rosso)."""
    import brief
    b = concluse(smh or [], adesso)
    if len(b) < 200:
        return {"stato": "non misurabile", "perche": f"SMH: {len(b)} sedute concluse, la media a 200 ne chiede 200"}
    c, m50, m200, atr = b[-1]["c"], brief.sma(b, 50), brief.sma(b, 200), brief.atr_wilder(b)
    sotto200 = c < m200
    return {"stato": "acceso" if (c < m50 or sotto200) else "spento", "sotto200": sotto200, "seduta": b[-1]["t"],
            "chiusura": c, "sma50": m50, "sma200": m200,
            "d50_atr": (c - m50) / atr if atr else None, "d200_atr": (c - m200) / atr if atr else None}


def famiglia_leader(barre, adesso=None):
    """NVDA, AMD e MU INSIEME sotto la propria media a 50, con volumi alti: volume della seduta oltre
    il 50o percentile dell'anno per tutti e tre (convenzione v474). Uno solo sopra la media basta a
    dirla spenta; un nome non misurato la rende non misurabile solo se gli altri sono tutti sotto."""
    import brief, rotazione
    righe = []
    for tk in LEADER:
        b = concluse(barre.get(tk) or [], adesso)
        if len(b) < 50:
            righe.append({"tk": tk, "misurato": False}); continue
        c, m50, atr = b[-1]["c"], brief.sma(b, 50), brief.atr_wilder(b)
        righe.append({"tk": tk, "misurato": True, "seduta": b[-1]["t"], "sotto": c < m50,
                      "d50_atr": (c - m50) / atr if atr else None,
                      "vol_pct": rotazione.volumi(barre.get(tk) or [], adesso).get("vol_pct_seduta")})
    mis = [r for r in righe if r["misurato"]]
    tutti_sotto = len(mis) == len(LEADER) and all(r["sotto"] for r in mis)
    if any(not r["sotto"] for r in mis):
        stato = "spento"
    elif not tutti_sotto or any(r["vol_pct"] is None for r in mis):
        stato = "non misurabile"
    else:
        stato = "acceso" if all(r["vol_pct"] > SOGLIA_VOL_ALTI for r in mis) else "spento"
    return {"stato": stato, "righe": righe, "tutti_sotto": tutti_sotto}


def famiglia_credito(ccc, hy):
    """Spread CCC salito di 1,5 punti o piu' sul minimo di 60 sedute, OPPURE HY OAS sopra 3,5; il
    secondo gradino (per il rosso) e' HY sopra 4,0. Se un dato manca e l'altro e' spento la famiglia
    e' NON MISURABILE: quello mancante potrebbe essere acceso, e 'spento' lo affermerebbe."""
    salita = (ccc or {}).get("salita_60_pp")
    v = (hy or {}).get("valore")
    acc_ccc = salita is not None and salita >= SOGLIA_CCC_PP
    acc_hy = v is not None and v > SOGLIA_HY
    stato = "acceso" if (acc_ccc or acc_hy) else ("non misurabile" if salita is None or v is None else "spento")
    return {"stato": stato, "ccc": ccc, "hy": hy, "ccc_acceso": acc_ccc, "hy_acceso": acc_hy,
            "rosso": v is not None and v > SOGLIA_HY_ROSSO}


def famiglia_tassi(t10):
    v = (t10 or {}).get("valore")
    return {"stato": "non misurabile" if v is None else ("acceso" if v > SOGLIA_T10 else "spento"), "t10": t10}


def famiglia_fondamentali(analisti):
    """Revisioni a 30 giorni su NVDA e MU: accesa se su ALMENO UNO dei due i tagli superano i rialzi
    (lettura della regola "su NVDA/MU"). La guida sugli investimenti degli hyperscaler non e' una
    serie: non e' calcolata, e la resa lo dice ogni volta."""
    righe = []
    for tk in REVISIONI_AI:
        a = (analisti or {}).get(tk) or {}
        su, giu = a.get("su_30g"), a.get("giu_30g")
        righe.append({"tk": tk, "su": su, "giu": giu, "misurato": su is not None and giu is not None})
    acc = any(r["misurato"] and r["giu"] > r["su"] for r in righe)
    return {"stato": "acceso" if acc else ("spento" if all(r["misurato"] for r in righe) else "non misurabile"),
            "righe": righe}


def _mese_dopo(iso):
    a, m = int(str(iso)[:4]), int(str(iso)[5:7])
    return f"{a + m // 12:04d}-{m % 12 + 1:02d}-01"


def famiglia_leva(md):
    """Margin debt FINRA: l'ultimo mese contro il precedente. ⚠ Il campo 'qoq' della pipeline e' la
    variazione MENSILE nonostante il nome (v326): qui si ricalcola dallo storico, che e' il dato.
    v496 — con lo storico DATATO (`storia`) il mese prima si cerca per DATA: un mese mancante e' un buco,
    non il confronto con due mesi fa (v393). Senza `storia` (snapshot precedente) resta la lista.
    La variazione ANNUA e il suo percentile viaggiano accanto come contesto: la regola del colore
    resta quella di §1ter (il mese che scende), e una lettura in piu' non e' una prova in piu' (B3)."""
    md = md or {}
    contesto = {k: md.get(k) for k in ("yoy", "yoy_rango", "yoy_campione", "yoy_max", "storico_dal")}
    st = md.get("storia") or []
    if len(st) >= 2:
        (d0, v0), (d1, v1) = st[-2], st[-1]
        if _mese_dopo(d0) != d1 or not v0:
            return {"stato": "non misurabile", "perche": f"nello storico FINRA manca il mese prima di {_mese(d1)}",
                    **contesto}
        return {"stato": "acceso" if v1 < v0 else "spento", "var_mese": v1 / v0 - 1, "mese": d1, **contesto}
    h = md.get("history") or []
    if len(h) < 2 or not h[-2] or h[-1] is None:
        return {"stato": "non misurabile", "perche": "storico del margin debt assente o troppo corto", **contesto}
    var = h[-1] / h[-2] - 1
    return {"stato": "acceso" if var < 0 else "spento", "var_mese": var, "mese": md.get("date"), **contesto}


def resa_anno_leva(lv):
    """v496 — la variazione annua del margin debt col suo percentile, o il buco dichiarato (v406)."""
    if lv.get("yoy") is None:
        return ("sull'anno NON calcolabile: lo storico FINRA (il file xlsx che la pagina linka) non è stato "
                "letto, e la tabella della pagina copre 12 mesi")
    c = lv.get("yoy_campione") or {}
    mx = lv.get("yoy_max") or {}
    return (f"sull'anno {_sg(lv['yoy'])}%"
            + (f" ({_it(lv['yoy_rango'], 0)}° percentile delle {c.get('n')} variazioni annue da {_mese(c.get('dal'))}"
               + (f"; massimo {_sg(mx.get('value'))}% a {_mese(mx.get('date'))}" if mx.get("value") is not None else "")
               + ")" if lv.get("yoy_rango") is not None and c.get("n") else " (distribuzione non pubblicata)")
            + " — contesto, non entra nel colore")


def colore_semaforo(fam):
    """Il colore dalle famiglie (LIBRO.md §1ter): nessuna accesa verde, una gialla, due di famiglie
    DIVERSE arancione — prezzo e leader contano come una (B3). Rosso: SMH sotto la 200 E (HY sopra
    4,0 OPPURE taglio della guida capex, che lo script non vede). Con una famiglia non misurabile il
    colore e' un MINIMO: il dato mancante puo' alzarlo, mai abbassarlo."""
    accesi, ignoti = [], []
    for nome, membri in GRUPPI_COLORE:
        st = [fam[m]["stato"] for m in membri]
        if "acceso" in st:
            accesi.append(nome)
        elif "non misurabile" in st:
            ignoti.append(nome)
    colore = "verde" if not accesi else ("giallo" if len(accesi) == 1 else "arancione")
    sotto200 = bool(fam["prezzo"].get("sotto200"))
    if sotto200 and fam["credito"].get("rosso"):
        colore = "rosso"
    return {"colore": colore, "accesi": accesi, "non_misurabili": ignoti, "minimo": bool(ignoti),
            "rosso_possibile": sotto200 and colore != "rosso"}


def righe_pipeline(d):
    """{ticker: riga} da portafoglio E watchlist della pipeline: una costruzione sola per il semaforo,
    il credito sul libro e la tenuta (v161). Un file assente da' {}, mai un default (v396).
    v500 — ogni riga porta anche il proprio deposito SEC (`_sec`, da macro.sec_calendario.per_titolo): serve a
    dire se la tabella dei trimestri e' ferma (schede_progetto.deposito_oltre_la_tabella), e la pipeline lo tiene
    fuori dalla riga. Anche rotazione.py costruisce le righe da qui, non una seconda volta."""
    sec = (((d or {}).get("macro") or {}).get("sec_calendario") or {}).get("per_titolo") or {}
    return {r.get("ticker"): {**r, "_sec": sec.get(str(r.get("ticker") or "").upper())}
            for r in ((d or {}).get("portfolio") or []) + ((d or {}).get("watchlist") or []) if isinstance(r, dict)}


def segnali_pipeline(d, sc=None):
    """Gli ingressi del semaforo che vengono dalla pipeline, ciascuno con la SUA data (v431).
    v511 — credito (CCC, HY OAS) e tassi (Treasury 10A) dalla fonte letta adesso: sc = fonti_dirette.scegli, che
    porta la fonte e l'esito di ciascuno («fonte» o «pipeline», il ripiego). Analisti e leva restano della pipeline:
    una fonte raggiungibile da qui non c'e' (Yahoo 429), e il blocco FRESCHEZZA DEI DATI lo dichiara."""
    if not d:
        out = {"ccc": None, "hy": None, "t10": None, "analisti": {}, "margin": None}
    else:
        m = d.get("macro") or {}
        cr = m.get("credit") or {}
        a10 = next((s for s in ((m.get("tassi") or {}).get("scadenze") or []) if s.get("key") == "a10"), None)
        righe = righe_pipeline(d)
        out = {"ccc": m.get("credit_ccc"),
               "hy": {"valore": cr["spread_hy"], "data": cr.get("date")} if cr.get("spread_hy") is not None else None,
               "t10": ({"valore": a10["value"], "data": a10.get("observation_date")}
                       if a10 and a10.get("value") is not None else None),
               "analisti": {tk: (righe.get(tk) or {}).get("analisti") for tk in REVISIONI_AI},
               "margin": m.get("margin_debt")}
    for k in ("ccc", "hy", "t10"):
        v = (sc or {}).get(k)
        if v and v.get("valore") is not None:
            out[k] = (dict(v) if k == "ccc" else
                      {"valore": v["valore"], "data": v.get("data"), "fonte": v.get("fonte"), "esito": v.get("esito")})
    return out


def semaforo(smh, leader, seg, adesso=None):
    fam = {"prezzo": famiglia_prezzo(smh, adesso), "leader": famiglia_leader(leader or {}, adesso),
           "credito": famiglia_credito(seg.get("ccc"), seg.get("hy")), "tassi": famiglia_tassi(seg.get("t10")),
           "fondamentali": famiglia_fondamentali(seg.get("analisti")), "leva": famiglia_leva(seg.get("margin"))}
    return {"famiglie": fam, "seduta": fam["prezzo"].get("seduta"), **colore_semaforo(fam)}


def testo_libro():
    import brief
    try:
        return (Path(brief.RADICE) / "memoria" / "LIBRO.md").read_text(encoding="utf-8")
    except OSError:
        return ""


def reazioni_libro(testo):
    """La reazione di ogni colore, da LIBRO.md §1ter parola per parola: le regole stanno in un posto
    solo (v436). Un colore che manca resta fuori dal dizionario, e la resa lo dichiara."""
    i = testo.find("## 1ter")
    if i < 0:
        return {}
    j = testo.find("\n## ", i + 1)
    out, chiave = {}, None
    for riga in testo[i:j if j > 0 else len(testo)].splitlines():
        m = re.match(r"- (?:🟢|🟡|🟠|🔴) \*\*(\w+)\*\*\s*—\s*(.*)", riga)
        if m:
            chiave = m.group(1).lower()
            out[chiave] = m.group(2).strip()
        elif chiave and riga.startswith("  ") and riga.strip():
            out[chiave] += " " + riga.strip()
        else:
            chiave = None
    return {k: v.replace("**", "") for k, v in out.items()}


def righe_semaforo(s, precedente=None, mcr=None):
    f = s["famiglie"]
    st = lambda x: {"acceso": "ACCESO", "spento": "spento", "non misurabile": "NON MISURABILE"}[x["stato"]]
    L = [f"SEGNALI MACRO — {COLORI[s['colore']]} {s['colore'].upper()}"
         + (" (MINIMO)" if s["minimo"] else "")
         + f" · famiglie accese: {', '.join(s['accesi']) or 'nessuna'} ({len(s['accesi'])} su {len(GRUPPI_COLORE)} per il colore:"
         + " prezzo e leader contano come una, B3)"
         + f" · ultima chiusura {s.get('seduta') or 'n.d.'} · soglie = convenzioni scelte col CEO (LIBRO.md §1ter)"]
    p = f["prezzo"]
    if p["stato"] == "non misurabile":
        L.append(f"  prezzo: NON MISURABILE — {p['perche']}")
    else:
        L.append(f"  prezzo: SMH chiusura {_it(p['chiusura'])} · media 50 {_it(p['sma50'])} ({_sg(p['d50_atr'])} ATR) · "
                 f"media 200 {_it(p['sma200'])} ({_sg(p['d200_atr'])} ATR) — {st(p)}"
                 + (" · SOTTO LA MEDIA A 200, il livello del rosso" if p.get("sotto200") else ""))
    ld = f["leader"]
    parti = [(f"{r['tk']} {_sg(r['d50_atr'])} ATR dalla media 50, volume "
              + ("n.d." if r["vol_pct"] is None else f"{r['vol_pct']:.0f}/100")) if r["misurato"] else f"{r['tk']} n.d."
             for r in ld["righe"]]
    L.append(f"  leader: {' · '.join(parti)} — {st(ld)}"
             + (" · tutti e tre sotto la media 50 ma i volumi non sono tutti oltre il 50° percentile: in osservazione"
                if ld["tutti_sotto"] and ld["stato"] == "spento" else "")
             + " · conta col prezzo: stessa famiglia (B3)")
    c = f["credito"]
    ccc, hy = c["ccc"] or {}, c["hy"] or {}
    L.append("  credito: "
             + (f"spread CCC {_it(ccc.get('valore'))}% del {ccc.get('data') or 'n.d.'}, {_sg(ccc['salita_60_pp'], 2)} punti "
                f"dal minimo di 60 sedute (soglia +1,5)" if ccc.get("salita_60_pp") is not None else "spread CCC n.d.")
             + (f" · HY OAS {_it(hy['valore'])}% del {hy.get('data') or 'n.d.'} (soglie 3,5 e 4,0)"
                if hy.get("valore") is not None else " · HY OAS n.d.") + f" — {st(c)}")
    tv = f["tassi"]["t10"] or {}
    L.append(f"  tassi: Treasury 10 anni {_it(tv.get('valore'))}% del {tv.get('data') or 'n.d.'} (soglia 5,4) — {st(f['tassi'])}")
    # v511 — chi ha servito credito e tassi: la fonte letta adesso o la pipeline (ripiego). Senza questa riga un valore
    #   della pipeline di ieri e uno letto stamattina si leggerebbero uguali (v393, v406)
    _fz = [(n, x) for n, x in (("CCC", ccc), ("HY OAS", hy), ("Treasury", tv)) if x.get("valore") is not None]
    if _fz:
        L.append("  fonti di credito e tassi: " + " · ".join(
            f"{n} " + ("dalla pipeline (RIPIEGO)" if x.get("esito") == "pipeline" else (x.get("fonte") or "pipeline"))
            for n, x in _fz) + " — dettaglio in FRESCHEZZA DEI DATI")
    fo = f["fondamentali"]
    rev = " · ".join(f"{r['tk']} {r['su']} su, {r['giu']} giù" if r["misurato"] else f"{r['tk']} n.d." for r in fo["righe"])
    L.append(f"  fondamentali AI: revisioni a 30 giorni {rev} — {st(fo)} · la guida sugli investimenti degli "
             "hyperscaler NON è calcolata: va verificata in rete, e se un hyperscaler l'ha tagliata la famiglia è accesa")
    lv = f["leva"]
    L.append((f"  leva: margin debt FINRA di {_mese(lv['mese'])} {_sg(lv['var_mese'] * 100)}% sul mese precedente — {st(lv)}"
              if lv["stato"] != "non misurabile" else f"  leva: NON MISURABILE — {lv['perche']}")
             + f" · {resa_anno_leva(lv)}")
    if s["rosso_possibile"]:
        L.append("  ⚠ SMH sotto la media a 200: il rosso scatta col credito sopra 4,0 OPPURE con un taglio della guida "
                 "sugli investimenti AI, che lo script non vede — va verificato in rete prima di tutto il resto")
    if s["non_misurabili"]:
        L.append(f"  ⚠ colore MINIMO: {', '.join(s['non_misurabili'])} non misurabile — col dato che manca il colore "
                 "potrebbe salire, mai scendere")
    if precedente is None:
        L.append("  colore della seduta precedente: n.d. — il registro della performance non ha ancora una riga prima di questa")
    elif precedente["colore"] == s["colore"]:
        L.append(f"  colore della seduta precedente nel registro ({precedente['seduta']}): {precedente['colore']} → invariato")
    else:
        L.append(f"  ⚠⚠ COLORE CAMBIATO: da {precedente['colore']} ({precedente['seduta']}) a {s['colore']} — "
                 "va in cima alla risposta, prima di tutto il resto")
    L.append("  misura nuda: nessuna reazione prescritta, nessuna vendita o divieto automatico; decide il CEO")
    if s["colore"] in ("arancione", "rosso") and mcr:
        L.append("  chi pesa di più nel rischio oggi (contributo di Euler) — un'informazione, non una vendita: dal "
                 "15/10/2026 arancione e rosso non vendono, e dal 14/11/2026 non c'è nessuna vendita automatica (LIBRO.md §1ter): "
                 + " · ".join(f"{t} {_it(v * 100, 1)}%" for t, v in sorted(mcr.items(), key=lambda x: -x[1])[:4]))
    return L


# ════════════════════════════════════════════════════════════════ v474 — DECISIONI APERTE
UNITA_AZIONI = 10     # quantita' da decidere: il conto si fa per 10 azioni, unita' di calcolo e non consiglio
VERSI = {"vendita": ("uscita", "alleggerimento", "vendita", "riduzione"),
         "acquisto": ("ingresso", "acquisto", "incremento", "rinforzo")}


def _num_it(s):
    s = (s or "").replace("*", "").strip()
    try:
        return float(s.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def leggi_decisioni(testo=None):
    """La tabella DECISIONI APERTE di LIBRO.md (§1quinquies). None = sezione ASSENTE, che si legge
    diverso da 'nessuna decisione' (v389, v406). Si legge solo dentro il proprio titolo (v454)."""
    if testo is None:
        testo = testo_libro()
    out, sez, trovata = [], False, False
    for riga in testo.splitlines():
        if riga.startswith("## "):
            sez = "DECISIONI APERTE" in riga.upper()
            trovata = trovata or sez
            continue
        if not sez or not riga.startswith("|"):
            continue
        celle = [x.strip() for x in riga.strip().strip("|").split("|")]
        if len(celle) < 7 or celle[0] in ("Nome", "") or set(celle[0]) <= set("-: "):
            continue
        tk, dec, q, cond, liv, conf, stato = celle[:7]
        da_decidere = q.lower().startswith("da decidere")
        qta = None if da_decidere else _num_it(q)
        out.append({"tk": tk.upper(), "decisione": dec, "condizione": cond, "livello": _num_it(liv),
                    "verso": next((v for v, parole in VERSI.items() if dec.lower().startswith(parole)), None),
                    "qta": qta, "qta_testo": q, "qta_illeggibile": qta is None and not da_decidere,
                    "confermata": conf, "stato": stato, "aperta": stato.lower().startswith("aperta")})
    return out if trovata else None


def costo_decisioni(decisioni, barre, prezzi, calendario, adesso=None):
    """Per ogni decisione APERTA: il prezzo di conferma (la chiusura del giorno della conferma, dalle
    barre: non scritto a mano, v410), il prezzo di adesso, l'effetto dell'attesa, le sedute trascorse,
    la scadenza (prima trimestrale dichiarata dalla fonte, v396) e se la condizione vale ancora.
    Effetto: per una vendita qta x (adesso - conferma), per un acquisto qta x (conferma - adesso);
    positivo = l'attesa ha fatto guadagnare, negativo = e' costata. Un conto a posteriori."""
    prime = {}
    for e in (calendario or {}).get("attesi") or []:
        prime.setdefault(e["tk"], e)
    out = []
    for d in decisioni or []:
        if not d["aperta"]:
            continue
        b = concluse(barre.get(d["tk"]) or [], adesso)
        conf = next((x["c"] for x in b if x["t"] == d["confermata"]), None)
        px = prezzi.get(d["tk"])
        q, per_unita = (d["qta"], False) if d["qta"] is not None else (UNITA_AZIONI, True)
        eff = None
        if conf is not None and px is not None and d["verso"]:
            eff = q * ((px - conf) if d["verso"] == "vendita" else (conf - px))
        cond, liv = d["condizione"].lower(), d["livello"]
        vale = None
        if px is not None and liv is not None:
            vale = (px < liv) if "sotto" in cond else ((px > liv) if "sopra" in cond else None)
        out.append({**d, "conferma_px": conf, "px": px, "qta_conto": q, "per_unita": per_unita, "effetto": eff,
                    "prezzo_pct": (px / conf - 1) * 100 if (conf and px) else None,
                    "sedute": sum(1 for x in b if x["t"] > d["confermata"]),
                    "scadenza": prime.get(d["tk"]), "vale_ancora": vale})
    return out


def righe_decisioni(dd, finestra=45):
    if dd is None:
        return ["DECISIONI APERTE: sezione NON trovata in LIBRO.md — non vuol dire 'nessuna decisione aperta'"]
    if not dd:
        return ["DECISIONI APERTE: nessuna in LIBRO.md §1quinquies"]
    L = ["DECISIONI APERTE (LIBRO.md §1quinquies, confermate e non eseguite) · effetto dell'attesa per una vendita = "
         "quantità × (prezzo di adesso − chiusura del giorno della conferma): un conto a posteriori, non un giudizio"]
    for x in dd:
        if x["per_unita"]:
            qt = (f"quantità ILLEGGIBILE in LIBRO.md («{x['qta_testo']}»)" if x["qta_illeggibile"] else
                  f"quantità {x['qta_testo']}") + f": conto per {UNITA_AZIONI} azioni (unità di calcolo, non una quantità consigliata)"
        else:
            qt = f"{_it(x['qta'], 0)} azioni"
        vale = {True: "VALE ANCORA", False: "RIENTRATA — la decisione resta presa, la premessa va ridiscussa",
                None: "non valutabile"}[x["vale_ancora"]]
        cond = f"«{x['condizione']} {_it(x['livello'])}»: adesso {_it(x['px'])}, {vale}"
        if not x["verso"]:
            eff = f"verso della decisione non riconosciuto («{x['decisione']}»): effetto n.d."
        elif x["conferma_px"] is None:
            eff = f"chiusura del {x['confermata']} NON trovata nelle barre: effetto n.d."
        elif x["effetto"] is None:
            eff = "prezzo di adesso mancante: effetto n.d."
        else:
            e = x["effetto"]
            eff = ((f"l'attesa è COSTATA {_it(-e, 0)} $" if e < 0 else
                    f"l'attesa ha FATTO GUADAGNARE {_it(e, 0)} $" if e > 0 else "effetto nullo")
                   + f" finora (prezzo {_sg(x['prezzo_pct'])}% dalla conferma)")
        sc = x["scadenza"]
        scad = (f"scadenza: trimestrale {sc['data']} ({sc['giorni']} g{_da_emittente(sc)})" if sc else
                f"scadenza: nessuna trimestrale dichiarata dalla fonte nei {finestra} giorni (non 'nessuna uscita')")
        L.append(f"  {x['tk']} {x['decisione']}, {qt} · condizione {cond} · confermata il {x['confermata']}"
                 + (f" a {_it(x['conferma_px'])}" if x["conferma_px"] is not None else "")
                 + f" · {eff} · {x['sedute']} {'seduta conclusa' if x['sedute'] == 1 else 'sedute concluse'} dalla conferma"
                 + f" · {scad}")
    return L


# ════════════════════════════════════════════════════════════════ v483 — RIMANDATE DI PROPOSITO
# LIBRO.md §1quater, regola 4: una decisione che aspetta un evento si DICHIARA rimandata di proposito,
# non si lascia scadere. Il 14/10/2026 il CEO, sulla media di CRWV: "per ora attendo i conti". Una
# decisione cosi' vive in una riga del libro e, senza uno strumento che la riporti, esce dall'analisi
# alla prima compattazione — il difetto del 09/10, quando un «Aggiorna analisi» e' uscito senza la
# sezione 7 perche' gli strumenti c'erano ma nessuno li chiamava (v473). Qui la si riporta a ogni
# analisi, con la prima trimestrale del nome dichiarata dalla fonte: nessuna data scritta a mano (v410).
def _lista_sotto(testo, titoletto):
    """Le righe «- TICKER — testo» sotto un titoletto in grassetto, dentro la sezione delle decisioni del
    libro (v454: si legge solo dentro il proprio titolo). La lista finisce alla prima riga vuota dopo le
    voci o al titoletto successivo. None = sezione delle decisioni assente (v406). Una funzione sola per
    rimandate ed esami: due lettori della stessa forma divergono al primo ritocco (v161)."""
    if testo is None:
        testo = testo_libro()
    out, sez, trovata, dentro = [], False, False, False
    for riga in testo.splitlines():
        if riga.startswith("## "):
            sez = "DECISIONI APERTE" in riga.upper()
            trovata, dentro = trovata or sez, False
            continue
        if not sez:
            continue
        if riga.startswith("**"):
            dentro = riga.startswith(titoletto)
            continue
        if dentro:
            m = re.match(r"- ([A-Z][A-Z0-9.\-]*) — (.+)$", riga.strip())
            if m:
                out.append({"tk": m.group(1), "testo": m.group(2)})
            elif not riga.strip() and out:
                dentro = False
    return out if trovata else None


def leggi_rimandate(testo=None):
    """Le righe «- TICKER — cosa si rimanda» sotto il titoletto «Rimandate di proposito». None = sezione
    delle decisioni assente, che si legge diverso da 'nessuna rimandata' (v406)."""
    return _lista_sotto(testo, "**Rimandate di proposito**")


def leggi_esami(testo=None):
    """v484 — le righe «- TICKER — conti del AAAA-MM-GG · tenere se … · mediare se … · vendere se …» sotto
    il titoletto «Esami dei conflitti» (decisione del CEO del 14/10/2026: ogni CONFLITTO si decide ai conti
    successivi, con l'esame scritto prima). Un esame senza la data dei conti si legge lo stesso, e la resa
    non lo confronta con l'uscita. None = sezione delle decisioni assente (v406)."""
    rr = _lista_sotto(testo, "**Esami dei conflitti**")
    for r in rr or []:
        m = re.search(r"conti del (\d{4}-\d{2}-\d{2})", r["testo"])
        r["conti"] = m.group(1) if m else None
    return rr


def righe_rimandate(rr, calendario, finestra=45):
    """Ogni rimandata con la prima trimestrale del nome come la dichiara la fonte (§1quater, regola 2).
    Nessuna data nella finestra si dice, e non e' 'nessuna uscita' (v396)."""
    if rr is None:
        return ["RIMANDATE DI PROPOSITO: sezione delle decisioni NON trovata in LIBRO.md"]
    if not rr:
        return []
    prime = {}
    for e in (calendario or {}).get("attesi") or []:
        prime.setdefault(e["tk"], e)
    L = ["RIMANDATE DI PROPOSITO (LIBRO.md §1quinquies, §1quater regola 4) — si riprendono all'evento, "
         "non si lasciano scadere"]
    for r in rr:
        sc = prime.get(r["tk"])
        L.append(f"  {r['tk']} — {r['testo']} · " + (f"prima trimestrale {sc['data']} ({sc['giorni']} g{_da_emittente(sc)})" if sc else
                 f"nessuna trimestrale dichiarata dalla fonte nei {finestra} giorni (non 'nessuna uscita')"))
    return L

# ════════════════════════════════════════════════════════════════ v489 — ORDINI APERTI
# Il 15/10/2026 il CEO ha inserito tre ordini con limite (ORCL 65 a 129,50, OKLO 260 a 28,50, SMCI 300 a
# 32,50) e ha chiesto due volte se alzare i limiti per prendere lo storno: "perché entrare su qualche punto
# più caro quando posso acquistare bene su questo storno?". La risposta dipendeva dal TITOLO, non dal
# prezzo: uno STORNO è una pausa dentro una salita, una DISCESA no (LIBRO.md §1bis). Poi: "Rendi questa
# conversazione di oggi parte strutturale dell'analisi globale". Un ordine scritto solo in chat esce
# dall'analisi alla prima compattazione — il difetto delle rimandate (v483) — e un ordine non seguito può
# eseguirsi senza che l'analisi lo sappia. Qui ogni ordine aperto torna a ogni analisi coi fatti che servono
# a decidere se lasciarlo, spostarlo o toglierlo. Solo fatti misurati: la frase la scrive la resa (v448).
NATURA = {"intatta": "STORNO", "in correzione": "STORNO", "rotta": "DISCESA"}

# v490 — la VALIDITA' dell'ordine (CEO, 15/10/2026 sera, testuale: "Ordini giornalieri per ora"). Un ordine
#   giornaliero finisce con la propria seduta: dopo la campana non e' piu' "attivo", e' ESEGUITO o SCADUTO, e lo
#   sa solo il conto. Senza questa distinzione l'analisi del mattino dopo lo mostrava ancora attivo — un registro
#   che invecchia da solo (v410), dentro il blocco nato per tenere onesti gli ordini — e contava la sua spesa
#   come liquidita' ancora impegnata. La campana e' quella di brief.dopo_la_campana (v485): una regola, un posto
#   (v161). Una validita' non dichiarata NON si indovina: l'ordine resta attivo, e la resa lo dice.
VALIDITA = {"giornaliero": ("giornalier", "giorno", "day"), "fino a revoca": ("fino a revoca", "revoca", "gtc")}


def validita_ordine(testo):
    """'giornaliero' · 'fino a revoca' · None (non dichiarata) · il testo stesso, se non si riconosce."""
    t = (testo or "").strip().lower()
    if not t:
        return None
    return next((v for v, parole in VALIDITA.items() if t.startswith(parole)), t)


# v491 — DOPO L'ULTIMA VERIFICA. Il minimo della seduta dice SE il limite e' stato raggiunto, non QUANDO. Il 15/10/2026
#   ORCL, OKLO e SMCI hanno toccato i loro limiti fra le 15:30 e le 15:54 italiane; alle 18:02 il conto li mostrava
#   ancora attivi e non eseguiti, e dopo le 18:02 nessuno e' piu' sceso al limite (minimi dopo: ORCL 132,54, OKLO
#   28,94, SMCI 33,87). La resa della v490 diceva "puo' essere stato ESEGUITO, se l'ordine era gia' sul conto in quel
#   momento": vero, e incapace di distinguere. Ora l'ULTIMA VERIFICA — colonna «Attivo alle» di §1septies, in ora
#   italiana: lo screenshot del conto o la parola del CEO — separa il prima dal dopo, e il dopo si legge dalle barre a
#   5 minuti delle ultime cinque sedute (brief.barre_5min). Prima della verifica nessuna esecuzione e' possibile: il
#   conto diceva «attivo». L'ora d'inserimento, se nota, vale lo stesso: e' un momento in cui l'ordine non era eseguito.
# ⚠ Le barre a 5 minuti possono non vedere una stampa isolata: misurato il 15/10 sulle sedute concluse di ORCL, OKLO e
#   SMCI, il loro minimo si scosta da quello dello storico giornaliero al massimo dello 0,064%. A meno di
#   MARGINE_5MIN dal limite il calcolo non decide: convenzione dichiarata (v240).
MARGINE_5MIN = 0.1      # %


def ora_attivo(testo, giorno):
    """v491 — la colonna «Attivo alle» di §1septies: l'ultimo momento, in ORA ITALIANA, in cui l'ordine risultava
    attivo e non eseguito. 'HH:MM' vale per il giorno d'inserimento, 'AAAA-MM-GG HH:MM' per un giorno esplicito.
    L'ora italiana viene dal fuso, mai da uno scarto a mano (v470). None se manca o non si legge: la resa lo dice."""
    import brief
    m = re.match(r"\s*(?:(\d{4}-\d{2}-\d{2})\s+)?(\d{1,2})[:.](\d{2})\s*$", str(testo or ""))
    if not m:
        return None
    g = m.group(1) or str(giorno or "")[:10]
    h, mi = int(m.group(2)), int(m.group(3))
    if not re.match(r"\d{4}-\d{2}-\d{2}$", g) or h > 23 or mi > 59:
        return None
    d = datetime.fromisoformat(g)
    return datetime(d.year, d.month, d.day, h, mi, tzinfo=brief.ROMA)


def dopo_verifica(o, b5):
    """v491 — il prezzo DOPO l'ultima verifica in cui l'ordine risultava attivo e non eseguito, dalle barre a 5 minuti
    (brief.barre_5min) della seduta di quella verifica. Un acquisto si esegue se il prezzo scende al limite, una
    vendita se sale. toccato: True (dopo la verifica il limite e' stato raggiunto: puo' essere eseguito) · False (no)
    · None col motivo — «cavallo»: raggiunto solo dentro la barra che contiene l'ora della verifica, prima o dopo non
    si distingue · «soffio»: a meno di MARGINE_5MIN dal limite · «in arrivo»: le barre non arrivano ancora alla
    campana. letto False con la ragione quando non si puo' dire. b5: la lista delle barre, o il testo di un errore."""
    import brief
    q = o.get("attivo_alle")
    if q is None:
        t = (o.get("attivo_alle_testo") or "").strip()
        return {"letto": False, "perche": (f"«Attivo alle» «{t}» non si legge (si scrive HH:MM, in ora italiana)" if t else
                                           "l'ora dell'ultima verifica non è annotata in §1septies (colonna «Attivo alle»)")}
    if isinstance(b5, str):
        return {"letto": False, "perche": b5}
    ny = q.astimezone(brief.NEW_YORK)
    giorno = ny.date()
    del_giorno = [b for b in (b5 or []) if b["dt"].date() == giorno]
    if not del_giorno:
        return {"letto": False, "perche": f"la seduta del {giorno:%d/%m} non è nelle barre a 5 minuti della fonte, che "
                                          "coprono le ultime cinque sedute"}
    inizio = ny.replace(second=0, microsecond=0)
    fine = inizio + timedelta(minutes=1)            # l'ora annotata vale per tutto il suo minuto
    dopo = [b for b in del_giorno if b["dt"] >= fine]
    cavallo = [b for b in del_giorno if b["dt"] < fine and b["dt"] + timedelta(minutes=5) > inizio]
    vendita = o.get("verso") == "vendita"
    k, est = ("h", max) if vendita else ("l", min)
    e_dopo = est(b[k] for b in dopo) if dopo else None
    e_cav = est(b[k] for b in cavallo) if cavallo else None
    ultima = del_giorno[-1]["dt"] + timedelta(minutes=5)
    r = {"letto": True, "quando": q, "estremo": e_dopo, "cavallo": e_cav, "nome": "massimo" if vendita else "minimo",
         "motivo": None, "fino": ultima}
    lim = o.get("limite")
    if not lim:
        return {**r, "toccato": None, "motivo": "senza limite"}
    tocca = (lambda v: v >= lim) if vendita else (lambda v: v <= lim)
    if e_dopo is not None and tocca(e_dopo):
        return {**r, "toccato": True}
    if e_cav is not None and tocca(e_cav):
        return {**r, "toccato": None, "motivo": "cavallo"}
    if any(v is not None and abs(v / lim - 1) * 100 < MARGINE_5MIN for v in (e_dopo, e_cav)):
        return {**r, "toccato": None, "motivo": "soffio"}
    campana = datetime(giorno.year, giorno.month, giorno.day, 16, 0, tzinfo=brief.NEW_YORK)
    if ultima < campana and fine < campana:
        return {**r, "toccato": None, "motivo": "in arrivo"}
    return {**r, "toccato": False}


def testo_verifica(o, ver, estremo, chiuso):
    """v491 — la frase sul PRIMA e sul DOPO l'ultima verifica (dopo_verifica), per un ordine il cui limite e' stato
    raggiunto nella seduta. Prima della verifica nessuna esecuzione e' possibile: il conto diceva «attivo»."""
    import brief
    hm = f"{ver['quando']:%H:%M}"
    nome, e, c, t = ver["nome"], ver.get("estremo"), ver.get("cavallo"), ver.get("toccato")
    pre = f"il {nome} {'della seduta' if chiuso else 'di oggi'} ({_it(estremo)}) ha raggiunto il limite"
    if t is True:
        return (f"⚠ {pre}, e anche DOPO le {hm} italiane, quando l'ordine risultava ancora attivo e non eseguito ({nome} "
                f"dopo: {_it(e)}): può essere {'stato ' if chiuso else ''}ESEGUITO — lo sa il conto, e se lo è si aggiorna "
                "il libro (§1)")
    if t is False or ver.get("motivo") == "in arrivo":
        dopo = (f"dopo, il {nome} è stato {_it(e)} ({_sg((e / o['limite'] - 1) * 100)}% dal limite)" if e is not None
                else "dopo, nessuna barra della seduta")
        if t is False:
            coda = (" → SCADUTO senza esecuzione, salvo un ordine valido anche fuori dalla seduta regolare" if chiuso
                    else " → non eseguito")
        else:
            fino = f", fino alle {ver['fino'].astimezone(brief.ROMA):%H:%M}"
            coda = fino + (" → il resto della seduta non è nelle barre: eseguito o scaduto lo sa il conto" if chiuso
                           else " → finora non eseguito")
        return f"{pre}, ma prima delle {hm} italiane, quando l'ordine risultava ancora attivo e non eseguito: {dopo}{coda}"
    if ver.get("motivo") == "cavallo":
        return (f"⚠ {pre}, e dopo le {hm} solo dentro la barra di 5 minuti che contiene l'ora della verifica ({nome} "
                f"{_it(c)}): prima o dopo non si distingue — lo sa il conto")
    if ver.get("motivo") == "soffio":
        v = e if e is not None else c
        return (f"⚠ {pre}; dopo le {hm} il {nome} è stato {_it(v)}, a meno {art('del', _it(MARGINE_5MIN, 1) + '%')} dal limite: le "
                "barre a 5 minuti possono non vedere una stampa isolata — lo sa il conto")
    return f"⚠ {pre}: dopo le {hm} non si decide ({ver.get('motivo') or 'n.d.'})"


def testo_attivo_alle(x):
    """v491 — l'ultima verifica nella testa dell'ordine, se annotata."""
    q = x.get("attivo_alle")
    if q is None:
        return ""
    return (f", attivo e non eseguito alle {q:%H:%M} italiane" if q.strftime("%Y-%m-%d") == str(x.get("inserito"))[:10]
            else f", attivo e non eseguito il {q:%d/%m} alle {q:%H:%M} italiane")


def chiusura_seduta(giorno):
    """La campana delle 16:00 di New York del `giorno` (ISO) in ora italiana: 22:00 di solito, 21:00 nelle
    settimane in cui le due ore legali non coincidono — dal fuso, mai uno scarto a mano (v470). None se il giorno
    non si legge."""
    import brief
    if not re.match(r"\d{4}-\d{2}-\d{2}$", str(giorno or "")[:10]) or len(str(giorno)) < 10:
        return None
    g = datetime.fromisoformat(str(giorno)[:10])
    return datetime(g.year, g.month, g.day, 16, 0, tzinfo=brief.NEW_YORK).astimezone(brief.ROMA)


def seduta_finita(giorno, adesso=None):
    """Vero se la seduta regolare del `giorno` (ISO) e' chiusa: un giorno gia' passato a New York, o lo stesso
    giorno dopo la campana (brief.dopo_la_campana, v485). None se il giorno non si legge: non si decide."""
    import brief
    if chiusura_seduta(giorno) is None:
        return None
    ny = (adesso or datetime.now(brief.NEW_YORK)).astimezone(brief.NEW_YORK)
    g = str(giorno)[:10]
    return g < ny.date().isoformat() or brief.dopo_la_campana(g, ny)


def leggi_ordini(testo=None):
    """La tabella ORDINI APERTI di LIBRO.md (§1septies): ordini con limite inseriti dal CEO e non ancora
    eseguiti. None = sezione ASSENTE, che si legge diverso da 'nessun ordine' (v389, v406). Si legge solo
    dentro il proprio titolo (v454)."""
    if testo is None:
        testo = testo_libro()
    out, sez, trovata = [], False, False
    for riga in testo.splitlines():
        if riga.startswith("## "):
            sez = "ORDINI APERTI" in riga.upper()
            trovata = trovata or sez
            continue
        if not sez or not riga.startswith("|"):
            continue
        celle = [x.strip() for x in riga.strip().strip("|").split("|")]
        if len(celle) < 6 or celle[0] in ("Nome", "") or set(celle[0]) <= set("-: "):
            continue
        tk, verso, q, lim, ins, stato = celle[:6]
        val = celle[6] if len(celle) > 6 else ""        # v490 — la validita' sta IN CODA: le prime sei non si spostano
        att = celle[7] if len(celle) > 7 else ""        # v491 — l'ultima verifica, IN CODA come la validita'
        out.append({"tk": tk.upper(), "verso_testo": verso, "qta": _num_it(q), "limite": _num_it(lim),
                    "verso": next((v for v, parole in VERSI.items() if verso.lower().startswith(parole)), None),
                    "inserito": ins, "stato": stato, "attivo": stato.lower().startswith(("attivo", "aperto")),
                    "validita": validita_ordine(val), "validita_testo": val,
                    "attivo_alle": ora_attivo(att, ins), "attivo_alle_testo": att})
    return out if trovata else None


def valuta_ordini(ordini, barre, tec, lunghe, calendario, righe, sem, rlibro, rqqq, valore_libro, fx, adesso=None,
                  cassa_eur=None, intraday=None, storia=None):
    """Per ogni ordine d'ACQUISTO attivo: la distanza dal prezzo; se il minimo della seduta di OGGI ha toccato il
    limite (l'ordine può essere già eseguito: si verifica sul conto); STORNO o DISCESA dalla tendenza della tenuta
    (§1sexies) e se alzare il limite è coerente con la regola dei minimi (§1bis); il pavimento SOTTO IL LIMITE con
    lo stop e il rischio fino allo stop — col limite e col prezzo di adesso, perché alzare il limite allunga la
    distanza dallo stop —; dove sta il limite rispetto al pavimento più vicino al prezzo; la tenuta se fosse in
    portafoglio; la correlazione col libro; i conti dentro la vita dell'ordine; il volume della seduta; e
    l'effetto dell'INSIEME degli ordini sul libro. None = sezione assente (v406)."""
    if ordini is None:
        return None
    import brief, rotazione
    ny = (adesso or datetime.now(brief.NEW_YORK)).astimezone(brief.NEW_YORK)
    prime = {}
    for e in (calendario or {}).get("attesi") or []:
        prime.setdefault(e["tk"], e)                       # gli attesi arrivano gia' in ordine di data
    out, spese, rend, chiusi = [], {}, {}, []
    # v491 — le barre a 5 minuti si chiedono SOLO quando servono — un limite raggiunto nella seduta e un'ultima
    #   verifica annotata —, e una volta per nome
    cache5 = {}

    def _b5(tk):
        if intraday is None:
            return "barre a 5 minuti non richieste a questo calcolo"
        if tk not in cache5:
            try:
                cache5[tk] = intraday(tk)
            except Exception as e:
                cache5[tk] = f"barre a 5 minuti NON lette ({str(e)[:90]})"
        return cache5[tk]

    def _verifica(o, giorno):
        q = o.get("attivo_alle")
        if q is not None and q.astimezone(brief.NEW_YORK).date().isoformat() != giorno:
            return {"letto": False, "perche": f"l'ultima verifica annotata ({q:%d/%m %H:%M}) non è della seduta del {giorno}"}
        return dopo_verifica(o, None if q is None else _b5(o["tk"]))
    for o in ordini:
        if not o["attivo"]:
            continue
        if o.get("validita") == "giornaliero" and seduta_finita(o["inserito"], ny):
            # v490 — la sua seduta e' chiusa: ESEGUITO o SCADUTO, non piu' attivo. Il minimo (o il massimo, per una
            #   vendita) di QUELLA seduta dice se il limite e' stato raggiunto: un acquisto con limite non si esegue
            #   sopra il limite. Dalla barra della seduta; la sera stessa, se la barra non c'e', dalla quota
            g, t = str(o["inserito"])[:10], tec.get(o["tk"]) or {}
            bar = next((x for x in (barre.get(o["tk"]) or []) if str(x.get("t"))[:10] == g), None)
            lo, hi = (bar or {}).get("l"), (bar or {}).get("h")
            if bar is None and t.get("seduta_quota") == g:
                lo, hi = t.get("minimo_oggi"), t.get("massimo_oggi")
            lim = o.get("limite")
            toccato = (None if not lim else lo <= lim if (o["verso"] == "acquisto" and lo is not None)
                       else hi >= lim if (o["verso"] == "vendita" and hi is not None) else None)
            chiusi.append({**o, "minimo_seduta": lo, "massimo_seduta": hi, "toccato": toccato,
                           "verifica": _verifica(o, g) if toccato is True else None})
            continue
        t, b = tec.get(o["tk"]) or {}, barre.get(o["tk"]) or []
        px, lim, q, atr = t.get("px"), o["limite"], o["qta"], t.get("atr")
        r = {**o, "px": px, "var_pct": t.get("var_pct"), "seduta_quota": t.get("seduta_quota"),
             "minimo_oggi": t.get("minimo_oggi"), "quota_ora": t.get("quota_ora"),
             "scade": chiusura_seduta(o["inserito"]) if o.get("validita") == "giornaliero" else None}
        if o["verso"] != "acquisto":
            out.append({**r, "errore": f"verso «{o['verso_testo']}»: il blocco valuta gli ordini d'acquisto"})
            continue
        if not (px and lim and q and atr):
            out.append({**r, "errore": "prezzo, limite, quantità o ATR mancanti: ordine non valutabile"})
            continue
        tend = tendenza(b, adesso)
        natura = NATURA.get(tend["stato"], "NON MISURABILE")
        bl = lunghe.get(o["tk"])
        vei = (storia or {}).get(o["tk"])          # v492 — la storia della quotazione: None = non chiesta
        pv_px = rotazione.pavimenti(bl, px, atr, adesso, veicolo=vei)
        # i pavimenti SOTTO IL LIMITE: quello piu' vicino regge l'ordine, e il suo stop e' lo stop dell'ordine.
        #   Il ritocco minimo fa entrare anche un minimo che coincide col limite (un ordine SUL pavimento)
        pv_lim = rotazione.pavimenti(bl, lim * (1 + 1e-9), atr, adesso, veicolo=vei)
        primo = ((pv_px or {}).get("minimi") or [None])[0]
        # ⚠ v492 — il pavimento dell'ordine si legge fra le zone COSTRUITE SUL PREZZO, le stesse della watchlist: la
        #   prima che arriva sotto il limite (quella che lo contiene, o la prima tutta sotto). Ricalcolarle sul limite
        #   cambia il raggruppamento: il 16/10 su SMCI, limite 31,00 dentro 29,90–31,03, il minimo a 31,03 usciva e la
        #   zona ripartiva da 29,90 inghiottendo meta' della 28,64–29,68 — stop 26,34 nell'ordine e 27,46 nella
        #   watchlist, due stop per lo stesso pavimento (v161). Sul limite si ricalcola solo se e' sotto tutte le zone
        sotto = next((z for z in ((pv_px or {}).get("minimi") or []) if z["fondo"] <= lim), None)
        if sotto is None:
            sotto = ((pv_lim or {}).get("minimi") or [None])[0]
        stop = sotto["stop"] if sotto else None
        posizione = (None if primo is None else "sopra" if lim > primo["alto"] else
                     "sul" if lim >= primo["fondo"] else "sotto")
        vp = t.get("var_pct")
        alzare = ("non misurabile" if natura == "NON MISURABILE" else "discesa" if natura == "DISCESA"
                  else "coerente" if (vp is not None and vp < 0) else "risalita")
        rt = rotazione.rendimenti_per_data(b)
        sc = prime.get(o["tk"])
        oggi = ny.date().isoformat()
        tocc = t.get("seduta_quota") == oggi and t.get("minimo_oggi") is not None and t["minimo_oggi"] <= lim
        out.append({**r, "distanza_pct": (lim / px - 1) * 100, "sopra_prezzo": lim >= px,
                    "toccato_oggi": tocc, "verifica": _verifica(o, oggi) if tocc else None,
                    "tendenza": tend, "natura": natura, "alzare": alzare, "media_sopra": rotazione.prima_media_sopra(t),
                    "pavimenti_letti": pv_px is not None, "pavimento_vicino": primo, "pavimento_sotto": sotto,
                    "posizione": posizione, "stop": stop,
                    "rischio": q * (lim - stop) if (stop is not None and stop < lim) else None,
                    "rischio_pct": (stop / lim - 1) * 100 if (stop is not None and stop < lim) else None,
                    "rischio_mercato": q * (px - stop) if (stop is not None and stop < px) else None,
                    "rischio_mercato_pct": (stop / px - 1) * 100 if (stop is not None and stop < px) else None,
                    "tenuta": valuta_tenuta(b, (righe or {}).get(o["tk"]), sem, adesso),
                    "corr_libro": rotazione.correlazione(rt, rlibro or {}),
                    "conti": sc, "conti_vicini": bool(sc and sc.get("giorni") is not None
                                                     and sc["giorni"] <= rotazione.TRIMESTRALE_VICINA),
                    "volume": rotazione.volume_seduta(t, b, adesso),
                    # v492 — la lettura a 5 anni: un ordine e' un ingresso
                    "cinque_anni": rotazione.lettura_5anni(bl, px, adesso, veicolo=vei), "veicolo": vei,
                    # v494 — e la struttura delle oscillazioni, sulla stessa serie
                    "struttura": rotazione.struttura(bl, px, atr, adesso, veicolo=vei)})
        spese[o["tk"]] = spese.get(o["tk"], 0) + q * lim
        rend[o["tk"]] = rt
    insieme, tot = None, sum(spese.values())
    if tot:
        comuni = set.intersection(*[set(v) for v in rend.values()])
        serie = {d: sum(spese[k] * rend[k][d] for k in spese) / tot for d in comuni}
        valutati = [x for x in out if not x.get("errore")]
        rv = [x["rischio"] for x in valutati if x.get("rischio") is not None]
        # v490 — la liquidita' che gli ordini ATTIVI tengono bloccata sul conto: ogni acquisto con limite, anche
        #   quello non valutabile qui (il broker lo blocca lo stesso). LIBRO.md §1 dichiara la liquidita' IN TUTTO,
        #   bloccata compresa: un ordine non eseguito non ha speso niente. La libera e' la differenza
        imp = sum(x["qta"] * x["limite"] for x in out if x.get("verso") == "acquisto" and x.get("qta") and x.get("limite"))
        insieme = {"spesa": tot, "nomi": len(spese), "fx": fx, "rischio": sum(rv) if rv else None,
                   "rischio_completo": len(rv) == len(valutati),
                   "conseguenze": rotazione.conseguenze(serie, rlibro or {}, rqqq or {}, valore_libro, tot),
                   "impegnata_usd": imp, "impegnata_eur": imp / fx if fx else None, "cassa_eur": cassa_eur,
                   "libera_eur": (cassa_eur - imp / fx) if (fx and cassa_eur is not None) else None}
    return {"righe": out, "insieme": insieme, "inattivi": [o for o in ordini if not o["attivo"]], "chiusi": chiusi}


def righe_ordini(oo, finestra=45):
    import rotazione
    if oo is None:
        return ["ORDINI APERTI: sezione NON trovata in LIBRO.md — non vuol dire 'nessun ordine aperto'"]
    L = []
    if not oo["righe"]:
        L.append("ORDINI APERTI: nessuno attivo in LIBRO.md §1septies")
    else:
        L.append("ORDINI APERTI (LIBRO.md §1septies, inseriti dal CEO e non ancora eseguiti) · regola (§1bis, 15/10/2026): "
                 "STORNO = tendenza non rotta: alzare il limite è coerente se nella seduta il titolo scende — si compra "
                 "lo storno, non la risalita · DISCESA = tendenza rotta: lo sconto è il rischio e il limite resta sul "
                 "pavimento · lo stop resta quello del pavimento sotto il limite: alzare il limite allunga la distanza "
                 "dallo stop, e il rischio in più si scrive in dollari · struttura delle oscillazioni: convenzioni nel "
                 "blocco BILANCIO EVIDENZA POSIZIONI")
    for x in oo["righe"]:
        testa = (f"  {x['tk']} {x['verso_testo']} {_it(x['qta'], 0)} a {_it(x['limite'])} (inserito {x['inserito']}"
                 + testo_attivo_alle(x) + ")" + testo_validita(x))
        if x.get("errore"):
            L.append(testa + f" · {x['errore']}")
            continue
        vp = x.get("var_pct")
        L.append(testa + f" · ora {_it(x['px'])}"
                 + (f" ({_sg(vp)}% nella seduta del {x['seduta_quota']})" if vp is not None else "")
                 + (" · ⚠ il limite sta SOPRA il prezzo: si esegue subito" if x["sopra_prezzo"] else
                    f" · il limite è {art('il', _it(-x['distanza_pct'], 1) + '%')} sotto il prezzo"))
        if x["toccato_oggi"]:
            ver = x.get("verifica") or {}
            if ver.get("letto"):
                L.append("      " + testo_verifica(x, ver, x["minimo_oggi"], chiuso=False))
            else:
                L.append(f"      ⚠ il minimo di oggi ({_it(x['minimo_oggi'])}) ha toccato il limite: se l'ordine era già "
                         "attivo in quel momento può essere ESEGUITO — si verifica sul conto, e se lo è si aggiorna il libro "
                         "(§1)" + (f" · {ver['perche']}" if ver.get("perche") else ""))
        td, ms = x["tendenza"], x.get("media_sopra")
        if x["natura"] == "NON MISURABILE":
            nat = f"tendenza NON MISURABILE ({td.get('perche')}): la regola storno/discesa non si applica, e lo si dice"
        else:
            nat = (f"{x['natura']} — tendenza {td['stato']}: chiusura {_sg(td['d50_atr'])} ATR dalla media 50, "
                   f"{_sg(td['d200_atr'])} dalla 200" + (", media 50 sotto la 200" if td["incrocio"] else ""))
        alz = {"coerente": "alzare il limite è COERENTE con la regola: è uno storno e nella seduta il titolo scende",
               "risalita": "alzare il limite NON è coerente adesso: è uno storno, ma nella seduta il titolo sale — sarebbe "
                           "comprare la risalita",
               "discesa": "alzare il limite NON è coerente: lo sconto è il rischio, il limite resta sul pavimento"
                          + (f"; la discesa smette di scendere con una chiusura sopra la {ms[0]} ({_it(ms[1])}), che non è "
                             "ancora un ingresso" if ms else ""),
               "non misurabile": "alzare il limite: non valutabile con la regola"}[x["alzare"]]
        L.append(f"      {nat} · {alz}")
        pv = x["pavimento_vicino"]
        if not x["pavimenti_letti"]:
            pav = "pavimenti: storico NON letto — non vuol dire 'nessun pavimento'"
        elif pv is None:
            pav = "pavimenti: nessun minimo di oscillazione sotto il prezzo nei due anni — lo stop non ha dove appoggiarsi"
        else:
            rif = (f"{_it(pv['fondo'])}–{_it(pv['alto'])}" if pv["fondo"] != pv["alto"] else _it(pv["alto"])) + \
                  f", {_conta(len(pv['tocchi']), 'tocco', 'tocchi')}"
            pav = {"sopra": f"il limite sta SOPRA il pavimento più vicino ({rif}): si esegue prima di arrivarci, non è un "
                            "ingresso sui minimi",
                   "sul": f"il limite sta SUL pavimento più vicino ({rif})",
                   "sotto": f"il limite sta SOTTO il pavimento più vicino ({rif}): si esegue solo se quel pavimento cede"
                   }[x["posizione"]]
        if x["rischio"] is not None:
            pav += (f" · stop del pavimento sotto il limite {_it(x['stop'])} (chiusura sotto) → fino allo stop "
                    f"{_it(x['rischio'], 0)} $ ({_sg(x['rischio_pct'])}%)")
            if x["rischio_mercato"] is not None and not x["sopra_prezzo"]:
                pav += (f"; col limite alzato al prezzo di adesso {_it(x['rischio_mercato'], 0)} $ "
                        f"({_sg(x['rischio_mercato_pct'])}%)")
        elif x["pavimenti_letti"] and pv is not None:
            pav += " · nessun pavimento sotto il limite: stop n.d."
        L.append("      " + pav)
        if "struttura" in x:          # v494 — un ordine e' un ingresso: la struttura delle oscillazioni lo accompagna
            L.extend(f"      {r}" for r in rotazione.righe_struttura(x["struttura"]))
        if "vwap" in x:               # v500 — il VWAP dall'ultima trimestrale accanto al pavimento dell'ordine
            L.append("      " + rotazione.riga_vwap(x["vwap"]))
        c, sc = x["corr_libro"], x["conti"]
        parti = [f"tenuta se fosse in portafoglio: {etichetta_esito(x['tenuta'])}",
                 "correlazione col libro n.d." if c is None else
                 f"correlazione col libro {_sg(c, 2)}" + (" (stessa scommessa)" if c >= rotazione.SOGLIA_CORR else " (diversifica)"),
                 (f"conti {sc['data']} ({sc['giorni']} g, {sc.get('fonte') or 'calendario Nasdaq'})" if sc else
                  f"conti: nessuna data dichiarata nei {finestra} giorni (non 'nessuna uscita')")]
        L.append("      " + " · ".join(parti))
        if x["conti_vicini"]:
            L.append(f"      ⚠ conti entro {rotazione.TRIMESTRALE_VICINA} giorni: un ordine lasciato attivo durante i conti può "
                     "eseguirsi all'apertura dopo, anche sotto il pavimento — si decide prima se tenerlo aperto")
        vs = rotazione.testo_volume_seduta(x["volume"])
        if vs:
            L.append(f"      volumi: {vs}")
        if "cinque_anni" in x:        # v492 — la lettura a 5 anni di ogni ordine
            L.extend(f"      {r}" for r in rotazione.righe_5anni(x["cinque_anni"], x.get("veicolo")))
    ins = oo.get("insieme")
    if ins:
        c = ins["conseguenze"]
        s = (f"  INSIEME, se eseguiti tutti ai limiti: {_it(ins['spesa'], 0)} $ su {_conta(ins['nomi'], 'nome', 'nomi')}"
             + (" · conseguenze sul libro n.d." if c is None else
                f" · {_it(c['peso'] * 100, 1)}% dell'azionario dopo · volatilità del libro {_sg(c['dvol'], 2)} punti, "
                f"beta su QQQ {_sg(c['dbeta'], 3)} ({c['sedute']} sedute)"))
        if ins["rischio"] is not None:
            s += (f" · fino agli stop {_it(ins['rischio'], 0)} $"
                  + (f" ≈ {_it(ins['rischio'] / ins['fx'], 0)} €" if ins.get("fx") else "")
                  + ("" if ins["rischio_completo"] else " (parziale: uno o più ordini senza stop)"))
        L.append(s)
        if ins.get("impegnata_eur") is not None:
            L.append(f"  liquidità bloccata dagli ordini attivi ≈ {_it(ins['impegnata_eur'], 0)} € ({_it(ins['impegnata_usd'], 0)} $ "
                     "ai limiti, al cambio di oggi)"
                     + (f" · libera ≈ {_it(ins['libera_eur'], 0)} € sui {_it(ins['cassa_eur'], 0)} € di LIBRO.md §1, che "
                        "dichiara la liquidità in tutto, bloccata compresa" if ins.get("libera_eur") is not None else
                        " · la liquidità di LIBRO.md §1 non si legge: la libera non si calcola"))
    if oo.get("chiusi"):
        L.append("  ordini GIORNALIERI di sedute già chiuse: ESEGUITI o SCADUTI — lo sa il conto, non questo calcolo; si "
                 "verifica e si aggiorna il libro (§1 se eseguito, §1septies in ogni caso)")
        for o in oo["chiusi"]:
            q = f"    {o['tk']} {o['verso_testo']} {_it(o['qta'], 0)} a {_it(o['limite'])} (seduta del {o['inserito']})"
            vendita = o.get("verso") == "vendita"
            estremo, nome = (o.get("massimo_seduta"), "massimo") if vendita else (o.get("minimo_seduta"), "minimo")
            ver = o.get("verifica") or {}
            if o.get("toccato") is True and ver.get("letto"):
                q += " · " + testo_verifica(o, ver, estremo, chiuso=True)
            elif o.get("toccato") is True:
                q += (f" · il {nome} della seduta ({_it(estremo)}) ha raggiunto il limite: può essere stato ESEGUITO, "
                      "se l'ordine era già sul conto in quel momento" + (f" · {ver['perche']}" if ver.get("perche") else ""))
            elif o.get("toccato") is False:
                q += (f" · il {nome} della seduta ({_it(estremo)}) non ha raggiunto il limite: SCADUTO senza esecuzione, "
                      "salvo un ordine valido anche fuori dalla seduta regolare")
            else:
                q += f" · {nome} della seduta n.d.: eseguito o scaduto non si ricava dai prezzi"
            L.append(q)
    if oo.get("inattivi"):
        L.append("  in tabella ma non attivi (si tolgono quando eseguiti o revocati, §1septies): "
                 + ", ".join(f"{o['tk']} ({o['stato']})" for o in oo["inattivi"]))
    return L


def testo_validita(x):
    """v490 — la validita' dell'ordine nella sua testa: la scadenza in ora italiana se giornaliero; dichiarato se
    manca, invece di indovinarla."""
    v = x.get("validita")
    if v == "giornaliero":
        sc = x.get("scade")
        return (f" · giornaliero: scade alla campana delle {sc:%H:%M} italiane del {sc:%d/%m}, se non eseguito" if sc else
                " · giornaliero, ma la data d'inserimento non si legge: la scadenza non si calcola")
    if v == "fino a revoca":
        return " · fino a revoca"
    if v is None:
        return " · validità non dichiarata in §1septies (giornaliero o fino a revoca?)"
    return f" · validità «{x.get('validita_testo')}» non riconosciuta: vale quella del broker"



# ════════════════════════════════════════════════════════════════ v481-v482 — BILANCIO EVIDENZA POSIZIONI
# v481 — decisione del CEO del 14/10/2026 (LIBRO.md §1sexies): si lascia correre, si vende per EVIDENZA.
# v482 — lo stesso giorno, dopo il primo giro: "bisogna valutare l'insieme dei fattori macro news
#   bilanci etc e non solo analisi tecnica … se si ha la possibilita' che esploda a rialzo per x
#   fattori allora valutalo". Il v481 cercava solo prove CONTRO: una tendenza rotta piu' una conferma
#   bastavano, e la crescita del bilancio non poteva opporsi. Ora e' un BILANCIO DELL'EVIDENZA: ogni
#   misura sta CONTRO la tenuta, A FAVORE o in mezzo, con la stessa soglia nei due versi, e quando il
#   prezzo e la crescita dicono cose opposte l'esito e' CONFLITTO — decidono le notizie e il giudizio,
#   non lo script. Nessun punteggio (v200): conta QUALI prove ci sono, non quante. Le soglie sono
#   convenzioni (v240): stanno qui perche' il codice le confronta, e un gate le rilegge dal libro
#   (v474). Notizie e consenso degli analisti restano FUORI dal bilancio — le prime non si calcolano,
#   il secondo e' un'opinione — e si riportano accanto, dichiarati per cio' che sono.
MEDIA_LUNGA, MEDIA_BREVE = 200, 50
SOGLIA_EPS_90 = 5.0          # stima dell'EPS a 90 giorni mossa di oltre il 5% del proprio valore, nei due versi
SOGLIA_RICAVI = 25.0         # ricavi del trimestre sull'anno prima: da +25% sono una prova di CRESCITA
AUTONOMIA_CORTA, AUTONOMIA_SOLIDA = 12, 24     # mesi: sotto 12 il bilancio e' corto, da 24 e' solido
# v498 — il CDS del nome oltre l'indice CDX della stessa cedola, in un mese, nei due versi. Dalla v501 la soglia vive in
#   scripts/credito.py, che la usa anche per l'ALLARGAMENTO del monitor del credito: una soglia, un posto (v161)
from credito import SOGLIA_MESE as SOGLIA_CDS  # noqa: E402
CONFLITTO = "CONFLITTO — DA VALUTARE"
ESITI = ("EVIDENZA CONTRARIA FORTE", CONFLITTO, "IN OSSERVAZIONE", "NON MISURABILE", "EVIDENZA NON CONTRARIA")  # urgenza
PROVE = ("tendenza", "stime", "revisioni", "ricavi", "bilancio", "macro", "cds")
CRESCITA = ("stime", "revisioni", "ricavi")    # le sole prove a favore che possono opporsi a una tendenza rotta
VERSI_POSSIBILI = {**{p: ("contro", "neutro", "favore") for p in PROVE}, "macro": ("contro", "neutro")}


def tendenza(barre, adesso=None):
    """La tendenza del nome sulle chiusure CONCLUSE (v471). ROTTA: chiusura sotto la media a 200 E
    media a 50 sotto la 200. IN CORREZIONE: chiusura sotto una delle due medie senza la rottura —
    non e' un segnale di vendita. Sotto 200 sedute concluse e' NON MISURABILE, mai 'intatta' (v406)."""
    import brief
    b = concluse(barre or [], adesso)
    if len(b) < MEDIA_LUNGA:
        return {"stato": "non misurabile", "sedute": len(b),
                "perche": f"{len(b)} sedute concluse, la media a {MEDIA_LUNGA} ne chiede {MEDIA_LUNGA}"}
    c, m50, m200, atr = b[-1]["c"], brief.sma(b, MEDIA_BREVE), brief.sma(b, MEDIA_LUNGA), brief.atr_wilder(b)
    stato = "rotta" if (c < m200 and m50 < m200) else ("in correzione" if (c < m50 or c < m200) else "intatta")
    return {"stato": stato, "seduta": b[-1]["t"], "chiusura": c, "sma50": m50, "sma200": m200,
            "incrocio": m50 < m200, "d50_atr": (c - m50) / atr if atr else None,
            "d200_atr": (c - m200) / atr if atr else None}


def prove_fondamentali(riga):
    """Tre prove dalla pipeline, ciascuna nei DUE versi con la stessa soglia (LIBRO.md §1sexies):
    le STIME (EPS a 90 giorni; il verso dalla DIFFERENZA, v400: su una perdita, la perdita che si
    allarga e' contro), le REVISIONI a 30 giorni (piu' tagli che rialzi contro, piu' rialzi a favore:
    la convenzione del semaforo, una sola, v161) e i RICAVI dell'ultimo trimestre sullo stesso
    trimestre dell'anno prima, trovato per DATA dalla funzione delle schede (v161, v207).
    Senza dato il verso e' None, mai 'neutro' (v406)."""
    import schede_progetto
    a = (riga or {}).get("analisti") or {}
    su, giu = a.get("su_30g"), a.get("giu_30g")
    ora, prima = a.get("eps_ora"), a.get("eps_90g_fa")
    var = (ora - prima) / abs(prima) * 100 if (ora is not None and prima is not None and abs(prima) > 1e-9) else None
    q = schede_progetto.ultimo_trimestre(riga or {}) or {}
    yoy = q.get("yoy")
    due = lambda x, giu_, su_: None if x is None else "contro" if giu_ else "favore" if su_ else "neutro"
    return {"stime": {"verso": due(var, var is not None and var < -SOGLIA_EPS_90, var is not None and var > SOGLIA_EPS_90),
                      "ora": ora, "prima": prima, "var": var},
            "revisioni": {"verso": None if su is None or giu is None else due(0, giu > su, su > giu), "su": su, "giu": giu},
            "ricavi": {"verso": due(yoy, yoy is not None and yoy < 0, yoy is not None and yoy >= SOGLIA_RICAVI),
                       "yoy": yoy, "trim": q.get("trim"),
                       # v500 — la tabella puo' essere ferma a un trimestre gia' superato da un deposito: il verso
                       #   resta (e' il dato che c'e'), ma la resa lo dichiara
                       "ferma": schede_progetto.deposito_oltre_la_tabella(riga or {})}}


def prova_bilancio(riga):
    """L'autonomia della societa' (LIBRO.md §1sexies). Chi ha flusso di cassa libero positivo si
    autofinanzia: SOLIDO. Chi brucia cassa si misura sul denominatore che VINCOLA, il piu' corto fra
    perdita operativa, perdita piu' dividendi sulle privilegiate e investimenti — sui soli impianti
    quando gli investimenti sono acquisti di attivita' immateriali (v477). Sotto 12 mesi e' CORTO: la
    societa' dipende dal mercato dei capitali entro l'anno. Solo rapporti, mai importi (v404)."""
    import schede_progetto
    c = (riga or {}).get("combustione") or {}
    fcf, al = c.get("fcf_ttm"), c.get("cashflow_al")
    if fcf is None:
        return {"verso": None, "perche": "flusso di cassa libero n.d."}
    if fcf >= 0:
        return {"verso": "favore", "autofinanzia": True, "al": al}
    cand = []
    if c.get("mesi_operativi") is not None:
        cand.append((c["mesi_operativi"], "perdita operativa"))
    if c.get("mesi_obblighi") is not None:
        cand.append((c["mesi_obblighi"], "perdita operativa più dividendi sulle privilegiate"))
    if c.get("investimenti_immateriali_prevalenti"):
        if c.get("mesi_impianti") is not None:
            cand.append((c["mesi_impianti"], "investimenti nei soli impianti"))
    elif c.get("mesi_capex") is not None:
        cand.append((c["mesi_capex"], "investimenti"))
    if not cand:
        return {"verso": None, "perche": "brucia cassa, autonomia n.d.", "al": al}
    mesi, den = min(cand)
    _, nome, _ = schede_progetto.liquidita_societa(c)
    return {"verso": "contro" if mesi < AUTONOMIA_CORTA else "favore" if mesi >= AUTONOMIA_SOLIDA else "neutro",
            "autofinanzia": False, "mesi": mesi, "denominatore": den, "al": al,
            "numeratore": "cassa (soli contanti)" if nome == "cassa" else "liquidità",
            "ritmo_dividendi": schede_progetto.ritmo_dividendi(c) if "dividendi" in den else None}


def macro_nome(fcf, sem):
    """Il canale macro del nome (LIBRO.md §1sexies): semaforo del libro arancione o rosso, OPPURE il
    nome BRUCIA CASSA e la famiglia credito e' accesa — e' da li' che una stretta gli arriva (v404,
    v467). Solo il SEGNO del flusso: gli importi sono in valuta di bilancio (v404). Spenta solo se
    ogni via che potrebbe accenderla si misura; un semaforo MINIMO puo' ancora salire (v474). Non ha
    un verso a favore: un quadro calmo e' l'assenza di un rischio, non una prova di crescita."""
    sem = sem or {}
    colore = sem.get("colore")
    cred = ((sem.get("famiglie") or {}).get("credito") or {}).get("stato")
    brucia = None if fcf is None else fcf < 0
    if colore in ("arancione", "rosso"):
        return {"stato": "acceso", "perche": f"semaforo {colore}", "brucia": brucia}
    if brucia and cred == "acceso":
        return {"stato": "acceso", "perche": "brucia cassa e il credito è acceso", "brucia": True}
    ignote = []
    if colore is None or sem.get("minimo"):
        ignote.append("semaforo " + ("assente" if colore is None else "MINIMO"))
    if brucia is None and cred != "spento":
        ignote.append("flusso di cassa libero n.d.")
    elif brucia and cred != "spento":
        ignote.append("credito non misurato")
    if ignote:
        return {"stato": "non misurabile", "perche": ", ".join(ignote), "brucia": brucia}
    return {"stato": "spento", "perche": "brucia cassa, credito spento" if brucia else "si autofinanzia", "brucia": brucia}


NOTA_CDS_CANALE = ("CDS e bilancio sono lo stesso canale — il mercato dei capitali — visto da due lati: il CDS e' il "
                   "prezzo che il mercato da' al rischio che il bilancio misura")


def prova_cds(riga):
    """v498 — la prova del CDS (decisione del CEO del 17/10/2026, LIBRO.md §1sexies). La MISURA la fa la pipeline
    (update_data.finestra_cds: un mese di compensazione, al netto dell'indice CDX della stessa cedola, perche' se si
    allarga tutto il credito e' il semaforo a dirlo, B3); qui solo la soglia, la stessa nei due versi (v482). Il
    restringimento sta a favore ma NON e' crescita: non apre un conflitto.
    Tre casi senza verso, e non sono la stessa cosa (v406):
    - il nome non ha un CDS compensato a ICE: la prova NON SI APPLICA, e l'esito non diventa provvisorio — non
      e' un dato che manca, e' un mercato che non c'e';
    - lo storico raccolto non basta ancora: la prova NON E' ANCORA IN FUNZIONE (uno storico gratuito non esiste,
      lo raccoglie la pipeline dal 16/10/2026), e la riga della regola lo dice una volta per blocco;
    - il dato manca (snapshot senza CDS, nome non classificato o non quotato, finestra a cavallo di una rotazione
      della scadenza o di un cambio di serie dell'indice): l'esito diventa provvisorio, come per ogni prova."""
    if riga is None:
        return {"verso": None, "cds_stato": None, "perche": "nome non seguito dalla pipeline"}
    c = riga.get("cds")
    if not c:
        return {"verso": None, "cds_stato": None, "perche": "il run della pipeline non porta i CDS su questo nome"}
    st = c.get("stato")
    if st == "assente":
        return {"verso": None, "applicabile": False, "cds_stato": st, "perche": "nessun CDS compensato a ICE"}
    if st == "non classificato":
        return {"verso": None, "cds_stato": st, "perche": "nome non classificato in config/cds_entita.json"}
    if st != "quotato":
        return {"verso": None, "cds_stato": st, "perche": "abbinato a ICE ma non quotato nell'ultimo giorno raccolto"}
    f = c.get("finestra")
    if not f:
        return {"verso": None, "cds_stato": st,
                "perche": "la pipeline non ha pubblicato la misura di un mese (snapshot precedente alla v498)"}
    if f.get("stato") == "storico corto":
        # v508 — un giorno raccolto a meta' conta fra i giorni dello storico ma non per il nome: lo si dice
        _gn = f.get("giorni_nome")
        return {"verso": None, "applicabile": False, "in_attesa": True, "cds_stato": st, **f,
                "perche": f"storico raccolto di {f.get('giorni')} giorni su {f.get('servono')}"
                          + (f", il nome in {_gn}" if _gn is not None and _gn != f.get("giorni") else "")}
    if f.get("stato") != "misurato":
        return {"verso": None, "cds_stato": st, **f, "perche": f.get("perche") or f.get("stato")}
    e = f["eccesso_pct"]
    return {"verso": "contro" if e > SOGLIA_CDS else "favore" if e < -SOGLIA_CDS else "neutro",
            "cds_stato": st, "indicativo": bool(c.get("indicativo")), **f}


def riga_regola_cds(voci):
    """v498 — la prova del CDS una volta per blocco (v407): la regola con la sua soglia, chi ha un CDS compensato e chi
    no, e se la prova e' gia' in funzione. I giorni li conta la pipeline: nessuna data proiettata (v396).
    voci: [(ticker, prova_cds)]."""
    voci = [(tk, p or {}) for tk, p in voci]
    mappati = ("quotato", "non quotato oggi")
    con = sorted(tk for tk, p in voci if p.get("cds_stato") in mappati)
    senza = sorted(tk for tk, p in voci if p.get("cds_stato") == "assente")
    ignoti = sorted(tk for tk, p in voci if p.get("cds_stato") not in mappati + ("assente",))
    n = next((p.get("n") for _, p in voci if p.get("n")), None)
    s = (f"CDS (decisione del CEO del 17/10/2026): lo spread del nome che in {f'{n} giorni' if n else 'un mese'} di "
         f"compensazione cresce di oltre {art('il', _it(SOGLIA_CDS, 0) + '%')} PIU' dell'indice CDX della stessa cedola e' una prova "
         "CONTRO; che scende oltre la stessa soglia e' A FAVORE, ma non e' crescita e non apre un conflitto · conta la "
         "parte del nome: se si allarga tutto il credito lo dice il semaforo (famiglia credito)")
    s += f" · con un CDS compensato a ICE: {', '.join(con) if con else 'nessuno'}"
    if senza:
        s += f" · senza, e la prova non si applica: {', '.join(senza)}"
    if ignoti:
        s += f" · stato del CDS non noto: {', '.join(ignoti)}"
    attesa = next((p for _, p in voci if p.get("in_attesa")), None)
    if attesa:
        try:
            dal = datetime.fromisoformat(str(attesa.get("dal"))).strftime("%d/%m/%Y")
        except ValueError:
            dal = "n.d."
        s += (f" · NON ANCORA IN FUNZIONE: servono {attesa.get('servono')} giorni di compensazione raccolti, oggi "
              f"{attesa.get('giorni')} (dal {dal}) — uno storico gratuito non esiste, lo raccoglie la pipeline")
    return s


def regola_esito(versi):
    """L'esito da QUALI prove ci sono (LIBRO.md §1sexies), mai da quante (v200). versi: {prova: verso}.
    VENDITA = tendenza ROTTA + un'altra prova contro + nessuna prova di crescita a favore · CONFLITTO =
    tendenza ROTTA con la crescita a favore (il prezzo e il bilancio dicono cose opposte) · IN
    OSSERVAZIONE = la tendenza rotta da sola, o una prova contro con la tendenza non rotta ·
    EVIDENZA NON CONTRARIA = nessuna prova contro."""
    rotta = versi.get("tendenza") == "contro"
    altre = any(v == "contro" for k, v in versi.items() if k != "tendenza")
    crescita = any(versi.get(k) == "favore" for k in CRESCITA)
    if rotta:
        return CONFLITTO if crescita else ("EVIDENZA CONTRARIA FORTE" if altre else "IN OSSERVAZIONE")
    return "IN OSSERVAZIONE" if altre else "EVIDENZA NON CONTRARIA"


def esito_bilancio(prove):
    """L'esito sulle prove MISURATE, e quelli possibili riempiendo le mancanti in ogni verso che possono
    avere: se sono piu' d'uno l'esito e' PROVVISORIO e la resa nomina gli altri — mai un esito
    dichiarato definitivo che un dato mancante potrebbe cambiare (v474, era il MINIMO del v481).
    Nulla di misurato: NON MISURABILE."""
    import itertools
    noti = {k: p["verso"] for k, p in prove.items() if p.get("verso") is not None}
    # v498 — una prova che NON SI APPLICA (il CDS di un nome che non ne ha) o non e' ancora in funzione non e' un dato
    #   mancante: non entra fra gli ignoti, e non rende provvisorio un esito che nessun dato potrebbe cambiare
    ignoti = [k for k in PROVE if (prove.get(k) or {}).get("verso") is None
              and (prove.get(k) or {}).get("applicabile", True)]
    if not noti:
        return {"esito": "NON MISURABILE", "possibili": [], "ignoti": ignoti, "provvisorio": False}
    esito = regola_esito(noti)
    possibili = {regola_esito({**noti, **dict(zip(ignoti, c))})
                 for c in itertools.product(*(VERSI_POSSIBILI[k] for k in ignoti))}
    altri = [e for e in ESITI if e in possibili and e != esito]
    return {"esito": esito, "possibili": altri, "ignoti": ignoti, "provvisorio": bool(altri)}


def consenso(riga, chiusura):
    """Il target degli analisti come DISTANZA dalla chiusura: un'OPINIONE, non una prova — resta fuori
    dal bilancio e si legge accanto, perche' il CEO chiede di valutare anche il rialzo possibile
    (v482). I valori stanno gia' nelle schede (riga_revisioni): qui solo le distanze, per non scrivere
    lo stesso numero in due rese (v415)."""
    a = (riga or {}).get("analisti") or {}
    if not chiusura or a.get("target_mediana") is None:
        return None
    pct = lambda x: None if x is None else (x / chiusura - 1) * 100
    return {"mediana": pct(a["target_mediana"]), "min": pct(a.get("target_min")), "max": pct(a.get("target_max"))}


def pareggio_fiscale(px, pmc, qta):
    """L'interesse composto, misurato (LIBRO.md §1sexies): vendere un vincitore paga SUBITO l'imposta
    sulla plusvalenza, che tenendo resta investita. Pareggio = di quanto deve scendere il titolo perche'
    vendere oggi e ricomprare ridia le stesse azioni: ALIQUOTA x (prezzo - carico) / prezzo. L'aliquota
    e' un FATTO e vive in conseguenze.py (un posto solo). In dollari al prezzo di oggi: il conto vero
    lo fa il broker in euro col cambio di carico, e la resa lo dichiara."""
    import conseguenze
    if not px or pmc is None or qta is None:
        return None
    plus = (px - pmc) * qta
    if px > pmc:
        return {"plus": plus, "imposta": plus * conseguenze.ALIQUOTA,
                "pareggio_pct": conseguenze.ALIQUOTA * (px - pmc) / px * 100}
    return {"plus": plus, "imposta": 0.0, "pareggio_pct": None, "minus": -plus}


def media_aritmetica(px, pmc, qta, peso, valore_libro, fx, rt=None, rlibro=None, rqqq=None, giorni_trim=None):
    """Cosa fa UN'UNITA' di calcolo (rotazione.UNITA_EUR) aggiunta a una posizione IN PERDITA — il caso
    di AMD che il CEO ha mediato (LIBRO.md §1sexies): azioni INTERE (una frazione non si compra, v440),
    carico nuovo, rialzo che serve per tornare al carico prima e dopo, peso, e conseguenze sul libro
    con la funzione degli ingressi (rotazione.conseguenze: una derivazione sola, v161). Unita' di
    calcolo, NON una quantita' consigliata (v474): dice cosa comporta, non se farlo."""
    import rotazione
    if not px or pmc is None or qta is None or px >= pmc:
        return None
    if not fx:
        return {"errore": "cambio EUR/USD non letto dalla pipeline: l'unità in dollari non si calcola"}
    usd = rotazione.UNITA_EUR * fx
    n = int(usd // px)
    if n < 1:
        return {"errore": f"un'azione ({_it(px)} $) costa più dell'unità di calcolo ({_it(usd, 0)} $)"}
    spesa = n * px
    carico = (qta * pmc + spesa) / (qta + n)
    return {"usd": usd, "px": px, "azioni": n, "spesa": spesa, "carico_prima": pmc, "carico_dopo": carico,
            "rientro_prima": (pmc / px - 1) * 100, "rientro_dopo": (carico / px - 1) * 100,
            "peso_prima": peso, "peso_dopo": (qta * px + spesa) / (valore_libro + spesa) if valore_libro else None,
            "conseguenze": rotazione.conseguenze(rt or {}, rlibro or {}, rqqq or {}, valore_libro, spesa),
            "giorni_trim": giorni_trim}


def media_pavimenti(pv, pmc, qta, peso, md, tk, px=None):
    """v489 — la media sui PAVIMENTI (CEO, 15/10/2026: «valuta anche mediazione su SK hynix», con SK hynix un
    soffio sopra il carico). Comprare sopra il carico ALZA il carico: è un incremento, non una media. La media vera
    si fa sotto il carico, e la regola dei minimi (LIBRO.md §1bis) dice dove: sui pavimenti. Per ogni pavimento
    sotto il carico l'aritmetica di media_aritmetica — la stessa funzione della media al prezzo di adesso (v161) —
    accanto allo stop del pavimento. Un'unità di calcolo, non una quantità (v474).
    ⚠ Il peso dopo si conta al valore di OGGI (px), come il libro a cui l'unità si aggiunge: valutare la
    posizione al prezzo del pavimento e il libro a quello di oggi mescola due date nello stesso rapporto, e su
    MSTR faceva scendere il peso dopo un acquisto (9,7% → 9,6%) — una frase falsa da un denominatore doppio."""
    if not pv or not pv.get("minimi") or pmc is None:
        return []
    md = md or {}
    out = []
    for z in pv["minimi"]:
        if z["ordine"] >= pmc:
            continue
        m = media_aritmetica(z["ordine"], pmc, qta, peso, md.get("valore"), md.get("fx"),
                             (md.get("rend") or {}).get(tk), md.get("rlibro"), md.get("rqqq"),
                             (md.get("trim") or {}).get(tk))
        if m and not m.get("errore"):
            if px and qta is not None and md.get("valore"):
                m["peso_dopo"] = (qta * px + m["spesa"]) / (md["valore"] + m["spesa"])
            out.append({"pavimento": z, "media": m})
    return out


def riga_pavimenti_posizione(pv):
    """I pavimenti di una posizione in una riga: prezzo dell'ordine, distanza, tocchi e stop. La versione estesa,
    con rimbalzi e volumi, è quella dei sorvegliati (rotazione.righe_pavimenti)."""
    if pv is None:
        return "pavimenti: storico o prezzo NON letti — non vuol dire 'nessun pavimento'"
    if not pv.get("minimi"):
        ms = pv.get("minimo_serie")
        return ("pavimenti: nessuno sotto il prezzo nella finestra"
                + (f" (minimo della serie {_it(ms['minimo'])} del {ms['data']})" if ms else ""))
    return "pavimenti: " + " · ".join(
        f"{'★ ' if z.get('piu_toccato') else ''}{_it(z['ordine'])} ({_sg(z['pct'])}%, "
        f"{_conta(len(z['tocchi']), 'tocco', 'tocchi')}) stop {_it(z['stop'])}" for z in pv["minimi"])


def valuta_tenuta(barre, riga, sem, adesso=None):
    """Le prove e l'esito di UN nome: la stessa funzione per le posizioni (qui) e per i sorvegliati
    (rotazione.py), perche' la regola del CEO vale per tutti i nomi oggetto di analisi (v481)."""
    t = tendenza(barre, adesso)
    m = macro_nome(fcf_di(riga), sem)
    prove = {"tendenza": {**t, "verso": {"rotta": "contro", "in correzione": "neutro", "intatta": "favore"}.get(t["stato"])},
             **prove_fondamentali(riga), "bilancio": prova_bilancio(riga),
             "macro": {**m, "verso": {"acceso": "contro", "spento": "neutro"}.get(m["stato"])},
             "cds": prova_cds(riga)}
    b = concluse(barre or [], adesso)
    return {"prove": prove, "consenso": consenso(riga, b[-1]["c"] if b else None), **esito_bilancio(prove)}


def tenuta_posizioni(tks, barre, righe, sem, prezzi, pmc, qta, pesi, adesso=None, decisioni=None, media=None,
                     pav=None, cinque=None, storia=None, struttura=None):
    """decisioni: la tabella di LIBRO.md §1quinquies. Una EVIDENZA CONTRARIA FORTE con una vendita gia'
    aperta e' una decisione presa; senza, e' una PROPOSTA al CEO. Una vendita aperta su un nome che la
    regola non sostiene da sola (CONFLITTO, OSSERVAZIONE, EVIDENZA NON CONTRARIA) e' una premessa da
    ridiscutere col CEO. media: cambio, valore del libro e serie per l'aritmetica della media sulle
    posizioni in perdita (media_aritmetica); None = non calcolata, e la resa lo dice. pav: {tk: pavimenti} di
    rotazione.pavimenti sul prezzo di adesso (v489), per la media sui pavimenti sotto il carico; None = non
    calcolati, e la resa tace."""
    vendite = {d["tk"] for d in (decisioni or []) if d.get("aperta") and d.get("verso") == "vendita"}
    md = media or {}
    out = []
    for t in tks:
        v = valuta_tenuta(barre.get(t), righe.get(t), sem, adesso)
        mm = (None if media is None else
              media_aritmetica(prezzi.get(t), pmc.get(t), qta.get(t), pesi.get(t), md.get("valore"), md.get("fx"),
                               (md.get("rend") or {}).get(t), md.get("rlibro"), md.get("rqqq"),
                               (md.get("trim") or {}).get(t)))
        pv = (pav or {}).get(t)
        out.append({"tk": t, "peso": pesi.get(t), **v, "vendita_aperta": t in vendite,
                    "fisco": pareggio_fiscale(prezzi.get(t), pmc.get(t), qta.get(t)), "media": mm,
                    "carico": pmc.get(t), "pavimenti": pv,
                    # v492 — la lettura a 5 anni (rotazione.lettura_5anni); None nel dizionario = non calcolata
                    **({"cinque_anni": cinque.get(t), "veicolo": (storia or {}).get(t)} if cinque is not None else {}),
                    # v494 — la struttura delle oscillazioni (rotazione.struttura); assente dal dizionario = non calcolata
                    **({"struttura": struttura.get(t)} if struttura is not None else {}),
                    "media_pavimenti": None if pav is None else media_pavimenti(pv, pmc.get(t), qta.get(t), pesi.get(t), md, t,
                                                                                 prezzi.get(t))})
    out.sort(key=lambda x: (ESITI.index(x["esito"]), -(x["peso"] or 0)))
    return {"righe": out, "seduta": max((x["prove"]["tendenza"].get("seduta") or "" for x in out), default="") or None,
            "colore": (sem or {}).get("colore"), "minimo_semaforo": bool((sem or {}).get("minimo")),
            "media_calcolata": media is not None, "cambio": md.get("fx"), "pav_calcolati": pav is not None}


def segnali_uscita(r):
    """v494 — perche' una posizione ha un PARAMETRO D'USCITA acceso: l'esito della tenuta che non e' 'lasciar correre'
    (§1sexies), la struttura delle oscillazioni rotta al ribasso o ribassista, un doppio massimo sotto il collo da poco.
    La struttura e' la famiglia del PREZZO, la stessa della tendenza (B3): un motivo per leggere le notizie e guardare
    la tenuta, non una prova in piu' e non una vendita — dal 15/10 non si vende sui ribassi (LIBRO.md §1ter).
    Lista vuota = nessuno."""
    import rotazione
    s = []
    if r.get("esito") in ("EVIDENZA CONTRARIA FORTE", CONFLITTO, "IN OSSERVAZIONE"):
        s.append(f"tenuta: {r['esito']}")
    st = r.get("struttura") or {}
    if st.get("rottura") == "ribasso":
        s.append("chiusura sotto l'ultimo minimo di oscillazione")
    if st.get("stato") == "RIBASSISTA":
        s.append("massimi e minimi decrescenti")
    for d in st.get("doppi") or []:
        if d["tipo"] == "massimo" and d["esito"] == "confermato" and d.get("sedute_dal") is not None \
                and d["sedute_dal"] <= rotazione.STR_RECENTE:
            s.append(f"doppio massimo sotto il collo dal {d['dal']}")
    return s


def segnali_libro(tenuta, ordini):
    """v494 — {tk: motivi}: le posizioni con un parametro d'uscita acceso, poi i nomi con un ordine d'acquisto ATTIVO
    (un ordine e' un ingresso possibile per definizione). Un ordine scaduto o eseguito non c'e': non e' piu' un ingresso
    possibile, e il blocco ORDINI APERTI lo chiede al CEO."""
    seg = {}
    for r in (tenuta or {}).get("righe") or []:
        m = segnali_uscita(r)
        if m:
            seg[r["tk"]] = m
    for x in (ordini or {}).get("righe") or []:
        if x.get("verso") == "acquisto":
            seg.setdefault(x["tk"], []).append(f"ordine d'acquisto attivo a {_it(x['limite'])}")
    return seg


NOMI_PROVE = {"tendenza": "tendenza", "stime": "stime a 90 giorni", "revisioni": "revisioni a 30 giorni",
              "ricavi": "ricavi del trimestre", "bilancio": "bilancio", "macro": "macro", "cds": "CDS"}


def testo_prova(k, p):
    """Una prova in parole, col suo numero e la sua soglia: la stessa resa per posizioni e sorvegliati
    (una sola, v161). Senza verso dice perche' manca."""
    if k == "tendenza":
        if p.get("verso") is None:
            return f"tendenza NON MISURABILE ({p.get('perche')})"
        nome = {"rotta": "ROTTA", "in correzione": "in correzione", "intatta": "intatta"}[p["stato"]]
        # v500 — sulla riga A FAVORE "intatta · media 50 sotto la 200" si leggeva come un fatto favorevole (MSTR, 18/10):
        #   il prezzo e' tornato sopra entrambe le medie, l'incrocio delle medie non ancora, e si dice cosi'
        incr = ""
        if p["incrocio"]:
            incr = (" · ⚠ la media 50 resta sotto la 200: il prezzo e' tornato sopra entrambe, le medie no"
                    if p["stato"] == "intatta" else " · media 50 sotto la 200")
        return (f"tendenza {nome}: chiusura {_sg(p['d50_atr'])} ATR dalla media 50, {_sg(p['d200_atr'])} ATR dalla 200"
                + incr)
    if k == "stime":
        if p.get("verso") is None:
            return "stime a 90 giorni n.d."
        a, b, soglia = p["prima"], p["ora"], f"{_it(SOGLIA_EPS_90, 0)}%"
        if a < 0 and b < 0:
            s = f"perdita attesa {'AMPLIATA' if b < a else 'RIDOTTA'} {art('del', _it(abs(p['var']), 1) + '%')} a 90 giorni"
        elif a > 0 > b:
            s = "stima a 90 giorni passata da utile a PERDITA"
        elif a < 0 < b:
            s = "stima a 90 giorni passata da perdita a UTILE"
        else:
            s = f"EPS atteso {_sg(p['var'])}% a 90 giorni"
        return s + (f" (entro il {soglia})" if p["verso"] == "neutro" else "")
    if k == "revisioni":
        if p.get("verso") is None:
            return "revisioni a 30 giorni n.d."
        return f"revisioni a 30 giorni: {p['su']} su, {p['giu']} giù"
    if k == "ricavi":
        if p.get("verso") is None:
            return "ricavi del trimestre n.d."
        return (f"ricavi {_sg(p['yoy'])}% sullo stesso trimestre dell'anno prima (al {p['trim']})"
                + (f" — sotto la soglia di crescita {art('del', _it(SOGLIA_RICAVI, 0) + '%')}" if p["verso"] == "neutro" else ""))
    if k == "bilancio":
        if p.get("verso") is None:
            return f"bilancio n.d. ({p.get('perche')})"
        if p.get("autofinanzia"):
            return f"bilancio SOLIDO: si autofinanzia, flusso di cassa libero positivo su 12 mesi (al {p.get('al') or 'n.d.'})"
        import schede_progetto
        nome = {"contro": "CORTO", "favore": "SOLIDO", "neutro": "intermedio"}[p["verso"]]
        s = (f"bilancio {nome}: brucia cassa, e la {p['numeratore']} copre {schede_progetto._mesi(p['mesi'])} di "
             f"{p['denominatore']} (al {p.get('al') or 'n.d.'})")
        if p.get("ritmo_dividendi"):
            s += f" — ⚠ l'ultimo trimestre di dividendi vale {_it(p['ritmo_dividendi'], 1)} volte la media: sul ritmo recente i mesi sono meno"
        return s + (" — dipende dal mercato dei capitali entro l'anno" if p["verso"] == "contro" else "")
    if k == "macro":
        if p.get("verso") is None:
            return f"macro NON MISURABILE ({p.get('perche')})"
        return f"macro {'ACCESA' if p['verso'] == 'contro' else 'spenta'} ({p.get('perche')})"
    if k == "cds":
        if p.get("verso") is None:
            return f"CDS: {p.get('perche') or 'n.d.'}"
        da = str(p.get("da") or "")
        s = (f"CDS {_sg(p['nome_pct'])}% in {p['n']} giorni di compensazione ({_it(p['pb_da'], 0)} → {_it(p['pb_a'], 0)} pb "
             f"dal {da[8:10]}/{da[5:7]}) contro {_sg(p['indice_pct'])}% dell'indice CDX {p['indice']}: "
             f"{_sg(p['eccesso_pct'])}% rispetto all'indice")
        if p["verso"] == "neutro":
            s += f" (entro il ±{_it(SOGLIA_CDS, 0)}%)"
        if p.get("indicativo"):
            s += " · spread indicativo: oltre 30 punti anticipati dipende dal recupero assunto"
        return s
    return k


def testo_prove(v):
    """{verso: [testi]} — contro, a favore, in mezzo, non misurate — e due note: quando macro e bilancio
    sono lo stesso canale (il mercato dei capitali) visto da due lati, una prova in due righe non e' due
    prove (B3); quando stime e revisioni puntano in versi opposti, e' la stessa famiglia (le stime degli
    analisti) che si contraddice fra due orizzonti, e il disaccordo e' un fatto da leggere."""
    pr = v["prove"]
    out = {"contro": [], "favore": [], "neutro": [], None: []}
    for k in PROVE:
        p = pr.get(k) or {"verso": None, "perche": "non calcolata"}
        if p.get("applicabile", True):          # v498 — chi non ha un CDS non porta una riga vuota per ogni nome
            out[p.get("verso")].append(testo_prova(k, p))
    canale = (pr["macro"].get("verso") == "contro" and pr["macro"].get("brucia") and pr["bilancio"].get("verso") == "contro"
              and str(pr["macro"].get("perche", "")).startswith("brucia cassa"))
    discordi = {pr["stime"].get("verso"), pr["revisioni"].get("verso")} == {"contro", "favore"}
    cds_canale = (pr.get("cds") or {}).get("verso") == "contro" and pr["bilancio"].get("verso") == "contro"
    import schede_progetto
    ferma = (pr.get("ricavi") or {}).get("ferma")
    return {"contro": out["contro"], "favore": out["favore"], "neutro": out["neutro"], "ignote": out[None],
            "stesso_canale": canale, "analisti_discordi": discordi, "cds_canale": cds_canale,
            "tabella_ferma": schede_progetto.testo_tabella_ferma(ferma) if ferma else None}       # v500


NOTA_DISCORDI = ("stime a 90 giorni e revisioni a 30 giorni puntano in versi opposti: sono la stessa famiglia — le "
                 "stime degli analisti — su due orizzonti, e le revisioni sono le più recenti")


def riga_prove(v):
    """Le prove di un nome in UNA riga: per i sorvegliati di rotazione.py."""
    t = testo_prove(v)
    pz = [f"contro: {' · '.join(t['contro']) if t['contro'] else 'nessuna prova'}",
          f"a favore: {' · '.join(t['favore']) if t['favore'] else 'nessuna prova'}"]
    if t["neutro"]:
        pz.append(f"in mezzo: {' · '.join(t['neutro'])}")
    if t["ignote"]:
        pz.append(f"non misurate: {' · '.join(t['ignote'])}")
    if t["stesso_canale"]:
        pz.append("macro e bilancio sono lo stesso canale (il mercato dei capitali) visto da due lati")
    if t["analisti_discordi"]:
        pz.append(NOTA_DISCORDI)
    if t["cds_canale"]:
        pz.append(NOTA_CDS_CANALE)
    if t.get("tabella_ferma"):                      # v500
        pz.append(t["tabella_ferma"])
    return " ; ".join(pz)


def etichetta_esito(v):
    return v["esito"] + (f" (PROVVISORIO: con i dati mancanti può essere {' o '.join(v['possibili'])})"
                         if v.get("provvisorio") else "")


def righe_tenuta(t):
    if not t or not t.get("righe"):
        return ["BILANCIO EVIDENZA POSIZIONI: nessuna posizione azionaria"]
    col = t.get("colore")
    L = [f"BILANCIO EVIDENZA POSIZIONI — bilancio dell'evidenza (LIBRO.md §1sexies, decisioni del CEO del 14/10/2026: si "
         f"lascia correre, si vende per EVIDENZA, e si valuta l'insieme — non la sola tecnica) · ultima chiusura "
         f"{t.get('seduta') or 'n.d.'} · semaforo {col or 'n.d.'}" + (" (MINIMO)" if t.get("minimo_semaforo") else ""),
         "  regola: EVIDENZA CONTRARIA FORTE = tendenza ROTTA + un'altra prova CONTRO e nessuna prova di CRESCITA a favore · "
         f"{CONFLITTO} = tendenza ROTTA con la crescita a favore (ricavi, stime o revisioni): il prezzo e il bilancio "
         "dicono cose opposte, e decidono notizie e giudizio · IN OSSERVAZIONE = la tendenza rotta da sola, o una prova "
         "contro con la tendenza non rotta · EVIDENZA NON CONTRARIA = nessuna prova contro · conta QUALI prove ci sono, non "
         "quante: nessun punteggio · soglie = convenzioni scelte col CEO (LIBRO.md §1sexies) · l'esito è la regola "
         "applicata, non un ordine"]
    L.append("  " + riga_regola_cds([(r["tk"], (r.get("prove") or {}).get("cds")) for r in t["righe"]]))
    if any("struttura" in r for r in t["righe"]):
        import rotazione
        L.append("  " + rotazione.INTESTAZIONE_STRUTTURA + " — e non vende: dal 15/10 non si vende sui ribassi "
                 "(LIBRO.md §1ter), si guardano la tenuta e le notizie")
    if any("oscillatori" in r for r in t["righe"]):
        import rotazione
        L.append("  " + rotazione.INTESTAZIONE_IPERVENDUTO)
    for r in t["righe"]:
        tp = testo_prove(r)
        L.append(f"  {r['tk']:5} {etichetta_esito(r)}" + (f" · peso {_it(r['peso'] * 100, 1)}%" if r.get("peso") is not None else ""))
        L.append(f"      contro: {' · '.join(tp['contro']) if tp['contro'] else 'nessuna prova'}"
                 + (" (macro e bilancio sono lo stesso canale — il mercato dei capitali — visto da due lati: "
                    "una prova, non due)" if tp["stesso_canale"] else ""))
        L.append(f"      a favore: {' · '.join(tp['favore']) if tp['favore'] else 'nessuna prova'}")
        if tp["analisti_discordi"]:
            L.append(f"      ⚠ {NOTA_DISCORDI}")
        if tp["cds_canale"]:
            L.append(f"      ⚠ {NOTA_CDS_CANALE}")
        if tp.get("tabella_ferma"):                 # v500 — ricavi e bilancio delle prove sono di un trimestre prima
            L.append(f"      {tp['tabella_ferma']}")
        if tp["neutro"] or tp["ignote"]:
            L.append("      " + " ; ".join(([f"in mezzo: {' · '.join(tp['neutro'])}"] if tp["neutro"] else [])
                                         + ([f"non misurate: {' · '.join(tp['ignote'])}"] if tp["ignote"] else [])))
        if "struttura" in r:          # v494 — la struttura delle oscillazioni accanto alla tendenza: la stessa famiglia
            import rotazione
            L.extend(f"      {x}" for x in rotazione.righe_struttura(r["struttura"]))
        if "oscillatori" in r:        # v511 — ipervenduto e ipercomprato, supporto e accumulo: informazione
            import rotazione
            L.extend(f"      {x}" for x in rotazione.righe_ipervenduto_accumulo(r["oscillatori"], r.get("pavimenti"),
                                                                                r.get("struttura")))
        if "stagionalita" in r:       # v511 — il mese in corso e il successivo, col campione
            import rotazione
            L.append("      " + rotazione.riga_stagionalita(r["stagionalita"]))
        fuori = []
        c = r.get("consenso")
        if c:
            fuori.append(f"consenso degli analisti (un'opinione, non una prova) mediana {_sg(c['mediana'])}% dalla "
                         f"chiusura, forchetta da {_sg(c['min'])}% a {_sg(c['max'])}%")
        fi = r["fisco"]
        if fi is None:
            fuori.append("pareggio fiscale n.d.")
        elif fi["pareggio_pct"] is not None:
            fuori.append(f"pareggio fiscale {_it(fi['pareggio_pct'], 1)}%: vendere oggi paga ~{_it(fi['imposta'], 0)} $ "
                         "d'imposta, e conviene solo se poi il titolo scende di più")
        else:
            fuori.append(f"in perdita sul carico: minusvalenza ~{_it(fi['minus'], 0)} $, utile solo se ci sono "
                         "plusvalenze da compensare (il sistema non lo sa)")
        L.append(f"      fuori dal bilancio: {' · '.join(fuori)}")
        if r["esito"] == CONFLITTO:
            L.append("      " + testo_scadenza(r, t.get("oggi"), t.get("finestra")))
        m = r.get("media")
        if m and m.get("errore"):
            L.append(f"      media: non calcolabile — {m['errore']}")
        elif m:
            s = (f"      media (un'unità di calcolo, non una quantità): {m['azioni']} azioni a {_it(m['px'])} $ "
                 f"({_it(m['spesa'], 0)} $) → carico da {_it(m['carico_prima'])} a {_it(m['carico_dopo'])}; per tornare al "
                 f"carico serve {_sg(m['rientro_prima'])}% oggi, {_sg(m['rientro_dopo'])}% dopo")
            if m.get("peso_prima") is not None and m.get("peso_dopo") is not None:
                s += f" · peso da {_it(m['peso_prima'] * 100, 1)}% a {_it(m['peso_dopo'] * 100, 1)}%"
            cq = m.get("conseguenze")
            s += (" · conseguenze sul libro n.d." if cq is None else
                  f" · volatilità del libro {_sg(cq['dvol'], 2)} punti, beta su QQQ {_sg(cq['dbeta'], 3)} ({cq['sedute']} sedute)")
            import rotazione
            if m.get("giorni_trim") is not None and m["giorni_trim"] <= rotazione.TRIMESTRALE_VICINA:
                s += (f" · ⚠ trimestrale fra {m['giorni_trim']} giorni: mediare prima dei conti è una scommessa "
                      "binaria (LIBRO.md §1quater)")
            if r["esito"] == "EVIDENZA CONTRARIA FORTE":
                s += " · ⚠ con questo esito mediare è comprare CONTRO l'evidenza: speculativo, ammesso e dichiarato"
            if r["vendita_aperta"]:
                s += " · ⚠ c'è una vendita APERTA su questo nome: mediare e vendere non stanno insieme, va decisa prima"
            L.append(s)
            if "cinque_anni" in r:    # v492 — mediare e' un ingresso: la lettura a 5 anni lo accompagna
                import rotazione
                L.extend(f"      {x}" for x in rotazione.righe_5anni(r["cinque_anni"], r.get("veicolo")))
        if t.get("pav_calcolati"):
            L.append("      " + riga_pavimenti_posizione(r.get("pavimenti")))
            mp = r.get("media_pavimenti") or []
            if mp:
                cq = mp[0]["media"].get("conseguenze")
                s = (f"      media sui pavimenti (sotto il carico {_it(r['carico'])}; un'unità di calcolo, non una quantità): "
                     + " · ".join(f"a {_it(x['pavimento']['ordine'])} → {x['media']['azioni']} azioni, carico "
                                  f"{_it(x['media']['carico_dopo'])}, per tornare al carico {_sg(x['media']['rientro_prima'])}% "
                                  f"→ {_sg(x['media']['rientro_dopo'])}%"
                                  + (f", peso {_it(x['media']['peso_prima'] * 100, 1)}% → {_it(x['media']['peso_dopo'] * 100, 1)}%"
                                     if x["media"].get("peso_dopo") is not None and x["media"].get("peso_prima") is not None else "")
                                  + f", stop {_it(x['pavimento']['stop'])} ({_it(-x['pavimento']['perdita_eur'], 0)} € ogni 5.000 €)"
                                  for x in mp)
                     + ("" if cq is None else f" · volatilità del libro {_sg(cq['dvol'], 2)} punti, beta su QQQ "
                        f"{_sg(cq['dbeta'], 3)} ({cq['sedute']} sedute)"))
                import rotazione
                gt = mp[0]["media"].get("giorni_trim")
                if gt is not None and gt <= rotazione.TRIMESTRALE_VICINA:
                    s += (f" · ⚠ conti fra {gt} giorni: un ordine sul pavimento attivo durante i conti può eseguirsi "
                          "all'apertura dopo, anche sotto")
                if r["esito"] == "EVIDENZA CONTRARIA FORTE":
                    s += " · ⚠ con questo esito mediare è comprare CONTRO l'evidenza: speculativo, ammesso e dichiarato"
                L.append(s)
        if "vwap" in r:                 # v500 — il VWAP dall'ultima trimestrale, accanto ai pavimenti (v500: fuori dal
            #   blocco dei pavimenti — la prima stesura vi aveva agganciato la media, che usciva solo col VWAP)
            import rotazione
            L.append("      " + rotazione.riga_vwap(r["vwap"]))
    L.append("  notizie: NON calcolate — per ogni nome in VENDITA, CONFLITTO o OSSERVAZIONE si cercano in rete NEI DUE "
             "VERSI, con fonte e data: i catalizzatori che possono farlo salire forte (contratti, guida alzata, ordini, "
             "clienti nuovi) e i fatti che rompono la tesi (guida tagliata, cliente perso, diluizione pesante, indagine). "
             "Un fatto che rompe la tesi porta un CONFLITTO o un'OSSERVAZIONE verso la VENDITA; un catalizzatore "
             "verificato porta un CONFLITTO verso il tenere — o il mediare")
    L.append("  consenso: il target degli analisti è un'opinione e resta FUORI dal bilancio; i valori sono nelle schede")
    if not t.get("media_calcolata"):
        L.append("  media: aritmetica NON calcolata in questo giro")
    elif any(r.get("media") for r in t["righe"]):
        import rotazione
        fx, u = t.get("cambio"), rotazione.UNITA_EUR
        L.append(f"  media = un'unità di calcolo da {_it(u, 0)} €" + (f" (≈ {_it(u * fx, 0)} $ al cambio {_it(fx, 4)})"
                 if fx else "") + " sulle sole posizioni in perdita, NON una quantità: dice cosa fa al carico e al "
                 "libro, non se farlo. Mediare ha senso se la tesi regge — il caso di AMD (LIBRO.md §1sexies)")
    if t.get("pav_calcolati"):
        sopra = [r["tk"] for r in t["righe"] if r.get("pavimenti") and r["pavimenti"].get("minimi")
                 and not r.get("media_pavimenti")]
        if sopra:
            L.append(f"  media sui pavimenti: nessun pavimento sotto il carico per {', '.join(sopra)} — lì comprare sui "
                     "pavimenti è un incremento (il carico sale), non una media (v489, LIBRO.md §1bis)")
    L.append("  ⚠ imposta e pareggio in dollari al prezzo di oggi: il conto vero lo fa il broker in euro col cambio di "
             "carico. Zainetto minus pregresse zero dichiarato l'11/12/2026; regime fiscale non registrato")
    prov = [r["tk"] for r in t["righe"] if r.get("provvisorio")]
    if prov:
        L.append(f"  ⚠ esito PROVVISORIO per {', '.join(prov)}: una prova non si misura, e col dato che manca l'esito "
                 "può cambiare nei versi indicati sulla riga")
    if col in ("arancione", "rosso"):
        L.append(f"  ⚠ semaforo {col}: è una prova CONTRO per ogni nome (famiglia macro), non una vendita — dal 15/10/2026 "
                 "arancione e rosso non vendono, e dal 14/11/2026 non c'è nessuna vendita automatica (LIBRO.md §1ter)")
    vend = [r for r in t["righe"] if r["esito"] == "EVIDENZA CONTRARIA FORTE"]
    gia = [r["tk"] for r in vend if r["vendita_aperta"]]
    nuove = [r["tk"] for r in vend if not r["vendita_aperta"]]
    if gia:
        L.append(f"  EVIDENZA CONTRARIA FORTE con la decisione già aperta (blocco DECISIONI APERTE): {', '.join(gia)}")
    if nuove:
        L.append(f"  EVIDENZA CONTRARIA FORTE SENZA decisione aperta: {', '.join(nuove)} — si PROPONE al CEO, la decisione è sua")
    conf = [r["tk"] for r in t["righe"] if r["esito"] == CONFLITTO]
    if conf:
        L.append(f"  {CONFLITTO}: {', '.join(conf)} — prezzo e bilancio dicono cose opposte: la lettura la fanno le "
                 "notizie, nei due versi, e la decisione è del CEO · ciascuno si decide ai propri conti, con l'esame "
                 f"scritto prima e mandato al CEO {GIORNI_ESAME} giorni prima (LIBRO.md §1sexies)")
    senza = [f"{r['tk']} ({r['esito']})" for r in t["righe"] if r["vendita_aperta"] and r["esito"] != "EVIDENZA CONTRARIA FORTE"]
    if senza:
        L.append(f"  ⚠ vendita APERTA che la regola non sostiene da sola: {', '.join(senza)} — la premessa va ridiscussa "
                 "col CEO")
    return L


# ════════════════════════════════════════════════════════════════ v474 — REGISTRO DELLA PERFORMANCE
# Il riferimento e' QQQ, scelto dal CEO il 09/10/2026 (LIBRO.md §0). Una riga per seduta CONCLUSA:
# posizioni, chiusure, QQQ, cambio, liquidita' e obbligazioni di quel giorno. Il rendimento e'
# ponderato per il tempo (TWR): ogni intervallo si calcola con le posizioni registrate al suo
# INIZIO, quindi vendite, acquisti e depositi non falsano il confronto con l'indice.
REGISTRO = Path(__file__).resolve().parent.parent / "memoria" / "registro_performance.jsonl"


def leggi_registro(percorso=None):
    """(righe in ordine di seduta, righe illeggibili). Una riga illeggibile si CONTA e si dichiara:
    toglierla in silenzio cambierebbe il rendimento senza dirlo."""
    p = Path(percorso or REGISTRO)
    if not p.exists():
        return [], 0
    righe, rotte = [], 0
    for testo in p.read_text(encoding="utf-8").splitlines():
        if not testo.strip():
            continue
        try:
            r = json.loads(testo)
        except ValueError:
            rotte += 1; continue
        if isinstance(r, dict) and r.get("seduta") and isinstance(r.get("prezzi"), dict):
            righe.append(r)
        else:
            rotte += 1
    return sorted(righe, key=lambda r: r["seduta"]), rotte


def patrimonio_pipeline(d, eur_pmc, sc=None):
    """(cambio EUR/USD, sua fonte, {obbligazione: (prezzo, fonte)}) dalla pipeline. Senza la riga
    della pipeline l'obbligazione resta AL CARICO, dichiarato: farla sparire rimpicciolirebbe il
    patrimonio e gonfierebbe ogni percentuale (v439).
    v511 — il cambio dal riferimento della BCE letto adesso (sc = fonti_dirette.scegli), che ha una DATA: la
    quotazione dello snapshot della pipeline non ne ha, ed e' il ripiego. Le due non sono la stessa grandezza (un
    fixing delle 14:15 CET contro una quotazione dell'ora del run), e la fonte viaggia col numero."""
    fx, fonte = None, None
    ev = (sc or {}).get("eurusd") or {}
    if ev.get("esito") == "fonte" and ev.get("valore"):
        fx, fonte = float(ev["valore"]), f"{ev.get('fonte')}, del {ev.get('data') or 'n.d.'}"
    elif d:
        e = next((x for x in ((d.get("macro") or {}).get("markets") or []) if x.get("key") == "EURUSD=X"), None)
        try:
            fx = float(e["value"]) if e else None
        except (TypeError, ValueError, KeyError):
            fx = None
        if fx:
            fonte = f"pipeline, run {d.get('updated_at') or 'n.d.'}"
    righe = {r.get("ticker"): r for r in ((d or {}).get("portfolio") or []) if isinstance(r, dict)}
    prezzi = {}
    for tk, pmc in (eur_pmc or {}).items():
        p = (righe.get(tk) or {}).get("price")
        prezzi[tk] = (float(p), "pipeline") if isinstance(p, (int, float)) else (pmc, "carico: la pipeline non ha il prezzo")
    return fx, fonte, prezzi


def patrimonio_eur(valore_az_usd, fx, cassa_eur, obbligazioni):
    """Azionario in euro + liquidita' + obbligazioni (nominale x prezzo / 100). Senza cambio None:
    un patrimonio con l'azionario in dollari sommato agli euro e' la classe v432."""
    if not fx:
        return None
    obb = sum(n * p / 100 for n, p in obbligazioni)
    az = valore_az_usd / fx
    return {"azionario": az, "liquidita": cassa_eur or 0.0, "obbligazioni": obb,
            "totale": az + (cassa_eur or 0.0) + obb}


# ═══════ v516 — IL CAMBIO EURO/DOLLARO NELLE OPERAZIONI (CEO, 30/10/2026) ════════════════════════════════════════════
# «in futuro quando effettuo operazioni (con broker sella X trading) valuta anche il cambio euro dollaro». Il conto e' in
# euro: ogni acquisto in dollari converte euro al cambio del broker, ogni vendita li riconverte, e la plusvalenza fiscale
# di un titolo estero si calcola IN EURO coi cambi del giorno d'acquisto e di vendita (art. 9 TUIR). Il cambio e' quindi
# parte del risultato: un titolo fermo in dollari puo' dare una plusvalenza o una minusvalenza in euro. Il registro delle
# operazioni col loro cambio sta in LIBRO.md §1decies; le operazioni di prima del 30/10/2026 non hanno il cambio
# annotato, e per quelle posizioni il risultato in euro lo calcola il broker — si dice, non si stima (v396).
EFFETTO_CAMBIO_PCT = 1.0      # «se il cambio si muove dell'1%»: un'unita' di lettura, non una previsione (v240)
MIN_ANNO_CAMBIO = 120         # sotto, nessun percentile: la stessa convenzione dello storico del Fear & Greed (v510)
SCARTO_CAMBIO = 0.0006        # v544: lo scarto della banca sul cambio, per euro, a ogni conversione (LIBRO.md §1decies)
SCENARI_CAMBIO_PCT = (-5, -2, 0, 2, 5)   # v544: «se l'euro si muove di tanto»: unita' di lettura (LIBRO.md §1decies)


def _data_it(iso):
    """AAAA-MM-GG → GG/MM/AAAA; un testo che non e' una data resta com'e'."""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(iso or ""))
    return f"{m.group(3)}/{m.group(2)}/{m.group(1)}" if m else str(iso or "n.d.")


def _data_iso(s):
    m = re.match(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})", s or "")
    return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else None


def leggi_operazioni(testo=None):
    """La tabella OPERAZIONI E CAMBIO di LIBRO.md (§1decies). None = sezione ASSENTE, che si legge diverso da «nessuna
    operazione» (v389, v406). Si legge solo dentro il proprio titolo (v454)."""
    if testo is None:
        testo = testo_libro()
    out, sez, trovata = [], False, False
    for riga in testo.splitlines():
        if riga.startswith("## "):
            sez = "OPERAZIONI E CAMBIO" in riga.upper()
            trovata = trovata or sez
            continue
        if not sez or not riga.startswith("|"):
            continue
        celle = [x.strip() for x in riga.strip().strip("|").split("|")]
        if len(celle) < 7 or celle[0] in ("Data", "") or set(celle[0]) <= set("-: "):
            continue
        data, tk, op, q, prezzo, fx, fonte = celle[:7]
        o = op.lower()
        verso = ("acquisto" if o.startswith(("acquist", "entrat", "media")) else
                 "vendita" if o.startswith(("vendit", "uscit", "alleggeriment")) else None)
        out.append({"data": _data_iso(data), "data_testo": data, "tk": tk.upper(), "verso": verso, "verso_testo": op,
                    "qta": _num_it(q), "prezzo": _num_it(prezzo), "fx": _num_it(fx), "fonte_fx": fonte,
                    "nota": celle[7] if len(celle) > 7 else ""})
    return out if trovata else None


def leggi_conto_broker(testo=None):
    """v520 — la sezione IL CONTO DAL BROKER di LIBRO.md (§1duodecies): la FOTOGRAFIA del conto (controvalore e
    profitto in euro di ogni titolo, come il broker li stampa, con la data e l'ora) e lo STORICO delle operazioni
    chiuse (plus/minusvalenza e imposte in euro). None = sezione ASSENTE (v389, v406). Si legge solo dentro il proprio
    titolo (v454). Il nome e il numero del conto NON si scrivono: il repository e' pubblico."""
    if testo is None:
        testo = testo_libro()
    out = {"fotografia": None, "righe": {}, "totali": {}, "chiuse": []}
    sez = trovata = False
    for riga in testo.splitlines():
        if riga.startswith("## "):
            sez = "CONTO DAL BROKER" in riga.upper()
            trovata = trovata or sez
            continue
        if not sez:
            continue
        m = re.search(r"Fotografia del broker:\s*\**\s*(\d{1,2}/\d{1,2}/\d{4})\s+(\d{1,2}:\d{2})", riga)
        if m:
            out["fotografia"] = f"{_data_iso(m.group(1))}T{m.group(2)}"
            continue
        if not riga.startswith("|"):
            continue
        celle = [x.strip() for x in riga.strip().strip("|").split("|")]
        if not celle or celle[0] in ("Titolo", "Data valuta", "") or set(celle[0]) <= set("-: "):
            continue
        if len(celle) >= 9 and _data_iso(celle[0]):          # lo storico delle operazioni chiuse
            out["chiuse"].append({"valuta": _data_iso(celle[0]), "registrazione": _data_iso(celle[1]),
                                  "tk": celle[2].upper(), "operazione": celle[3], "azioni": _num_it(celle[4]),
                                  "prezzo_netto": _num_it(celle[5]), "plus_eur": _num_it(celle[6]),
                                  "imposte_eur": _num_it(celle[7]), "precedenti": celle[8]})
        elif len(celle) >= 5:                                 # la fotografia: titolo, controvalore, profitto, valuta, %
            x = {"controvalore_eur": _num_it(celle[1]), "profitto": _num_it(celle[2]), "valuta": celle[3].upper(),
                 "pct": _num_it(celle[4])}
            nome = celle[0].upper()
            if nome.startswith("TOTALE"):
                out["totali"]["titoli" if "TITOLI" in nome else "usd" if "DOLLARI" in nome else "eur"] = x
            else:
                out["righe"][nome] = x
    return out if trovata else None


def carico_broker(broker, operazioni, tk):
    """v520 — il carico in euro di un titolo come il broker lo dichiara (controvalore meno profitto della fotografia):
    e' la base FISCALE, commissioni d'acquisto e margine di cambio compresi. Vale finche' sul nome non c'e'
    un'operazione registrata DOPO la fotografia: allora {'superato': data} — un carico di prima di un'operazione e'
    un altro carico. None se la fotografia non ha il nome o non ne porta il profitto in euro."""
    r = ((broker or {}).get("righe") or {}).get(tk)
    if not r or r.get("controvalore_eur") is None or r.get("profitto") is None or r.get("valuta") != "EUR":
        return None
    foto = str((broker or {}).get("fotografia") or "")[:10]
    dopo = [o["data"] for o in (operazioni or []) if o.get("tk") == tk and o.get("data") and str(o["data"]) > foto]
    if dopo:
        return {"superato": max(dopo)}
    return {"carico_eur": r["controvalore_eur"] - r["profitto"], "controvalore_eur": r["controvalore_eur"],
            "profitto_eur": r["profitto"]}


def dopo_la_seduta(operazioni, qty, fine):
    """{ticker: {"data": ultima operazione}} per le posizioni con un'operazione registrata DOPO la seduta `fine`: in
    quelle quantita' e a quel carico non esistevano ancora alla chiusura su cui il blocco misura."""
    out = {}
    for o in operazioni or []:
        if o["tk"] in qty and o.get("data") and str(o["data"]) > str(fine):
            out[o["tk"]] = {"data": max((out.get(o["tk"]) or {}).get("data", ""), o["data"])}
    return out


def entrate_nel_periodo(operazioni, qty, inizio, fine):
    """{ticker: {"data", "acquisti", "spesa", "vendite", "da_zero"}} per le posizioni con un'operazione registrata DOPO
    la chiusura d'inizio `inizio` e fino alla seduta `fine` (v519): alla chiusura d'inizio non erano in portafoglio in
    quelle quantita', e misurarle da li' attribuisce al libro un movimento avvenuto prima dell'operazione. `da_zero`: la
    posizione intera e' stata comprata nel periodo, quindi il suo risultato dal prezzo d'acquisto e' un fatto."""
    out = {}
    for o in operazioni or []:
        d = str(o.get("data") or "")
        if o["tk"] not in qty or not d or not (str(inizio) < d <= str(fine)):
            continue
        x = out.setdefault(o["tk"], {"data": d, "acquisti": 0.0, "spesa": 0.0, "vendite": 0.0})
        x["data"] = max(x["data"], d)
        if o.get("verso") == "acquisto" and o.get("qta") and o.get("prezzo"):
            x["acquisti"] += o["qta"]
            x["spesa"] += o["qta"] * o["prezzo"]
        else:
            x["vendite"] += o.get("qta") or 0
    for t, x in out.items():
        x["da_zero"] = x["vendite"] == 0 and abs(x["acquisti"] - qty[t]) < 1e-9
    return out


def carico_in_euro(operazioni, tk):
    """Il carico in euro di un titolo dal registro, a COSTO MEDIO PONDERATO (il metodo del regime amministrato): un
    acquisto aggiunge azioni x prezzo / cambio, una vendita toglie la sua parte al costo medio. None se il registro non
    ha operazioni sul nome, o ne ha una illeggibile: un carico in euro costruito saltando una riga e' un altro carico."""
    q, usd, eur, n = 0.0, 0.0, 0.0, 0
    for o in operazioni or []:
        if o["tk"] != tk:
            continue
        if None in (o.get("qta"), o.get("prezzo"), o.get("fx"), o.get("verso")) or not o["fx"] or o["qta"] <= 0:
            return {"illeggibile": o.get("data_testo") or "una riga"}
        n += 1
        if o["verso"] == "acquisto":
            q += o["qta"]; usd += o["qta"] * o["prezzo"]; eur += o["qta"] * o["prezzo"] / o["fx"]
        else:
            if q <= 0:
                return {"illeggibile": o.get("data_testo") or "una vendita senza acquisti prima"}
            f = min(o["qta"], q) / q
            q -= min(o["qta"], q); usd *= 1 - f; eur *= 1 - f
    if not n:
        return None
    return {"azioni": q, "carico_usd": usd, "carico_eur": eur, "fx_medio": usd / eur if eur else None, "operazioni": n}


def posizione_anno_cambio(anno, fx):
    """Dove sta il cambio di oggi nel suo anno: percentile midrank (come dgPercentile), minimo e massimo con la loro
    data, variazione su un mese di osservazioni (21) e sull'anno. Sotto MIN_ANNO_CAMBIO osservazioni nessun percentile."""
    oss = sorted((d, v) for d, v in (anno or []) if d and isinstance(v, (int, float)))
    if len(oss) < 2 or not fx:
        return None
    vv = [v for _d, v in oss]
    out = {"n": len(oss), "dal": oss[0][0], "al": oss[-1][0],
           "minimo": min(oss, key=lambda x: (x[1], x[0])), "massimo": max(oss, key=lambda x: (x[1], x[0])),
           "mese": (fx / oss[-22][1] - 1) * 100 if len(oss) >= 22 else None, "anno": (fx / oss[0][1] - 1) * 100}
    if len(oss) >= MIN_ANNO_CAMBIO:
        sotto, pari = sum(v < fx for v in vv), sum(v == fx for v in vv)
        out["percentile"] = int((sotto + pari / 2) / len(vv) * 100 + 0.5)
    return out


def incasso_eur(azioni, prezzo, fx, commissione_usd=0.0, scarto=SCARTO_CAMBIO):
    """v544 — gli euro che una vendita rende: i dollari al netto della commissione, convertiti al cambio PIU' lo
    scarto (vendendo dollari la banca ne chiede di piu' per ogni euro)."""
    return (azioni * prezzo - (commissione_usd or 0.0)) / (fx + scarto)


def pareggio_usd(costo_eur, azioni, fx, commissione_usd=0.0, scarto=SCARTO_CAMBIO):
    """v544 — il prezzo in dollari a cui la vendita restituisce `costo_eur`: l'inversa di incasso_eur (v161)."""
    return (costo_eur * (fx + scarto) + (commissione_usd or 0.0)) / azioni


def cambio_acquisto(prezzo, fx, commissione_usd=0.0, unita_eur=None, scarto=SCARTO_CAMBIO, stop=None, obiettivo=None):
    """v544 — l'acquisto di UN'UNITA' di calcolo (rotazione.UNITA_EUR: aritmetica, non una quantita' consigliata)
    visto in EURO: le azioni che l'unita' compra al cambio MENO lo scarto (comprando dollari la banca ne da' meno per
    ogni euro), il costo e il carico per azione con la commissione dentro, e il prezzo di PAREGGIO IN EURO — a che
    prezzo in dollari la vendita restituisce gli euro spesi — a cambio fermo e negli scenari dichiarati. None senza
    cambio: un carico in euro costruito su un cambio che non c'e' e' un altro carico."""
    import rotazione
    u = unita_eur or rotazione.UNITA_EUR
    if not fx or not prezzo or fx <= scarto:
        return None
    c = commissione_usd or 0.0
    n = int((u * (fx - scarto) - c) // prezzo)
    if n <= 0:
        return {"azioni": 0, "unita_eur": u, "prezzo": prezzo}
    costo = (n * prezzo + c) / (fx - scarto)
    out = {"azioni": n, "unita_eur": u, "prezzo": prezzo, "fx": fx, "costo_eur": costo, "carico_eur": costo / n,
           "nudo_eur": prezzo / fx,
           "scenari": [{"pct": s, "fx": fx * (1 + s / 100), "pareggio": pareggio_usd(costo, n, fx * (1 + s / 100), c, scarto)}
                       for s in SCENARI_CAMBIO_PCT],
           "un_pct": incasso_eur(n, prezzo, fx * (1 + EFFETTO_CAMBIO_PCT / 100), c, scarto) - incasso_eur(n, prezzo, fx, c, scarto)}
    for nome, liv in (("stop", stop), ("obiettivo", obiettivo)):
        if liv:
            out[nome] = {"prezzo": liv, "eur": incasso_eur(n, liv, fx, c, scarto) - costo}
    return out


def cambio_vendita(tk, prezzo, azioni, coperta, fx, commissione_usd=0.0, scarto=SCARTO_CAMBIO):
    """v544 — la vendita di `azioni` di una posizione vista in EURO. `coperta` e' la voce di cambio_libro per il nome
    (il carico in euro del broker o del registro: la stessa derivazione del blocco del libro, v161), presa in
    proporzione se la vendita e' parziale (costo medio ponderato). Il risultato e' un'identita': prezzo + cambio +
    commissione e scarto. L'imposta e' sulla plusvalenza IN EURO."""
    import conseguenze
    c = commissione_usd or 0.0
    k = azioni / coperta["azioni"]
    carico_eur, carico_usd = coperta["carico_eur"] * k, coperta["carico_usd"] * k
    lordo = azioni * prezzo / fx
    inc = incasso_eur(azioni, prezzo, fx, c, scarto)
    prezzo_eur = (azioni * prezzo - carico_usd) / fx
    pnl = inc - carico_eur
    return {"tk": tk, "prezzo": prezzo, "azioni": azioni, "di": coperta["azioni"], "carico_eur": carico_eur,
            "carico_usd": carico_usd, "fx_carico": coperta.get("fx_carico"), "fonte": coperta.get("fonte"), "fx": fx,
            "incasso_eur": inc, "pnl_eur": pnl, "effetto_prezzo": prezzo_eur,
            "effetto_cambio": lordo - carico_eur - prezzo_eur, "costi": inc - lordo,
            "imposta": pnl * conseguenze.ALIQUOTA if pnl > 0 else 0.0, "aliquota": conseguenze.ALIQUOTA,
            "pareggio_usd": carico_usd / azioni, "pareggio_eur": pareggio_usd(carico_eur, azioni, fx, c, scarto),
            "scenari": [{"pct": s, "fx": fx * (1 + s / 100),
                         "pnl_eur": incasso_eur(azioni, prezzo, fx * (1 + s / 100), c, scarto) - carico_eur}
                        for s in SCENARI_CAMBIO_PCT if s]}


def _testa_cambio(cg):
    return (f"EUR/USD {_it(cg['fx'], 4)} ({cg.get('fonte') or 'fonte n.d.'}) · scarto della banca {_it(SCARTO_CAMBIO, 4)} "
            "per euro a ogni conversione · commissione "
            + (f"{_it(cg['commissione_usd'], 2)} $ per ordine" if cg.get("commissione_usd") is not None
               else "NON scritta nel libro: il conto e' senza commissione")
            + " (LIBRO.md §1decies, §1terdecies)")


def _riga_anno_cambio(cg):
    a = posizione_anno_cambio(cg.get("anno"), cg.get("fx"))
    if not a:
        return "  la storia del cambio non e' in questo giro (la BCE non letta): vale il solo valore di oggi"
    return (f"  nell'anno della BCE: minimo {_it(a['minimo'][1], 4)} il {_data_it(a['minimo'][0])}, massimo "
            f"{_it(a['massimo'][1], 4)} il {_data_it(a['massimo'][0])}"
            + (f" · percentile di oggi nell'anno: {a['percentile']} su 100" if a.get("percentile") is not None else "")
            + " — piu' in basso sta l'euro, piu' euro costa ogni dollaro comprato e piu' ne rende ogni dollaro venduto")


def righe_cambio_acquisto(a, tk, prezzo, cg):
    """La resa dell'acquisto in euro: fatti e aritmetica dell'unita', nessun consiglio (il cambio non si prevede)."""
    testa = f"IL CAMBIO NELL'ACQUISTO (v544) — {tk} a {_it(prezzo, 2)} $"
    if not a:
        return [testa + ": cambio NON letto in questo giro (ne' la BCE ne' la pipeline) — il carico in euro e il "
                "pareggio non si calcolano: il dato che manca, non un cambio neutro"]
    L = [testa + " · " + _testa_cambio(cg), _riga_anno_cambio(cg)]
    if not a["azioni"]:
        return L + [f"  un'unita' da {_it(a['unita_eur'], 0)} € non compra un'azione a questo prezzo: nessun conto"]
    L.append(f"  un'unita' da {_it(a['unita_eur'], 0)} € (unita' di calcolo, non una quantita' consigliata): {a['azioni']} "
             f"azioni · costo {_it(a['costo_eur'], 2)} € · CARICO {_it(a['carico_eur'], 2)} € per azione — "
             f"{_it(a['nudo_eur'], 2)} € il prezzo al cambio di riferimento, {_it(a['carico_eur'] - a['nudo_eur'], 2)} € "
             "commissione e scarto")
    fermo = next(s for s in a["scenari"] if s["pct"] == 0)
    L.append("  PAREGGIO IN EURO alla vendita (commissione e scarto d'uscita compresi): a cambio fermo "
             f"{_it(fermo['pareggio'], 2)} $ ({_sg((fermo['pareggio'] / a['prezzo'] - 1) * 100, 1)}% sul prezzo) · "
             + " · ".join(f"euro {_sg(s['pct'], 0)}% ({_it(s['fx'], 4)}) {_it(s['pareggio'], 2)} $"
                          for s in a["scenari"] if s["pct"])
             + " — unita' di lettura, non previsioni: un euro piu' forte alza il prezzo che serve per riavere gli euro spesi")
    L.append("  a cambio fermo, sull'unita': "
             + " · ".join([f"{nome} {_it(a[k]['prezzo'], 2)} $ → {_sg(a[k]['eur'], 0)} €"
                           for k, nome in (("stop", "allo stop"), ("obiettivo", "all'obiettivo")) if a.get(k)]
                          + [f"ogni {_it(EFFETTO_CAMBIO_PCT, 0)}% di euro piu' forte {_sg(a['un_pct'], 0)} €"]))
    return L


def righe_cambio_vendita(v, cg):
    """La resa della vendita in euro. Un nome senza carico in euro o un cambio non letto si dichiarano."""
    testa = f"IL CAMBIO NELLA VENDITA (v544) — {v['tk']}" + (f" a {_it(v['prezzo'], 2)} $" if v.get("prezzo") else "")
    if v.get("errore"):
        return [testa + ": " + v["errore"]]
    L = [testa + f" · {_it(v['azioni'], 0)} azioni" + (f" su {_it(v['di'], 0)}" if v["azioni"] != v["di"] else "")
         + " · " + _testa_cambio(cg), _riga_anno_cambio(cg)]
    L.append(f"  carico {_it(v['carico_usd'], 0)} $ a EUR/USD {_it(v['fx_carico'], 4)} = {_it(v['carico_eur'], 0)} € ("
             + ("fotografia del broker: la base fiscale" if v.get("fonte") == "broker" else "registro delle operazioni")
             + f") → incasso netto {_it(v['incasso_eur'], 0)} € · IN EURO {_sg(v['pnl_eur'], 0)} € = prezzo "
             f"{_sg(v['effetto_prezzo'], 0)} € + cambio {_sg(v['effetto_cambio'], 0)} € + commissione e scarto "
             f"{_sg(v['costi'], 0)} €"
             + (f" · imposta sulla plusvalenza in euro ~{_it(v['imposta'], 0)} € al {_it(v['aliquota'] * 100, 0)}%: "
                f"restano {_it(v['incasso_eur'] - v['imposta'], 0)} €" if v["imposta"]
                else " · in euro e' una minusvalenza: nessuna imposta"))
    L.append(f"  PAREGGIO: in dollari al prezzo medio, {_it(v['pareggio_usd'], 2)} $ · IN EURO a {_it(v['pareggio_eur'], 2)} $ "
             f"al cambio di oggi, commissione e scarto compresi — fra i due c'e' il cambio: carico a {_it(v['fx_carico'], 4)}, "
             f"oggi {_it(v['fx'], 4)}")
    L.append("  se il cambio si muove prima della vendita, a prezzo fermo: "
             + " · ".join(f"euro {_sg(s['pct'], 0)}% ({_it(s['fx'], 4)}) → {_sg(s['pnl_eur'], 0)} €" for s in v["scenari"])
             + " — unita' di lettura, non previsioni")
    L.append("  ⚠ stima: il cambio vero e' quello della banca al momento dell'eseguito, e il conto fiscale lo fa il broker")
    return L


def cambio_libro(operazioni, qty, px, fx, fonte_fx, anno=None, cassa_eur=None, obbligazioni_eur=0.0, broker=None,
                 pmc=None, commissione_usd=None):
    """Il blocco CAMBIO EURO/DOLLARO: quanta parte del patrimonio e' in dollari, cosa fa un 1% del cambio, dove sta il
    cambio nel suo anno, e per le posizioni col carico in euro dal registro il risultato in euro scomposto in effetto
    del prezzo ed effetto del cambio, con la plusvalenza imponibile. Senza cambio None: un patrimonio con l'azionario
    in dollari sommato agli euro e' la classe v432."""
    if not fx:
        return None
    import conseguenze
    usd = sum(qty[t] * px[t] for t in qty if px.get(t))
    eur = usd / fx
    pat = eur + (cassa_eur or 0.0) + (obbligazioni_eur or 0.0)
    k = EFFETTO_CAMBIO_PCT / 100
    out = {"fx": fx, "fonte": fonte_fx, "usd": usd, "eur": eur, "quota": eur / pat if pat else None,
           "euro_piu_forte": eur * (1 / (1 + k) - 1), "euro_piu_debole": eur * (1 / (1 - k) - 1),
           "anno": posizione_anno_cambio(anno, fx), "coperte": [], "senza": [], "parziali": [], "illeggibili": [],
           "aliquota": conseguenze.ALIQUOTA, "registro": operazioni is not None,
           "fotografia": (broker or {}).get("fotografia"), "superati": []}
    for t in sorted(qty):
        # v520 — prima il carico in euro del BROKER (la base fiscale, LIBRO.md §1duodecies), se la fotografia e'
        #   successiva all'ultima operazione sul nome; altrimenti il registro col suo cambio (§1decies)
        b = carico_broker(broker, operazioni, t)
        if b and "superato" in b:
            out["superati"].append((t, b["superato"]))
        if b and "carico_eur" in b and (pmc or {}).get(t) and px.get(t):
            usd = qty[t] * pmc[t]
            val = qty[t] * px[t] / fx
            pnl = val - b["carico_eur"]
            prezzo = (qty[t] * px[t] - usd) / fx
            out["coperte"].append({"tk": t, "azioni": qty[t], "carico_eur": b["carico_eur"], "carico_usd": usd,
                                   "fx_carico": usd / b["carico_eur"] if b["carico_eur"] else None, "valore_eur": val,
                                   "pnl_eur": pnl, "effetto_prezzo": prezzo, "effetto_cambio": pnl - prezzo,
                                   "imposta": pnl * conseguenze.ALIQUOTA if pnl > 0 else 0.0, "fonte": "broker"})
            continue
        c = carico_in_euro(operazioni, t)
        if c is None:
            out["senza"].append(t)
        elif "illeggibile" in c:
            out["illeggibili"].append((t, c["illeggibile"]))
        elif abs(c["azioni"] - qty[t]) > 1e-6:
            out["parziali"].append((t, c["azioni"], qty[t]))
        elif px.get(t):
            val = qty[t] * px[t] / fx
            pnl = val - c["carico_eur"]
            prezzo = qty[t] * px[t] / fx - c["carico_usd"] / fx
            out["coperte"].append({"tk": t, "azioni": qty[t], "carico_eur": c["carico_eur"], "carico_usd": c["carico_usd"],
                                   "fx_carico": c["fx_medio"], "valore_eur": val, "pnl_eur": pnl, "effetto_prezzo": prezzo,
                                   "effetto_cambio": pnl - prezzo,
                                   "imposta": pnl * conseguenze.ALIQUOTA if pnl > 0 else 0.0, "fonte": "registro"})
    cc = out["coperte"]
    for x in cc:      # v544 — a che prezzo in dollari la vendita di oggi restituisce il carico in euro
        x["pareggio_eur"] = pareggio_usd(x["carico_eur"], x["azioni"], fx, commissione_usd)
    if cc:
        out["totale"] = {"n": len(cc), "pnl_eur": sum(x["pnl_eur"] for x in cc),
                         "effetto_prezzo": sum(x["effetto_prezzo"] for x in cc),
                         "effetto_cambio": sum(x["effetto_cambio"] for x in cc),
                         "plus": sum(x["pnl_eur"] for x in cc if x["pnl_eur"] > 0),
                         "minus": sum(x["pnl_eur"] for x in cc if x["pnl_eur"] < 0),
                         "imposta": sum(x["imposta"] for x in cc)}
    return out


def righe_cambio(c):
    """La resa del blocco: fatti in euro, nessun consiglio (il cambio non si prevede qui)."""
    if not c:
        return ["CAMBIO EURO/DOLLARO: nessun cambio disponibile in questo giro (ne' la BCE ne' la pipeline): l'esposizione "
                "al dollaro in euro non si calcola — il dato che manca, non un valore nullo"]
    a = c.get("anno")
    L = [f"CAMBIO EURO/DOLLARO (v516) — EUR/USD {_it(c['fx'], 4)} ({c['fonte']})"]
    if a:
        pz = [f"nell'anno di osservazioni della BCE ({a['n']}, dal {_data_it(a['dal'])}): minimo {_it(a['minimo'][1], 4)} "
              f"il {_data_it(a['minimo'][0])}, massimo {_it(a['massimo'][1], 4)} il {_data_it(a['massimo'][0])}"]
        if a.get("percentile") is not None:
            pz.append(f"oggi al {a['percentile']}° percentile")
        if a.get("mese") is not None:
            pz.append(f"{_sg(a['mese'], 1)}% in un mese")
        pz.append(f"{_sg(a['anno'], 1)}% sull'anno")
        L.append("  " + " · ".join(pz) + " — un euro piu' forte rende meno euro per ogni dollaro, e viceversa")
    else:
        L.append("  la storia del cambio non e' in questo giro (la BCE non letta: vale il solo valore di oggi)")
    L.append(f"  in dollari: l'azionario, {_it(c['usd'], 0)} $ = {_it(c['eur'], 0)} €"
             + (f", {art('il', _it(c['quota'] * 100, 1) + '%')} del patrimonio" if c.get("quota") is not None else "")
             + f" · se l'euro sale {art('del', _it(EFFETTO_CAMBIO_PCT, 0) + '%')} sul dollaro, a prezzi fermi "
             f"{_sg(c['euro_piu_forte'], 0)} €; se scende {art('del', _it(EFFETTO_CAMBIO_PCT, 0) + '%')}, "
             f"{_sg(c['euro_piu_debole'], 0)} € (unita' di lettura, non una previsione)")
    if not c.get("registro"):
        L.append("  ⚠ il registro delle operazioni col cambio (LIBRO.md §1decies) e' ASSENTE: nessun carico in euro")
        return L
    for x in c["coperte"]:
        L.append(f"  {x['tk']:5} carico {_it(x['carico_usd'], 0)} $ a EUR/USD {_it(x['fx_carico'], 4)}"
                 + (" (cambio effettivo del broker, commissioni comprese)" if x.get("fonte") == "broker" else "")
                 + f" = {_it(x['carico_eur'], 0)} € (pareggio in euro a {_it(x['pareggio_eur'], 2)} $) · oggi "
                 f"{_it(x['valore_eur'], 0)} € · in euro {_sg(x['pnl_eur'], 0)} € = "
                 f"prezzo {_sg(x['effetto_prezzo'], 0)} € + cambio {_sg(x['effetto_cambio'], 0)} €"
                 + (f" · se si vendesse oggi, imposta sulla plusvalenza in euro {_it(x['imposta'], 0)} € al "
                    f"{_it(c['aliquota'] * 100, 0)}%"
                    if x["imposta"] else (" · in euro e' una minusvalenza" if x["pnl_eur"] < 0 else "")))
    t = c.get("totale")
    if t and t["n"] > 1:
        L.append(f"  totale delle {t['n']} posizioni col carico in euro: {_sg(t['pnl_eur'], 0)} € = prezzo "
                 f"{_sg(t['effetto_prezzo'], 0)} € + cambio {_sg(t['effetto_cambio'], 0)} € · plusvalenze latenti "
                 f"{_sg(t['plus'], 0)} € (imposta se si vendessero oggi ~{_it(t['imposta'], 0)} € al "
                 f"{_it(c['aliquota'] * 100, 0)}%) · minusvalenze latenti {_sg(t['minus'], 0)} € (compensano plusvalenze: "
                 "nel regime amministrato entro i quattro anni successivi — una regola fiscale, non un consiglio)")
    if any(x.get("fonte") == "broker" for x in c["coperte"]):
        L.append(f"  carico in euro DAL BROKER (LIBRO.md §1duodecies, fotografia del {_data_it(str(c.get('fotografia'))[:10])} "
                 f"alle {str(c.get('fotografia'))[11:16]}): controvalore meno profitto — la base FISCALE, commissioni "
                 "d'acquisto e margine di cambio compresi, quindi l'«effetto del cambio» li porta dentro; vale fino alla "
                 "prossima operazione sul nome, e il valore di oggi usa il riferimento BCE")
    if any(x.get("fonte") == "registro" for x in c["coperte"]):
        L.append("  ⚠ il carico usa il cambio annotato nel registro: quello APPLICATO dal broker quando il CEO lo dichiara, "
                 "altrimenti il riferimento BCE della seduta, che dal cambio del broker differisce per il suo margine; "
                 "il conto fiscale definitivo lo fa il broker, commissioni comprese")
    if c.get("superati"):
        L.append("  ⚠ fotografia del broker SUPERATA da un'operazione successiva: " + " · ".join(
            f"{t} ({_data_it(d)})" for t, d in c["superati"]) + " — per questi vale il registro, o serve una fotografia nuova")
    if c["parziali"]:
        L.append("  carico in euro solo in parte nel registro: " + " · ".join(
            f"{t} {_it(q, 0)} azioni su {_it(n, 0)}" for t, q, n in c["parziali"]) + " — risultato in euro non calcolabile")
    if c["illeggibili"]:
        L.append("  ⚠ righe del registro illeggibili: " + " · ".join(f"{t} ({r})" for t, r in c["illeggibili"]))
    if c["senza"]:
        L.append(f"  senza carico in euro (ne' nella fotografia del broker ne' nel registro col cambio): {', '.join(c['senza'])}"
                 " — il risultato in euro e l'imposta li calcola il broker col cambio di ogni acquisto; qui valgono i dollari")
    return L


def roi_conto(broker, qty, pmc, fx, cassa_eur=None):
    """v520 — il ROI del conto dalla fotografia del broker (richiesta del CEO del 31/10/2026, «2 si»): il guadagno sul
    carico delle posizioni APERTE in euro e in dollari, come il broker li dichiara; quanto di quello in euro viene dai
    prezzi e quanto dal cambio (e dalle commissioni) col carico in dollari del LIBRO, che si confronta con quello del
    broker; le operazioni chiuse registrate con imposte; e il ROI dall'inizio del conto dichiarato NON calcolabile finche'
    mancano i versamenti netti (v396). None se la sezione manca."""
    if broker is None:
        return None
    tot = (broker.get("totali") or {})
    ti, tu, te = tot.get("titoli") or {}, tot.get("usd") or {}, tot.get("eur") or {}
    out = {"fotografia": broker.get("fotografia"), "fx": fx, "chiuse": broker.get("chiuse") or [],
           "mancanti": sorted(t for t in qty if t not in (broker.get("righe") or {}))}
    if ti.get("controvalore_eur") is not None and ti.get("profitto") is not None:
        car = ti["controvalore_eur"] - ti["profitto"]
        out["titoli"] = {"controvalore": ti["controvalore_eur"], "profitto": ti["profitto"], "carico": car,
                         "pct_calcolato": ti["profitto"] / car * 100 if car > 0 else None, "pct_broker": ti.get("pct")}
    # le azioni sono tutte in dollari, le obbligazioni in euro: il profitto in euro delle azioni e' il totale meno
    #   quello in euro (il BTP) — due numeri che il broker stampa, non una stima
    if out.get("titoli") and te.get("profitto") is not None:
        out["profitto_azioni_eur"] = out["titoli"]["profitto"] - te["profitto"]
    if tu.get("profitto") is not None and tu.get("pct"):
        cu = tu["profitto"] / (tu["pct"] / 100)
        libro = sum(qty[t] * pmc[t] for t in qty if (pmc or {}).get(t) is not None)
        out["usd"] = {"profitto": tu["profitto"], "pct": tu["pct"], "carico_broker": cu, "carico_libro": libro,
                      "scarto_pct": (libro / cu - 1) * 100 if cu else None}
        btp = (broker.get("righe") or {}).get("BTP-V28") or {}
        if out.get("titoli") and btp.get("controvalore_eur") is not None and btp.get("profitto") is not None and fx:
            car_eur = out["titoli"]["carico"] - (btp["controvalore_eur"] - btp["profitto"])
            out["azioni"] = {"carico_eur": car_eur, "fx_medio": libro / car_eur if car_eur else None,
                             "effetto_prezzo": tu["profitto"] / fx, "effetto_cambio": libro / fx - car_eur}
    ch = out["chiuse"]
    out["chiuse_tot"] = ({"n": len(ch), "plus": sum(x["plus_eur"] or 0 for x in ch),
                          "imposte": sum(x["imposte_eur"] or 0 for x in ch),
                          "dal": min(x["valuta"] for x in ch if x.get("valuta")),
                          "al": max(x["valuta"] for x in ch if x.get("valuta"))} if ch else None)
    out["cassa_eur"] = cassa_eur
    return out


def righe_roi(r):
    """La resa del blocco ROI DEL CONTO: fatti del broker, coi loro denominatori, e cio' che manca nominato."""
    if r is None:
        return ["ROI DEL CONTO (v520): sezione IL CONTO DAL BROKER assente in LIBRO.md — il ROI in euro non si calcola "
                "(il dato che manca, non un rendimento nullo)"]
    foto = str(r.get("fotografia") or "")
    L = [f"ROI DEL CONTO (v520, richiesta del CEO del 31/10/2026) — dalla fotografia del broker del "
         f"{_data_it(foto[:10])} alle {foto[11:16] or 'n.d.'} (LIBRO.md §1duodecies): i profitti cambiano coi prezzi, i "
         "carichi in euro solo con un'operazione"]
    t = r.get("titoli")
    if t:
        L.append(f"  posizioni APERTE (azioni e BTP): carico {_it(t['carico'], 0)} € → controvalore "
                 f"{_it(t['controvalore'], 0)} € · {_sg(t['profitto'], 0)} € = {_sg(t['pct_calcolato'], 2)}% sul carico"
                 + (f" (il broker stampa {_sg(t['pct_broker'], 2)}%: la sua percentuale usa una base che non pubblica)"
                    if t.get("pct_broker") is not None and t.get("pct_calcolato") is not None
                    and abs(t["pct_broker"] - t["pct_calcolato"]) >= 0.01 else ""))
    u = r.get("usd")
    if u:
        L.append(f"  azioni in dollari: carico {_it(u['carico_broker'], 0)} $ (ricavato dal {_sg(u['pct'], 2)}% del broker) "
                 f"→ {_sg(u['profitto'], 0)} $ · il carico del libro (quantita' × prezzo medio di §1) e' "
                 f"{_it(u['carico_libro'], 0)} $: "
                 + ("coincidono" if u.get("scarto_pct") is not None and abs(u["scarto_pct"]) < 0.05 else
                    f"scarto {_sg(u.get('scarto_pct'), 2)}% — un prezzo medio di §1 non e' quello del broker"))
    a = r.get("azioni")
    if a and r.get("profitto_azioni_eur") is not None:
        L.append(f"  azioni in euro: {_sg(r['profitto_azioni_eur'], 0)} € sul carico fiscale di {_it(a['carico_eur'], 0)} € · "
                 f"dai prezzi ~{_sg(a['effetto_prezzo'], 0)} €, dal cambio e dalle commissioni ~{_sg(a['effetto_cambio'], 0)} € "
                 f"(cambio medio d'acquisto {_it(a['fx_medio'], 4)}, oggi {_it(r['fx'], 4)}: un euro piu' debole di "
                 "quello d'acquisto aggiunge, uno piu' forte toglie)")
    c = r.get("chiuse_tot")
    if c:
        L.append(f"  operazioni CHIUSE registrate (storico del broker, valuta dal {_data_it(c['dal'])} al "
                 f"{_data_it(c['al'])}): {c['n']} · plusvalenze {_sg(c['plus'], 2)} € · imposte {_it(c['imposte'], 2)} € · "
                 f"nette {_sg(c['plus'] - c['imposte'], 2)} € — "
                 + " · ".join(f"{x['tk']} {_data_it(x['valuta'])} {_sg(x['plus_eur'], 2)} €" for x in r["chiuse"]))
    else:
        L.append("  operazioni CHIUSE: nessuna registrata in LIBRO.md §1duodecies")
    if r.get("mancanti"):
        L.append(f"  ⚠ non nella fotografia del broker: {', '.join(r['mancanti'])} — il loro carico in euro non c'e'")
    L.append("  ⚠ ROI DALL'INIZIO DEL CONTO: NON CALCOLABILE — servono i versamenti netti dall'apertura (e i prelievi). "
             "Il guadagno sul carico conta le sole posizioni APERTE: non le vendite passate non registrate, non la "
             "liquidita', non cedole e dividendi incassati · il rendimento ponderato per il tempo dal 09/10/2026 e' nel "
             "REGISTRO DELLA PERFORMANCE")
    return L


# ══ v523 — IL RENDIMENTO DEL DEPOSITO TITOLI DAI RENDICONTI DEL BROKER (LIBRO.md §1terdecies) ═══════════════════════
#   Il CEO, 31/10/2026: *"Scegli tu le soluzioni. Allego documenti ma non aggiornatissimi"* — il rendiconto del
#   deposito al 30/09/2026. I versamenti del conto restano ignoti (il ROI dall'inizio non si calcola), ma fra due
#   rendiconti il rendimento del capitale INVESTITO si misura senza: valori d'inizio e di fine come il broker li stampa,
#   ogni acquisto e vendita pesato per i giorni in cui e' rimasto nel deposito (Dietz modificato).
RENDICONTO_SOMMA_TOLLERANZA = 0.05       # euro: la tabella deve sommare al totale che il rendiconto dichiara


def leggi_rendiconti(testo=None):
    """v523 — la sezione RENDICONTO TRIMESTRALE di LIBRO.md (§1terdecies): {"rendiconti": [...], "commissione_usd"}.
    Ogni rendiconto: inizio, fine, data di produzione, valori d'inizio e di fine di ogni titolo come il broker li stampa,
    ratei del BTP, conto corrente, bollo, cedole e movimenti. None = sezione ASSENTE (v389, v406); si legge solo dentro
    il proprio titolo (v454). Nome e numeri del conto NON si scrivono: il repository e' pubblico."""
    if testo is None:
        testo = testo_libro()
    out, cur, sez, trovata = {"rendiconti": [], "commissione_usd": None}, None, False, False
    for riga in testo.splitlines():
        if riga.startswith("## "):
            sez = "RENDICONTO TRIMESTRALE" in riga.upper()
            trovata = trovata or sez
            continue
        if not sez:
            continue
        m = re.search(r"Commissione per ordine eseguito su NYSE e Nasdaq:\s*\**\s*([0-9]+,[0-9]{2})\s*\$", riga)
        if m:
            out["commissione_usd"] = _num_it(m.group(1))
            continue
        m = re.search(r"\*\*Rendiconto dal (\d{1,2}/\d{1,2}/\d{4}) al (\d{1,2}/\d{1,2}/\d{4})\*\*"
                      r"(?:\s*\(prodotto il (\d{1,2}/\d{1,2}/\d{4})\))?", riga)
        if m:
            cur = {"inizio": _data_iso(m.group(1)), "fine": _data_iso(m.group(2)), "prodotto": _data_iso(m.group(3)),
                   "valori": {}, "movimenti": [], "cedole": [], "ratei": {}, "totale_fine": None, "conto": None,
                   "bollo": None}
            out["rendiconti"].append(cur)
            continue
        if cur is None:
            continue
        m = re.search(r"totale titoli al (\d{1,2}/\d{1,2}/\d{4}):\s*([0-9.]+,[0-9]{2})\s*€", riga)
        if m and _data_iso(m.group(1)) == cur["fine"]:
            cur["totale_fine"] = _num_it(m.group(2))
            continue
        if "ratei del BTP:" in riga:
            for v, d in re.findall(r"([0-9.]+,[0-9]{2})\s*€ al (\d{1,2}/\d{1,2}/\d{4})", riga):
                cur["ratei"][_data_iso(d)] = _num_it(v)
            continue
        m = re.search(r"conto corrente al (\d{1,2}/\d{1,2}/\d{4}):\s*([0-9.]+,[0-9]{2})\s*€", riga)
        if m:
            cur["conto"] = {"data": _data_iso(m.group(1)), "eur": _num_it(m.group(2))}
            continue
        m = re.search(r"imposta di bollo del trimestre:\s*([0-9.]+,[0-9]{2})\s*€", riga)
        if m:
            cur["bollo"] = _num_it(m.group(1))
            continue
        m = re.search(r"cedola del BTP pagata nel trimestre:\s*(\d{1,2}/\d{1,2}/\d{4}),\s*([0-9.]+,[0-9]{2})\s*€ lordi,"
                      r"\s*([0-9.]+,[0-9]{2})\s*€ netti", riga)
        if m:
            cur["cedole"].append({"data": _data_iso(m.group(1)), "lordo": _num_it(m.group(2)),
                                  "netto": _num_it(m.group(3))})
            continue
        if not riga.startswith("|"):
            continue
        celle = [x.strip() for x in riga.strip().strip("|").split("|")]
        if not celle or celle[0] in ("Titolo", "Data", "") or set(celle[0]) <= set("-: "):
            continue
        if len(celle) == 6 and _data_iso(celle[0]):
            cur["movimenti"].append({"data": _data_iso(celle[0]), "tk": celle[1].upper(), "verso": celle[2].lower(),
                                     "azioni": _num_it(celle[3]), "prezzo": _num_it(celle[4]),
                                     "eur": _num_it(celle[5])})
        elif len(celle) == 4:
            cur["valori"][celle[0].upper()] = {"inizio": _num_it(celle[1]), "fine": _num_it(celle[2]),
                                               "fx_carico": _num_it(celle[3])}
    return out if trovata else None


def _alla_data(serie, giorno):
    """(data, valore) dell'ultima osservazione NON successiva a `giorno`: un rendiconto di fine trimestre puo' cadere
    in un giorno senza seduta, e allora vale l'ultima — dichiarata con la sua data. None se non ce n'e'."""
    prima = [(d, v) for d, v in serie if d <= giorno and v is not None]
    return max(prima) if prima else None


def rendimento_rendiconto(r, qqq=None, bce=None, commissione_usd=None):
    """v523 — il rendimento del deposito titoli fra inizio e fine di un rendiconto, a Dietz modificato:
    (V1 − V0 − F) / (V0 + Σ f·(T − t)/T), con V il valore dei titoli piu' i ratei del BTP, F i movimenti (acquisti
    entrano, vendite e cedole escono) e ogni movimento pesato per i giorni che restano. I numeri sono quelli del broker;
    se la tabella non somma al totale che il rendiconto dichiara il rendimento NON si calcola (meglio niente che un
    numero sbagliato, v396). Accanto: il contributo di ogni titolo (la somma e' il guadagno: un'identita', v326), i costi
    che i controvalori non comprendono (bollo; commissioni a `commissione_usd` per ordine, al cambio del movimento), la
    verifica del cambio dei movimenti contro la BCE del giorno, e QQQ in euro sugli stessi giorni (prezzo senza
    dividendi, come il deposito). qqq: [{t, c}] della fonte; bce: [[data, dollari per euro]]."""
    out = {"inizio": r.get("inizio"), "fine": r.get("fine"), "prodotto": r.get("prodotto"), "conto": r.get("conto"),
           "bollo": r.get("bollo")}
    val, ini, fin = r.get("valori") or {}, r.get("inizio"), r.get("fine")
    try:
        d0, d1 = datetime.fromisoformat(ini).date(), datetime.fromisoformat(fin).date()
    except (TypeError, ValueError):
        return {**out, "errore": "date d'inizio e di fine illeggibili"}
    T = (d1 - d0).days
    if not val or T <= 0:
        return {**out, "errore": "nessun valore d'inizio e di fine, o un periodo vuoto"}
    if any(v.get("inizio") is None or v.get("fine") is None for v in val.values()):
        return {**out, "errore": "un valore della tabella e' illeggibile: " + ", ".join(
            t for t, v in val.items() if v.get("inizio") is None or v.get("fine") is None)}
    s0, s1 = sum(v["inizio"] for v in val.values()), sum(v["fine"] for v in val.values())
    tot = r.get("totale_fine")
    if tot is None or abs(s1 - tot) > RENDICONTO_SOMMA_TOLLERANZA:
        return {**out, "errore": f"la tabella somma {_it(s1, 2)} € al {_data_it(fin)} e il rendiconto dichiara "
                                 f"{_it(tot, 2)} €: non quadra, e il rendimento non si calcola"}
    ratei = r.get("ratei") or {}
    rat0, rat1 = ratei.get(ini), ratei.get(fin)
    v0, v1 = s0 + (rat0 or 0.0), s1 + (rat1 or 0.0)
    flussi, fuori, contrib = [], [], {t: v["fine"] - v["inizio"] for t, v in val.items()}
    for m in r.get("movimenti") or []:
        segno = 1 if m.get("verso") == "acquisto" else -1 if m.get("verso") == "vendita" else 0
        if not segno or m.get("eur") is None or not m.get("data") or not (ini < m["data"] <= fin) or m["tk"] not in val:
            fuori.append(m)
            continue
        flussi.append((m["data"], segno * m["eur"]))
        contrib[m["tk"]] -= segno * m["eur"]
    btp = next((t for t in val if t.startswith("BTP")), None)
    for c in r.get("cedole") or []:
        if c.get("netto") is None or not c.get("data") or not (ini < c["data"] <= fin) or btp is None:
            fuori.append(c)
            continue
        flussi.append((c["data"], -c["netto"]))
        contrib[btp] += c["netto"]
    if btp is not None:
        contrib[btp] += (rat1 or 0.0) - (rat0 or 0.0)
    F = sum(f for _, f in flussi)
    W = sum(f * (d1 - datetime.fromisoformat(d).date()).days / T for d, f in flussi)
    guadagno, den = v1 - v0 - F, v0 + W
    if den <= 0:
        return {**out, "errore": "capitale medio nullo o negativo: il rendimento non e' definito"}
    ordini = [m for m in r.get("movimenti") or [] if m not in fuori]
    comm = None
    if commissione_usd is not None:
        fx_mov = [m["azioni"] * m["prezzo"] / m["eur"] for m in ordini if m.get("azioni") and m.get("prezzo") and m["eur"]]
        comm = sum(commissione_usd / f for f in fx_mov) if len(fx_mov) == len(ordini) else None
    costi = (r.get("bollo") or 0.0) + (comm or 0.0)
    out.update({"giorni": T, "v0": v0, "v1": v1, "flussi": F, "pesati": W, "guadagno": guadagno, "capitale": den,
                "rendimento": guadagno / den, "n_movimenti": len(ordini),
                "n_cedole": len([c for c in r.get("cedole") or [] if c not in fuori]), "fuori": fuori,
                "ratei": (rat0, rat1), "contributi": contrib, "commissioni": comm, "commissione_usd": commissione_usd,
                "netto": (guadagno - costi) / den if comm is not None else None})
    # il cambio dei movimenti contro la BCE del giorno (una verifica, non un ingresso del calcolo)
    if bce:
        bm = {d: v for d, v in bce}
        sc = [abs(m["azioni"] * m["prezzo"] / m["eur"] / bm[m["data"]] - 1) for m in ordini
              if m.get("azioni") and m.get("prezzo") and m["eur"] and bm.get(m["data"])]
        out["cambio_verificato"] = {"n": len(sc), "di": len(ordini), "scarto_max": max(sc) if sc else None}
    # QQQ in euro sugli stessi giorni
    q = [(x.get("t"), x.get("c")) for x in (qqq or [])]
    a, b = _alla_data(q, ini), _alla_data(q, fin)
    fa, fb = (_alla_data([tuple(x) for x in bce], ini), _alla_data([tuple(x) for x in bce], fin)) if bce else (None, None)
    if a and b and fa and fb and a[0] < b[0]:
        out["qqq"] = {"da": a, "a": b, "fx_da": fa, "fx_a": fb, "usd": b[1] / a[1] - 1,
                      "eur": (b[1] / fb[1]) / (a[1] / fa[1]) - 1}
    else:
        out["qqq"] = {"errore": "lo storico letto non copre i due giorni" if not (a and b and a[0] < b[0]) else
                      "il cambio BCE dei due giorni non c'e' nella lettura"}
    return out


def rendimenti_rendiconti(rd, qqq=None, bce=None):
    """[rendimento_rendiconto(r) per ogni rendiconto], piu' i trimestri CONTIGUI concatenati (la fine dell'uno e'
    l'inizio dell'altro). None se la sezione manca: il dato che manca, non un rendimento nullo."""
    if rd is None:
        return None
    rs = [rendimento_rendiconto(r, qqq, bce, rd.get("commissione_usd")) for r in rd.get("rendiconti") or []]
    ok = sorted((x for x in rs if "rendimento" in x), key=lambda x: x["inizio"])
    catena = None
    if len(ok) >= 2 and all(ok[i]["inizio"] == ok[i - 1]["fine"] for i in range(1, len(ok))):
        p = 1.0
        for x in ok:
            p *= 1 + x["rendimento"]
        catena = {"inizio": ok[0]["inizio"], "fine": ok[-1]["fine"], "n": len(ok), "rendimento": p - 1}
    return {"rendiconti": rs, "catena": catena, "commissione_usd": rd.get("commissione_usd")}


def righe_rendimento(x):
    """La resa del blocco RENDIMENTO DEL DEPOSITO TITOLI (v523): fatti del broker, coi loro denominatori e i costi
    che i controvalori non comprendono; cio' che manca si nomina."""
    if x is None:
        return ["RENDIMENTO DEL DEPOSITO TITOLI (v523): sezione RENDICONTO TRIMESTRALE assente in LIBRO.md — il "
                "rendimento fra due rendiconti non si calcola (il dato che manca, non un rendimento nullo)"]
    L = ["RENDIMENTO DEL DEPOSITO TITOLI (v523) — dai rendiconti trimestrali del broker (LIBRO.md §1terdecies): il "
         "capitale INVESTITO nei titoli, a Dietz modificato (ogni movimento pesato per i giorni nel deposito), non il conto"]
    if not x["rendiconti"]:
        L.append("  nessun rendiconto registrato in §1terdecies")
    for r in x["rendiconti"]:
        testa = f"  dal {_data_it(r['inizio'])} al {_data_it(r['fine'])}" + (
            f" (rendiconto prodotto il {_data_it(r['prodotto'])})" if r.get("prodotto") else "")
        if r.get("errore"):
            L.append(f"{testa}: ⚠ {r['errore']}")
            continue
        L.append(f"{testa}: {_sg(r['rendimento'] * 100, 2)}% · guadagno {_sg(r['guadagno'], 0)} € su un capitale medio "
                 f"di {_it(r['capitale'], 0)} € · {r['giorni']} giorni, {_conta(r['n_movimenti'], 'movimento', 'movimenti')}"
                 + (f", {_conta(r['n_cedole'], 'cedola', 'cedole')}" if r["n_cedole"] else "")
                 + (" · ⚠ ratei del BTP non dichiarati a una delle due date" if None in r["ratei"] else ""))
        if r.get("commissioni") is not None:
            L.append(f"    fuori dai controvalori del rendiconto: bollo {_it(r.get('bollo') or 0, 2)} € e commissioni "
                     f"~{_it(r['commissioni'], 0)} € ({_conta(r['n_movimenti'], 'ordine', 'ordini')} a "
                     f"{_it(r['commissione_usd'], 2)} $, la commissione misurata) → al netto {_sg(r['netto'] * 100, 2)}%")
        else:
            L.append(f"    fuori dai controvalori: bollo {_it(r.get('bollo') or 0, 2)} € · commissioni NON stimate (manca "
                     "la commissione per ordine in §1terdecies): il rendimento qui sopra e' prima delle commissioni")
        q = r.get("qqq") or {}
        if q.get("errore"):
            L.append(f"    QQQ in euro sugli stessi giorni: n.d. — {q['errore']}")
        else:
            L.append(f"    QQQ in euro sugli stessi giorni (prezzo senza dividendi, come il deposito): {_sg(q['eur'] * 100, 2)}% "
                     f"· in dollari {_sg(q['usd'] * 100, 2)}% ({_it(q['da'][1], 2)} → {_it(q['a'][1], 2)} $; euro "
                     f"{_it(q['fx_da'][1], 4)} → {_it(q['fx_a'][1], 4)})"
                     + (f" · sedute del {_data_it(q['da'][0])} e del {_data_it(q['a'][0])}"
                        if (q["da"][0], q["a"][0]) != (r["inizio"], r["fine"]) else ""))
        cs = sorted(((t, v) for t, v in r["contributi"].items() if round(v) != 0), key=lambda z: -z[1])
        L.append("    da dove viene (contributo in euro, prezzo e cambio insieme; per chi e' entrato o uscito conta il "
                 "tratto tenuto): " + " · ".join(f"{t} {_sg(v, 0)}" for t, v in cs))
        cv = r.get("cambio_verificato")
        if cv and cv.get("n"):
            L.append(f"    ⚠ i controvalori dei movimenti sono al cambio BCE del giorno, non al cambio applicato dal broker "
                     f"(verificato ora: {cv['n']} su {cv['di']}, scarto massimo {_it(cv['scarto_max'] * 100, 3)}%)")
        else:
            L.append("    il cambio dei movimenti non e' verificato: la lettura BCE non copre quei giorni")
        if r.get("fuori"):
            L.append(f"    ⚠ {_conta(len(r['fuori']), 'riga', 'righe')} fuori dal periodo o illeggibili, lasciate fuori dal "
                     "calcolo: " + ", ".join(f"{m.get('tk', 'cedola')} {_data_it(m.get('data'))}" for m in r["fuori"]))
        if r.get("conto"):
            L.append(f"    conto corrente al {_data_it(r['conto']['data'])}: {_it(r['conto']['eur'], 2)} € — il fatto del "
                     "broker sulla liquidita' a quella data (non entra nel rendimento)")
    if x.get("catena"):
        c = x["catena"]
        L.append(f"  concatenati, dal {_data_it(c['inizio'])} al {_data_it(c['fine'])} ({c['n']} rendiconti contigui): "
                 f"{_sg(c['rendimento'] * 100, 2)}%")
    L.append("  ⚠ non nei controvalori: imposte sulle plusvalenze realizzate e dividendi incassati · il ROI dall'inizio "
             "del conto resta NON CALCOLABILE senza i versamenti")
    return L


def nuova_riga(seduta, az, obb, barre, cassa_eur, pat, colore, precedente=None, adesso=None):
    """La riga della seduta CONCLUSA `seduta`. az {tk: quantita'} in dollari, obb {tk: nominale} in
    euro, pat = patrimonio_pipeline(). I prezzi si salvano per le posizioni di oggi E per quelle della
    riga precedente: l'intervallo che finisce qui si calcola con le posizioni di allora (TWR)."""
    fx, fonte_fx, prezzi_eur = pat
    chiusura = lambda tk: next((x["c"] for x in (barre.get(tk) or []) if x["t"] == seduta), None)
    nomi = sorted(set(az) | set((precedente or {}).get("posizioni") or {}))
    nomi_obb = sorted(set(obb) | set((precedente or {}).get("obbligazioni") or {}))
    return {"seduta": seduta, "scritto": (adesso or datetime.now(timezone.utc)).astimezone(timezone.utc)
            .isoformat(timespec="seconds"), "posizioni": dict(az), "prezzi": {tk: chiusura(tk) for tk in nomi},
            "obbligazioni": dict(obb),
            "prezzi_obbligazioni": {tk: {"prezzo": (prezzi_eur.get(tk) or (None, None))[0],
                                         "fonte": (prezzi_eur.get(tk) or (None, "n.d."))[1]} for tk in nomi_obb},
            "qqq": chiusura("QQQ"), "smh": chiusura("SMH"), "eurusd": fx, "fonte_cambio": fonte_fx, "cassa_eur": cassa_eur,
            "semaforo": colore, "versione": 485}


def chiusure_non_confermate(seduta, nomi, barre, adesso=None):
    """v485 — i nomi la cui barra della seduta `seduta` NON e' marcata 'ufficiale' (brief.chiusura_ufficiale),
    quando la seduta e' OGGI a New York: la sera stessa della campana l'ultima barra dello storico puo' non
    essere ancora la chiusura definitiva, e una riga del registro e' un fatto permanente. Per una seduta
    passata lo storico e' gia' definitivo (misurato: v485) e la lista e' vuota. Un nome senza barra quel
    giorno non e' qui: e' un prezzo mancante, che il TWR salta e nomina."""
    import brief
    if not brief.dopo_la_campana(seduta, adesso):
        return []
    out = []
    for tk in nomi:
        b = next((x for x in (barre.get(tk) or []) if x["t"] == seduta), None)
        if b is not None and not b.get("ufficiale"):
            out.append(tk)
    return sorted(out)


def registra(riga, percorso=None, adesso=None):
    """Appende la riga se la sua seduta non c'e' gia' e non e' piu' vecchia dell'ultima. MAI durante
    la seduta: LIBRO.md puo' gia' contenere le operazioni di oggi, e la riga di ieri scritta con le
    posizioni di oggi sarebbe falsa. (scritta, perche')."""
    import analisi
    if analisi.fase(adesso) == "seduta":
        return False, "seduta in corso a New York: il registro si scrive a mercato chiuso"
    righe, _ = leggi_registro(percorso)
    if any(r["seduta"] == riga["seduta"] for r in righe):
        return False, f"seduta {riga['seduta']} già registrata"
    if righe and righe[-1]["seduta"] > riga["seduta"]:
        return False, f"il registro arriva già al {righe[-1]['seduta']}, oltre la seduta {riga['seduta']} dei prezzi letti"
    if not riga.get("qqq"):
        return False, f"chiusura di QQQ del {riga['seduta']} mancante: senza il riferimento la riga non serve"
    p = Path(percorso or REGISTRO)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(riga, ensure_ascii=False, sort_keys=True) + "\n")
    return True, f"seduta {riga['seduta']} registrata"


def intervallo(a, b):
    """Il rendimento fra due righe con le posizioni di A. (rendimenti, None) oppure (None, perche'):
    se manca un prezzo l'intervallo si salta per il libro E per QQQ, cosi' il confronto resta sugli
    stessi giorni. Il patrimonio in euro esce solo se c'e' il cambio a entrambi i capi."""
    pos = a.get("posizioni") or {}
    manca = [tk for tk in pos if a["prezzi"].get(tk) is None or b["prezzi"].get(tk) is None]
    if not a.get("qqq") or not b.get("qqq"):
        manca.append("QQQ")
    if manca or not pos:
        return None, ("manca il prezzo di " + ", ".join(manca)) if manca else "nessuna posizione all'inizio"
    v0 = sum(q * a["prezzi"][tk] for tk, q in pos.items())
    v1 = sum(q * b["prezzi"][tk] for tk, q in pos.items())
    r = {"libro": v1 / v0 - 1, "qqq": b["qqq"] / a["qqq"] - 1, "smh": (b["smh"] / a["smh"] - 1) if a.get("smh") and b.get("smh") else None, "patrimonio": None, "qqq_eur": None, "smh_eur": None}
    obb = a.get("obbligazioni") or {}
    pa = {tk: (a.get("prezzi_obbligazioni") or {}).get(tk, {}).get("prezzo") for tk in obb}
    pb = {tk: (b.get("prezzi_obbligazioni") or {}).get(tk, {}).get("prezzo") for tk in obb}
    if a.get("eurusd") and b.get("eurusd") and None not in pa.values() and None not in pb.values():
        p0 = patrimonio_eur(v0, a["eurusd"], a.get("cassa_eur"), [(obb[t], pa[t]) for t in obb])["totale"]
        p1 = patrimonio_eur(v1, b["eurusd"], a.get("cassa_eur"), [(obb[t], pb[t]) for t in obb])["totale"]
        r["patrimonio"] = p1 / p0 - 1
        r["qqq_eur"] = (b["qqq"] / b["eurusd"]) / (a["qqq"] / a["eurusd"]) - 1
        if a.get("smh") and b.get("smh"):
            r["smh_eur"] = (b["smh"] / b["eurusd"]) / (a["smh"] / a["eurusd"]) - 1
    return r, None


def twr(righe):
    """Rendimento ponderato per il tempo, catenato riga per riga, del libro e di QQQ sugli STESSI
    intervalli; idem patrimonio e QQQ in euro. Gli intervalli saltati si NOMINANO."""
    cat = {"libro": 1.0, "qqq": 1.0, "smh": 1.0, "patrimonio": 1.0, "qqq_eur": 1.0, "smh_eur": 1.0}
    n_smh = 0
    n_l = n_p = 0
    saltati, ultimo = [], None
    for a, b in zip(righe, righe[1:]):
        r, perche = intervallo(a, b)
        if r is None:
            saltati.append(f"{a['seduta']}→{b['seduta']}: {perche}"); continue
        cat["libro"] *= 1 + r["libro"]; cat["qqq"] *= 1 + r["qqq"]; n_l += 1
        if r.get("smh") is not None:
            cat["smh"] *= 1 + r["smh"]; n_smh += 1
            if r.get("smh_eur") is not None:
                cat["smh_eur"] *= 1 + r["smh_eur"]
        if r["patrimonio"] is not None:
            cat["patrimonio"] *= 1 + r["patrimonio"]; cat["qqq_eur"] *= 1 + r["qqq_eur"]; n_p += 1
        ultimo = {**r, "da": a["seduta"], "a": b["seduta"]}
    return {"righe": len(righe), "dal": righe[0]["seduta"] if righe else None, "al": righe[-1]["seduta"] if righe else None,
            "libro": cat["libro"] - 1 if n_l else None, "qqq": cat["qqq"] - 1 if n_l else None, "smh": cat["smh"] - 1 if n_smh else None, "smh_eur": cat["smh_eur"] - 1 if n_smh else None, "intervalli": n_l, "intervalli_smh": n_smh,
            "patrimonio": cat["patrimonio"] - 1 if n_p else None, "qqq_eur": cat["qqq_eur"] - 1 if n_p else None,
            "intervalli_patrimonio": n_p, "saltati": saltati, "ultimo": ultimo}


def aggiorna_registro(barre, az, obb, cassa_eur, pat, colore, scrivi, adesso=None, percorso=None):
    """Legge il registro, scrive la riga della seduta conclusa se richiesto, e restituisce il confronto."""
    righe, rotte = leggi_registro(percorso)
    esito = None
    if scrivi:
        conc = concluse(barre.get("QQQ") or [], adesso)
        if not conc:
            esito = "non scritto: barre di QQQ assenti"
        else:
            riga = nuova_riga(conc[-1]["t"], az, obb, barre, cassa_eur, pat, colore, righe[-1] if righe else None, adesso)
            manca = chiusure_non_confermate(riga["seduta"], sorted(riga["prezzi"]) + ["QQQ"], barre, adesso)
            if manca:
                # v485 — meglio una riga in meno che una riga sbagliata (istruzione permanente del CEO, v396)
                esito = (f"non scritto: chiusure del {riga['seduta']} non ancora confermate dalla quotazione per "
                         f"{', '.join(manca)} — la sera stessa della campana l'ultima barra dello storico può non essere "
                         "quella definitiva (v485): si riprova più tardi")
            else:
                ok, perche = registra(riga, percorso, adesso)
                esito = ("scritto: " if ok else "non scritto: ") + perche
                if ok:
                    righe, rotte = leggi_registro(percorso)
    return {"twr": twr(righe), "esito": esito, "rotte": rotte,
            "ultime": [{"seduta": r["seduta"], "semaforo": r.get("semaforo")} for r in righe[-5:]]}


def precedente_semaforo(reg, seduta):
    """Il colore dell'ultima riga del registro PRIMA della seduta di oggi."""
    prima = [r for r in (reg or {}).get("ultime") or [] if seduta and r["seduta"] < seduta and r.get("semaforo")]
    return {"seduta": prima[-1]["seduta"], "colore": prima[-1]["semaforo"]} if prima else None


def righe_registro(reg):
    t = reg["twr"]
    if not t["righe"]:
        L = ["REGISTRO DELLA PERFORMANCE contro QQQ: vuoto — la prima riga si scrive a mercato chiuso "
             "(numeri_libro.py --registra, che scripts/analisi.py passa da solo)"]
    elif t["righe"] == 1:
        L = [f"REGISTRO DELLA PERFORMANCE contro QQQ: avviato con la seduta del {t['dal']} — il primo confronto "
             "esce con la riga della seduta successiva"]
    else:
        L = [f"REGISTRO DELLA PERFORMANCE contro QQQ (riferimento scelto dal CEO, LIBRO.md §0) — dal {t['dal']} al "
             f"{t['al']}, {_conta(t['intervalli'], 'intervallo', 'intervalli')}, rendimento ponderato per il tempo"]
        if t["libro"] is not None:
            L.append(f"  libro azionario in dollari {_sg(t['libro'] * 100, 2)}% · QQQ {_sg(t['qqq'] * 100, 2)}% · "
                     f"differenza {_sg((t['libro'] - t['qqq']) * 100, 2)} punti")
        if t["patrimonio"] is not None:
            L.append(f"  patrimonio intero in euro (liquidità e BTP compresi) {_sg(t['patrimonio'] * 100, 2)}% · QQQ in "
                     f"euro {_sg(t['qqq_eur'] * 100, 2)}% · differenza {_sg((t['patrimonio'] - t['qqq_eur']) * 100, 2)} punti"
                     f" ({_conta(t['intervalli_patrimonio'], 'intervallo', 'intervalli')})")
        else:
            L.append("  patrimonio in euro: n.d. — in nessun intervallo c'è il cambio (o il prezzo del BTP) a entrambi i capi")
        u = t["ultimo"]
        if u:
            L.append(f"  ultimo intervallo {u['da']} → {u['a']}: libro {_sg(u['libro'] * 100, 2)}% · QQQ {_sg(u['qqq'] * 100, 2)}%")
        if t["saltati"]:
            L.append(f"  ⚠ {_conta(len(t['saltati']), 'intervallo saltato', 'intervalli saltati')} per il libro E per QQQ (stessi giorni da entrambi i lati): "
                     + "; ".join(t["saltati"]))
        L.append("  ⚠ ogni intervallo usa le posizioni registrate al suo inizio: le operazioni non falsano il confronto · "
                 "dividendi esclusi da entrambi i lati · liquidità contata in euro e costante fra due righe")
    if reg.get("esito"):
        L.append(f"  registro: {reg['esito']}")
    if reg.get("rotte"):
        L.append(f"  ⚠ {_conta(reg['rotte'], 'riga del registro illeggibile', 'righe del registro illeggibili')}: "
                 "escluse dal conto, e lo si dice")
    return L


# ════════════════════════════════════════════════════════════════ v484 — PIANO DI RIDUZIONE E SALVAVITA
# Decisioni del CEO del 14/10/2026, sera, alle domande sulle logiche della tenuta (LIBRO.md §1ter, §1sexies):
#  1 «tra b e c» — il gradino dell'arancione (e del rosso) toglie un terzo dei semiconduttori IN PROPORZIONE
#    AL RISCHIO di ciascuno: una via di mezzo fra il togliere solo MU e AMD e il togliere un terzo di ciascuno.
#    Chi porta piu' rischio di quanto pesa si taglia di piu' di un terzo, chi ne porta meno (oggi NVDA) di
#    meno. Si vende, non ci si copre: il CEO non opera con opzioni o ETF short, per ora.
#  2a — il SALVAVITA: a -30% dal massimo dell'azionario, sul rendimento ponderato per il tempo del registro
#    (vendite, acquisti e depositi non lo falsano), lo stesso gradino, qualunque sia il colore del semaforo.
#  3a — ogni CONFLITTO si decide ai conti successivi, con un ESAME scritto prima e mandato al CEO 7 giorni
#    prima (righe «Esami dei conflitti» di LIBRO.md §1quinquies).
#  4b — il rallentamento della crescita NON e' una prova: proposta respinta, nessun codice.
# Il piano si calcola PRIMA (§1ter: "si decidono PRIMA i segnali e la reazione, poi si esegue senza
# ridiscuterla"): il 14/10 SMH stava l'1,4% sopra la propria media a 50 col credito gia' acceso, cioe' a
# una seduta normale dall'arancione. E' la regola del CEO applicata, non una raccomandazione (v439).
# v486 — 15/10/2026: l'arancione e' arrivato e il CEO non ha eseguito il gradino («non vendi sui ribassi ma
# sui massimi»); alle due domande ha risposto «Solo il salvavita» e «Solo col semaforo acceso». Quindi il
# gradino resta, calcolato ogni giorno, ma si esegue SOLO col salvavita scattato: arancione e rosso no.
# v543 — 14/11/2026: il CEO elimina il salvavita («andiamo in ottica di analisi finanziaria non regole rigide»).
# Il calo dal massimo resta una MISURA; la quota e' solo l'aritmetica di piano_riduzione (che non si stampa piu'
# e da' alla sintesi il peso dei semiconduttori); il -30% e' un LIVELLO DI RIFERIMENTO per le previsioni del
# portafoglio, senza nessuna vendita collegata.
QUOTA_GRADINO = 1 / 3        # «un terzo dei semiconduttori»: aritmetica, non piu' una regola (v543)
SOGLIA_SALVAVITA = -0.30     # livello di riferimento del calo (v543): un gate lo rilegge dal libro
GIORNI_ESAME = 7             # l'esame di un conflitto si manda al CEO la settimana prima dei conti


def semiconduttori_libro(testo=None):
    """L'elenco di LIBRO.md §1ter, riga «**I semiconduttori del libro** (…): MU, NVDA, …». Il settore non
    e' nei dati (la pipeline mette RGTI fra i semiconduttori e SK hynix no, v473): lo dichiara il libro, e
    chi ne resta fuori si NOMINA a ogni analisi (v406). None = riga non trovata, che si dichiara."""
    if testo is None:
        testo = testo_libro()
    i = testo.find("## 1ter")
    if i < 0:
        return None
    j = testo.find("\n## ", i + 1)
    for riga in testo[i:j if j > 0 else len(testo)].splitlines():
        if riga.startswith("**I semiconduttori del libro**") and "):" in riga:
            nomi = [x.strip() for x in riga.split("):", 1)[1].split(".")[0].split(",")]
            return [x for x in nomi if re.fullmatch(r"[A-Z][A-Z0-9\-]*", x)]
    return None


def piano_riduzione(semi, val, qty, px, pmc, mcr, R=None, nomi_R=None, quota=QUOTA_GRADINO):
    """Il gradino dell'arancione e del salvavita: `quota` dei semiconduttori del libro ripartita IN
    PROPORZIONE AL RISCHIO (contributo di Euler, `mcr`). La frazione venduta di un nome e' quota x (sua parte
    del rischio) / (sua parte del valore), fra i semiconduttori di cui il rischio si misura: oltre la quota
    per chi porta piu' rischio di quanto pesa, sotto per chi ne porta meno. Un nome fuori matrice si taglia
    per PESO, dichiarato; un contributo nullo o negativo non si vende (toglierlo non toglie rischio). Mai
    oltre la posizione: l'eccedenza si ripartisce sugli altri, e quella che non trova posto si dichiara.
    Azioni intere, le piu' vicine. R, nomi_R: rendimenti log giornalieri (sedute x nomi) per il rischio in
    dollari prima e dopo; None = non calcolato, e la resa lo dice."""
    import conseguenze
    if semi is None:
        return {"errore": "elenco dei semiconduttori NON trovato in LIBRO.md §1ter"}
    presenti = [t for t in semi if (val.get(t) or 0) > 0]
    out = {"presenti": presenti, "fuori_elenco": [t for t in semi if t not in presenti],
           "fuori_piano": [t for t in val if t not in semi], "quota": quota,
           "totale": sum(val[t] for t in presenti), "libro": sum(val.values())}
    out["obiettivo"] = out["totale"] * quota
    misurati = [t for t in presenti if mcr.get(t) is not None]
    vend = {t: (0.0 if t in misurati else val[t] * quota) for t in presenti}
    attivi = [t for t in misurati if mcr[t] > 0]
    resto = quota * sum(val[t] for t in misurati)
    while attivi and resto > 1e-6:
        s = sum(mcr[t] for t in attivi)
        parti = {t: resto * mcr[t] / s for t in attivi}
        pieni = [t for t in attivi if parti[t] >= val[t] - vend[t] - 1e-9]
        if not pieni:
            for t in attivi:
                vend[t] += parti[t]
            resto = 0.0
            break
        for t in pieni:
            resto -= val[t] - vend[t]
            vend[t] = val[t]
            attivi.remove(t)
    out["non_ripartito"] = resto if resto > 1e-6 else 0.0
    righe = []
    for t in presenti:
        n = qty[t] if vend[t] >= val[t] - 1e-6 else min(qty[t], int(round(vend[t] / px[t])))
        guad = n * (px[t] - pmc[t]) if pmc.get(t) is not None else None
        righe.append({"tk": t, "mcr": mcr.get(t), "peso": val[t] / out["libro"], "teorico": vend[t], "azioni": n,
                      "venduto": n * px[t], "frazione": n / qty[t] if qty[t] else None,
                      "per_peso": t not in misurati, "nullo": t in misurati and mcr[t] <= 0,
                      "imposta": conseguenze.ALIQUOTA * guad if guad is not None and guad > 0 else 0.0,
                      "minus": -guad if guad is not None and guad < 0 else 0.0})
    out["righe"] = righe
    out["venduto"] = sum(r["venduto"] for r in righe)
    out["imposta"] = sum(r["imposta"] for r in righe)
    out["minus"] = sum(r["minus"] for r in righe)
    out["peso_semi_prima"] = out["totale"] / out["libro"] if out["libro"] else None
    out["peso_semi_dopo"] = ((out["totale"] - out["venduto"]) / (out["libro"] - out["venduto"])
                             if out["libro"] > out["venduto"] else None)
    out["rischio"] = None
    if R is not None and nomi_R:
        C = np.atleast_2d(np.cov(np.asarray(R, float), rowvar=False)) * 252
        venduto = {r["tk"]: r["venduto"] for r in righe}
        v0 = np.array([val.get(t, 0.0) for t in nomi_R])
        v1 = np.array([val.get(t, 0.0) - venduto.get(t, 0.0) for t in nomi_R])
        out["rischio"] = {"prima": math.sqrt(float(v0 @ C @ v0)), "dopo": math.sqrt(float(v1 @ C @ v1)),
                          "fuori": [t for t in val if t not in nomi_R]}
    return out


def salvavita(righe, provvisoria=None, soglia=SOGLIA_SALVAVITA):
    """Il calo dell'azionario dal suo massimo sul rendimento ponderato per il tempo del registro: ogni
    intervallo con le posizioni del suo INIZIO (intervallo(), la stessa funzione del confronto con QQQ, v161),
    quindi vendite, acquisti e depositi non lo falsano. provvisoria = la riga della seduta conclusa non ancora
    registrata (nuova_riga, non scritta). Scatta UNA volta per discesa — la data e' la prima seduta oltre la
    soglia dopo l'ultimo massimo — e si riarma col massimo nuovo. Gli intervalli saltati si NOMINANO."""
    rr = list(righe or [])
    if provvisoria and (not rr or provvisoria["seduta"] > rr[-1]["seduta"]):
        rr.append(provvisoria)
    else:
        provvisoria = None
    if len(rr) < 2:
        return {"stato": "non misurabile", "soglia": soglia,
                "perche": "il registro della performance ha meno di due sedute: il calo si misura dalla seconda"}
    liv = picco = 1.0
    massimo, scattato, peggiore, n, saltati = rr[0]["seduta"], None, 0.0, 0, []
    for a, b in zip(rr, rr[1:]):
        r, perche = intervallo(a, b)
        if r is None:
            saltati.append(f"{a['seduta']}→{b['seduta']}: {perche}")
            continue
        liv *= 1 + r["libro"]
        n += 1
        if liv >= picco:
            picco, massimo, scattato = liv, b["seduta"], None
        calo = liv / picco - 1
        peggiore = min(peggiore, calo)
        if calo <= soglia and scattato is None:
            scattato = b["seduta"]
    if not n:
        return {"stato": "non misurabile", "soglia": soglia, "saltati": saltati,
                "perche": "nessun intervallo del registro ha tutti i prezzi"}
    calo = liv / picco - 1
    return {"stato": "misurato", "soglia": soglia, "dal": rr[0]["seduta"], "al": rr[-1]["seduta"], "intervalli": n,
            "massimo": massimo, "calo": calo, "peggiore": peggiore, "scattato_il": scattato,
            "ulteriore": (1 + soglia) / (1 + calo) - 1, "saltati": saltati, "provvisoria": provvisoria is not None}


def righe_salvavita(s):
    """v543 — il calo dal massimo e' una MISURA. Fino al 14/11/2026 era il «salvavita»: a -30% vendeva un terzo dei
    semiconduttori. Il CEO l'ha eliminato («andiamo in ottica di analisi finanziaria non regole rigide»): qui non
    c'e' piu' ne' una soglia che scatta ne' una vendita, in nessuno stato."""
    if not s:
        return []
    testa = "CALO DAL MASSIMO (LIBRO.md §1ter: una misura, nessuna vendita automatica — CEO, 14/11/2026) — "
    if s["stato"] != "misurato":
        return [testa + f"NON MISURABILE: {s['perche']}"]
    L = [testa + f"azionario {_sg(s['calo'] * 100, 2)}% dal massimo del {s['massimo']} · peggior calo dal {s['dal']}: "
         f"{_sg(s['peggiore'] * 100, 2)}%"]
    L.append(f"  misura: rendimento ponderato per il tempo del registro della performance, in dollari, dal {s['dal']} al "
             f"{s['al']} ({_conta(s['intervalli'], 'intervallo', 'intervalli')}"
             + (", l'ultimo fino alla chiusura non ancora registrata" if s["provvisoria"] else "")
             + "): vendite, acquisti e depositi non lo falsano · il massimo si conta dalla prima riga del registro")
    if s["saltati"]:
        L.append(f"  ⚠ {_conta(len(s['saltati']), 'intervallo saltato', 'intervalli saltati')}: " + "; ".join(s["saltati"]))
    return L


def con_scadenze(t, scadenze, esami, finestra=None, adesso=None):
    """Aggiunge a ogni riga della tenuta la prima trimestrale dichiarata dalla fonte e l'esame scritto in
    LIBRO.md §1quinquies (decisione del CEO del 14/10/2026: ogni CONFLITTO si decide ai conti successivi, con
    l'esame scritto prima). Separata da tenuta_posizioni: la tenuta pesa le prove, questa ne fissa la data."""
    if not t or not t.get("righe"):
        return t
    per_tk = {e["tk"]: e for e in (esami or [])}
    for r in t["righe"]:
        r["scadenza"] = (scadenze or {}).get(r["tk"])
        r["esame"] = per_tk.get(r["tk"])
    t["finestra"] = finestra
    t["oggi"] = (adesso or datetime.now(timezone.utc)).date().isoformat()
    t["esami_letti"] = esami is not None
    return t


def testo_scadenza(r, oggi=None, finestra=None):
    """La scadenza di un CONFLITTO: i conti successivi, con l'esame mandato al CEO 7 giorni prima. La data e'
    quella dichiarata dalla fonte, mai proiettata (v396): se cambia, la scadenza si sposta con lei."""
    pre = "scadenza (LIBRO.md §1sexies, decisione del CEO del 14/10/2026): "
    if "scadenza" not in r:
        return pre + "NON calcolata in questo giro"
    es, sc = r.get("esame"), r.get("scadenza")
    if es and es.get("conti") and oggi and es["conti"] <= oggi:
        return pre + (f"conti del {es['conti']} USCITI — l'esame scritto (§1quinquies) si confronta coi risultati, e la "
                      "decisione è del CEO")
    if not sc:
        return pre + (f"nessuna trimestrale dichiarata dalla fonte nei prossimi {finestra or 'n.d.'} giorni: il conflitto "
                      "resta senza data, e lo si dice (non è 'nessuna uscita')"
                      + (" · esame scritto (§1quinquies)" if es else ""))
    s = pre + f"si decide coi conti del {sc['data']} ({sc['giorni']} g{_da_emittente(sc)})"
    if es:
        return s + " · esame scritto (§1quinquies)"
    if sc["giorni"] <= GIORNI_ESAME:
        return s + f" · ⚠ esame DA SCRIVERE ORA e da mandare al CEO: i conti sono entro {GIORNI_ESAME} giorni"
    dal = (datetime.fromisoformat(sc["data"]) - timedelta(days=GIORNI_ESAME)).date().isoformat()
    return s + f" · esame da mandare al CEO dal {dal} (fra {sc['giorni'] - GIORNI_ESAME} g)"


def sintesi(o):
    """Righe compatte per la chat: numeri, non frasi di giudizio."""
    r, b = o["rischio"], o["bench"]
    p = lambda x, d=2: "n.d." if x is None else _sg(x * 100, d) + "%"      # v500 — virgola decimale (v442)
    # v474 — il semaforo per primo: e' la sezione 0 della risposta (FORMATO_ANALISI.md)
    L = (righe_semaforo(o["semaforo"], precedente_semaforo(o.get("registro"), o["semaforo"].get("seduta")), r["mcr"])
         if o.get("semaforo") else [])
    # v543 — subito sotto il semaforo: il calo dal massimo, una misura (LIBRO.md §1ter). Il piano di riduzione
    #   non si stampa piu': era il gradino del salvavita, eliminato dal CEO il 14/11/2026
    if o.get("salvavita"):
        L.extend(righe_salvavita(o["salvavita"]))
    L += [f"Periodo {o['inizio']} -> {o['fine']} ({_conta(o['sedute'], 'seduta', 'sedute')}) · azionario {_it(o['tot_usd'], 0)} $",
         f"Libro {p(o['ret_libro'])} ({_sg(o['pnl_libro'], 0)} $) · QQQ {p(b['QQQ'])} · SMH {p(b['SMH'])} · SPY {p(b['SPY'])} · RSP {p(b['RSP'])}",
         f"21 sedute: libro {p(o['ret_21'],1)} · SMH {p(o['bench_21']['SMH'],1)} · QQQ {p(o['bench_21']['QQQ'],1)}"]
    if o.get("durante"):
        # v519 — chi e' entrato DURANTE il periodo resta fuori dal suo risultato, e si dice cosa ha fatto dall'acquisto
        L.append("  ⚠ entrate DURANTE il periodo, dopo la chiusura del " + _data_it(o["inizio"]) + ": " + ", ".join(
            f"{t} ({_data_it(x['data'])}"
            + (f", dal prezzo d'acquisto {_sg(x['dall_acquisto'], 0)} $)" if x.get("dall_acquisto") is not None
               else ", posizione che c'era gia': il risultato dall'operazione non si separa)")
            for t, x in sorted(o["durante"].items()))
            + " — fuori dal risultato del periodo: alla chiusura d'inizio non erano in portafoglio in quelle quantita' "
              "(LIBRO.md §1decies)")
    if o.get("durante_21"):
        L.append("  ⚠ a 21 sedute fuori anche chi ha un'operazione nella finestra: " + ", ".join(o["durante_21"])
                 + " · le operazioni di prima del 30/10/2026 non sono nel registro, e per quelle il risultato a 21 "
                   "sedute conta le quantita' di oggi")
    if o.get("dopo_seduta"):
        # v516 — chi e' entrato dopo la seduta del blocco si valuta al prezzo di adesso e resta fuori dal periodo
        L.append("  ⚠ operazioni DOPO la seduta del " + _data_it(o["fine"]) + ": " + ", ".join(
            f"{t} ({_data_it(x['data'])}" + (f", valutata al prezzo di adesso, quota del {_data_it(x['quota'])})"
                                             if x.get("quota") else ", senza quota: confronto col carico non fatto)")
            for t, x in sorted(o["dopo_seduta"].items()))
                 + " — la chiusura comune e' di prima dell'operazione: fuori dal risultato del periodo (LIBRO.md §1decies)")
    if o.get("avanti"):
        # v507 — chi ha gia' una barra piu' recente si nomina: «non c'e' nel conto» e «non e' arrivato» si leggono uguali
        L.append(f"  ⚠ seduta comune {o['fine']}: " + ", ".join(f"{t} ({d})" for t, d in sorted(o["avanti"].items()))
                 + " hanno gia' una barra piu' recente nello storico della fonte (a seduta aperta e' quella in "
                 "formazione): il periodo si misura sull'ultima seduta che tutte le serie portano (v186)")
    if o.get("registro"):
        L.extend(righe_registro(o["registro"]))
    L += [f"Vol {_it(r['vol_ann'] * 100, 1)}% · VaR95 {_it(r['var95'] * 100, 2)}% · ES95 {_it(r['es95'] * 100, 2)}% · scommesse eff. {_it(r['scommesse_eff'], 2)}"
         f" su {len(r['mcr'])} nomi (fuori matrice: {', '.join(o['esclusi_matrice']) or 'nessuno'}) · {r['n_sedute']} sedute",
         "Beta libro: " + " · ".join(testo_beta(f, bb, r2, r["n_sedute"]) for f, (bb, r2) in r["beta_libro"].items())]
    for t in sorted(o["titoli"], key=lambda x: -(x["pnl"] or 0)):
        m = r["mcr"].get(t["tk"])
        ris_s = "n.d." if m is None else (_it(m * 100, 1) + "%").rjust(6)
        pnl_s = "n.d." if t["pnl"] is None else f"{_sg(t['pnl'], 0)} $"
        L.append(f"  {t['tk']:5} peso {(_it(t['peso'] * 100, 1) + '%').rjust(6)} rischio {ris_s}  periodo {pnl_s}  "
                 f"vs carico {_sg(t['vs_pmc'] * 100, 0)}%")
    for k, v in o["stress"].items():
        # ⚠ v510 — uno stress costruito su un canale che il libro non segue in modo misurabile e' rumore in dollari:
        #   «Treasury lunghi -8%: -10.922 $ · R² 0,01» si leggeva come una perdita, accanto a un R² che la smentiva
        pav = r2_rumore(r["n_sedute"])
        if pav is not None and v["r2"] is not None and v["r2"] < pav:
            L.append(f"Stress {k}: NON MISURABILE — il libro non segue questo canale in modo misurabile (R² "
                     f"{_it(v['r2'], 2)}, sotto il rumore {_it(pav, 3)} su {r['n_sedute']} sedute): un importo in dollari "
                     "su quel beta sarebbe rumore")
            continue
        L.append(f"Stress {k}: {_sg(v['pnl'], 0)} $ ({_sg(v['pct'] * 100, 1)}%) · R² {_it(v['r2'], 2)}")
    if o["esclusi_matrice"]:
        L.append(f"(stress: {', '.join(o['esclusi_matrice'])} senza storia sufficiente, propagati col beta del libro)")
    if o.get("attesa"):
        L.extend(righe_attesa(o["attesa"]))
    if "cambio" in o:                     # v516
        L.extend(righe_cambio(o["cambio"]))
    if "conto" in o:                      # v520
        L.extend(righe_roi(o["conto"]))
    if "rendiconti" in o:                 # v523
        L.extend(righe_rendimento(o["rendiconti"]))
    if "decisioni" in o:
        L.extend(righe_decisioni(o["decisioni"], (o.get("calendario") or {}).get("finestra") or 45))
    if "rimandate" in o:
        L.extend(righe_rimandate(o["rimandate"], o.get("calendario"), (o.get("calendario") or {}).get("finestra") or 45))
    if "ordini" in o:                     # v489
        L.extend(righe_ordini(o["ordini"], (o.get("calendario") or {}).get("finestra") or 45))
    if o.get("credito"):
        L.extend(righe_credito(o["credito"]))
    if o.get("tenuta"):
        L.extend(righe_tenuta(o["tenuta"]))
    if "segnali" in o:                    # v494
        import rotazione
        L.extend(rotazione.righe_notizie("NOTIZIE ULTIMISSIME — TUTTE LE POSIZIONI E GLI ORDINI D'ACQUISTO ATTIVI (il "
                                         "perche' accanto a chi ha un parametro d'uscita acceso o un ordine)",
                                         o.get("nomi_notizie") or o["segnali"], o.get("notizie") or {}))
    return "\n".join(L)


def movimento_esteso(righe, qty):
    """Pre-market / after-hours: P&L e distanze dai livelli ricalcolati sul prezzo ESTESO.
    righe: {tk: tecnica(tk)}. Un titolo senza prezzo esteso e' None, mai 0 (v205): 'fermo' e
    'non quotato fuori sessione' si leggono uguali e sono cose diverse."""
    out, pnl, base = [], 0.0, 0.0
    for tk, x in righe.items():
        ep, px, atr = x.get("esteso_px"), x.get("px"), x.get("atr")
        if not ep or not px:
            out.append({"tk": tk, "esteso": None}); continue
        d = {"tk": tk, "esteso": ep, "pct": (ep / px - 1) * 100, "fase": x.get("esteso_fase")}
        if atr:
            d["res_atr"] = (x["resistenza20"] - ep) / atr
            d["supp_atr"] = (ep - x["supporto20"]) / atr
            d["oltre"] = ("SOPRA la resistenza" if ep > x["resistenza20"] else
                          "SOTTO il supporto" if ep < x["supporto20"] else None)
        if tk in qty:
            d["pnl"] = qty[tk] * (ep - px); pnl += d["pnl"]; base += qty[tk] * px
        out.append(d)
    return out, pnl, (pnl / base if base else None)


def esteso():
    import brief
    pos, _, sorv = brief.leggi_libro()
    qty = {p["tk"]: p["qta"] for p in pos if p["valuta"] == "USD"}
    tks = list(qty) + [s["tk"] for s in sorv] + ["QQQ", "SMH", "SPY"]
    with ThreadPoolExecutor(6) as ex:
        righe = dict(zip(tks, ex.map(brief.tecnica, tks)))
    out, pnl, ret = movimento_esteso(righe, qty)
    # v500 — la convenzione del resto dell'uscita (v442, v443): questo blocco, il pre-market che il CEO legge prima
    #   dell'apertura, era rimasto all'inglese («+1,234 $», «+0.53%») e l'ha trovato il gate sul codice
    L = [f"FUORI SESSIONE rispetto all'ultima chiusura · libro {_sg(pnl, 0)} $ ({_sg(ret * 100, 2)}%)" if ret is not None
         else "FUORI SESSIONE: nessun prezzo esteso per le posizioni"]
    for grp, sel in (("POSIZIONI", lambda d: d["tk"] in qty), ("RIFERIMENTI", lambda d: d["tk"] in ("QQQ", "SMH", "SPY")),
                     ("SORVEGLIATI", lambda d: d["tk"] not in qty and d["tk"] not in ("QQQ", "SMH", "SPY"))):
        L.append(grp)
        for d in sorted([d for d in out if sel(d)], key=lambda d: -(abs(d.get("pct") or 0))):
            if d["esteso"] is None:
                L.append(f"  {d['tk']:5} non quotato fuori sessione"); continue
            liv = f" · res {_sg(d['res_atr'])} ATR · supp {_sg(d['supp_atr'])} ATR" if "res_atr" in d else ""
            L.append(f"  {d['tk']:5} {_it(d['esteso'], 2):>10} {_sg(d['pct'], 2) + '%':>7}"
                     + (f" {_sg(d['pnl'], 0):>8} $" if "pnl" in d else "") + liv
                     + (f"  ⚠ {d['oltre']}" if d.get("oltre") else ""))
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sedute", type=int, default=1)
    ap.add_argument("--json")
    ap.add_argument("--esteso", action="store_true", help="pre-market / after-hours")
    ap.add_argument("--registra", action="store_true",
                    help="scrive la riga della seduta conclusa nel registro della performance (mai durante la seduta)")
    a = ap.parse_args()
    if a.esteso:
        print(esteso()); sys.exit(0)
    o = calcola(a.sedute, registra=a.registra)
    if a.json:
        Path(a.json).write_text(json.dumps(o, default=str, indent=1))
    print(sintesi(o))
    # v524 — il risultato per la sintesi operativa, solo dal giro dell'ultima seduta (il comando unico lo lancia con
    #   --sedute 1): un giro a cinque sedute descrive un altro periodo
    import comuni
    if a.sedute == 1:
        # v525 — anche le notizie, in forma che il file porta (le date in ISO, le prime voci di ogni nome, i tre esiti):
        #   la sintesi le mette nel cruscotto di ogni posizione
        comuni.scrivi_del_giro(comuni.file_del_giro("libro"), {**{k: v for k, v in o.items() if k not in ("notizie",)},
                                                               "notizie": comuni.notizie_del_giro(o.get("notizie"))})
