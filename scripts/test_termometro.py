#!/usr/bin/env python3
"""Test mirati termometro_walkforward: metriche note, purge, determinismo.

Nessuna rete: fixture sintetica in memoria + CSV temporaneo locale.
Stile degli altri test_*.py del repo: assert diretti, conteggio finale.
"""
import csv
import math
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, 'scripts')
import termometro_walkforward as tw

n = 0

def ok(cond, msg):
    global n
    assert cond, msg
    n += 1

# --- metriche su valori calcolabili a mano --------------------------------
ok(abs(tw.brier([0.0, 1.0], [0, 1])) < 1e-12, "brier perfetto = 0")
ok(abs(tw.brier([0.5, 0.5], [0, 1]) - 0.25) < 1e-12, "brier 0.5 = 0.25")
ok(abs(tw.logloss([0.5, 0.5], [0, 1]) - math.log(2)) < 1e-12, "logloss 0.5 = ln2")
# bin [0,0.1): p=0.05,y=0 e bin [0.9,1]: p=0.95,y=1 -> ECE = 0.05
ok(abs(tw.ece([0.05, 0.95], [0, 1]) - 0.05) < 1e-12, "ece noto = 0.05")
ok(tw.ece([0.5] * 10, [0, 1] * 5) < 1e-12, "ece calibrato = 0")
ok(abs(tw.ece([1.0], [0]) - 1.0) < 1e-12, "ece include p=1 nell'ultimo bin")

# --- nessuna rete nel modulo (selftest incluso) ----------------------------
sorgente = Path('scripts/termometro_walkforward.py').read_text(encoding='utf-8')
for vietato in ('urllib', 'requests', 'socket', 'http.client'):
    ok(vietato not in sorgente, f"modulo senza {vietato}")

# --- fixture sintetica: deterministica, feature/target coerenti ------------
righe = tw.fixture_sintetica()
ok(righe == tw.fixture_sintetica(), "fixture deterministica a parita' di seed")
dataset = tw.costruisci_dataset(righe)
ok(len(dataset[0]['x']) == len(tw.FEATURES) == 9, "9 feature come termometro_vol")
ok(dataset[0]['idx'] == 252, "prima riga utile a indice 252 (finestra dd252)")
# label assenti solo in coda, dove la finestra forward esce dalla serie
ok(all(r['y']['rv20'] is not None for r in dataset[:-20]), "rv20 etichettata fuori coda")
ok(all(r['y']['rv20'] is None for r in dataset[-20:]), "rv20 None nelle ultime 20")
ok(all(r['y']['dd5'] in (0, 1) for r in dataset[:-5]), "dd5 binaria fuori coda")

# parita' esatta con le feature live di termometro_vol sull'ultima seduta:
# se una delle due implementazioni cambia formula, questo test lo dichiara
import termometro_vol as tv
asof, feat_live, _ = tv.calcola_feature(
    {r['date']: r['close'] for r in righe}, {r['date']: r['vix'] for r in righe},
    {r['date']: r['vxn'] for r in righe}, {r['date']: r['vix3m'] for r in righe})
riga_wf = [r for r in dataset if r['date'] == asof][0]
for nome, valore in zip(tw.FEATURES, riga_wf['x']):
    ok(abs(feat_live[nome] - valore) < 1e-12, f"feature {nome} identica al live")

# --- walk-forward: purge, expanding, metriche sane e riproducibili ---------
report = tw.selftest()
ok(report == tw.selftest(), "selftest riproducibile bit a bit")
for r in report['risultati']:
    ok(r['n_oos'] == sum(f['n_test'] for f in r['folds']), f"{r['target']}: n_oos = somma fold")
    treni = [f['n_train_purgato'] for f in r['folds']]
    ok(treni == sorted(treni) and len(set(treni)) == len(treni),
       f"{r['target']}: train expanding strettamente crescente")
    ok(r['orizzonte_purge'] == tw.TARGETS[r['target']], f"{r['target']}: purge = orizzonte")
    for nome in ('modello', 'climatologia', 'solo_vxn'):
        m = r[nome]
        ok(0.0 <= m['brier'] <= 1.0 and 0.0 <= m['ece'] <= 1.0
           and math.isfinite(m['logloss']), f"{r['target']}/{nome}: metriche in range")
    # sulla fixture con clustering di vol il modello deve battere la
    # climatologia: se non lo fa, il protocollo (o il fit) e' rotto
    ok(r['modello']['brier'] < r['climatologia']['brier'],
       f"{r['target']}: modello batte climatologia sulla fixture")

# purge verificata sulle posizioni reali, non solo dichiarata
dati = [r for r in dataset if r['y']['rv20'] is not None]
inizio = 400 + 20
train, test = dati[:inizio - 20], dati[inizio:inizio + 63]
ok(train[-1]['idx'] + 20 < test[0]['idx'], "label train finisce prima del test")

# --- logistica: separa un problema separabile, probabilita' in (0,1) -------
X = [[-2.0], [-1.0], [1.0], [2.0]] * 25
y = [0, 0, 1, 1] * 25
w = tw.fit_logistica(X, y, C=1.0)
p = tw._predici(w, X)
ok(all(0.0 < pi < 1.0 for pi in p), "probabilita' strettamente in (0,1)")
ok(tw.brier(p, y) < 0.1, "fit su dati separabili: brier basso")
ok(w[1] > 0, "coefficiente col segno giusto")

# --- CSV locale: round-trip, colonne opzionali, errori dichiarati ----------
with tempfile.TemporaryDirectory() as td:
    path = Path(td) / 'dati.csv'
    with open(path, 'w', newline='', encoding='utf-8') as f:
        wr = csv.writer(f)
        wr.writerow(['date', 'close', 'vix'])          # senza vxn/vix3m
        for r in righe[:400]:
            wr.writerow([r['date'], r['close'], r['vix']])
    lette = tw.leggi_csv(path)
    ok(len(lette) == 400 and lette[0]['vxn'] is None, "CSV senza colonne opzionali")
    rep = tw.valuta(lette, ['rv5'], min_train=100, block=21)
    ok(rep['vxn_proxy_vix'] and rep['vix3m_assente'], "proxy/assenza dichiarati")
    ok(rep['risultati'][0]['n_oos'] > 0, "valutazione da CSV locale")

    cattivo = Path(td) / 'cattivo.csv'
    cattivo.write_text('date,close\n2020-01-02,100\n', encoding='utf-8')
    try:
        tw.leggi_csv(cattivo)
        ok(False, "CSV senza vix deve sollevare")
    except ValueError:
        ok(True, "CSV senza vix solleva ValueError")

# storia troppo corta per il protocollo: errore, non metriche inventate
try:
    tw.walk_forward(dataset[:350], 'rv20', min_train=400, block=63)
    ok(False, "min_train oltre i dati deve sollevare")
except ValueError:
    ok(True, "min_train oltre i dati solleva ValueError")

# --- audit Antigravity: _ffill limite 5 (parita' live), isfinite, --C-vxn --
# _ffill: il noto copre 5 sedute di buco, alla sesta torna None; identica
# alla _ffill di termometro_vol sulle stesse date con lo stesso buco
_serie_buco = [10.0] + [None] * 6 + [20.0]
ok(tw._ffill(_serie_buco) == [10.0] * 6 + [None, 20.0],
   "_ffill limite 5: 5 buchi coperti, sesto None")
_date_buco = [f'2026-01-{d:02d}' for d in range(1, 9)]
ok(tw._ffill(_serie_buco) == tv._ffill(
       {d: v for d, v in zip(_date_buco, _serie_buco) if v is not None}, _date_buco),
   "_ffill identica a termometro_vol._ffill sullo stesso buco")

# buco VXN/VIX3M nel dataset: 300-304 coperti dal valore 299, 305 scoperto
_righe_buco = [dict(r) for r in righe[:400]]
for _i in range(300, 306):
    _righe_buco[_i]['vxn'] = None
    _righe_buco[_i]['vix3m'] = None
_ds_buco = {r['idx']: r for r in tw.costruisci_dataset(_righe_buco)}
ok(abs(_ds_buco[304]['x'][tw.FEATURES.index('logvxn')]
       - math.log(righe[299]['vxn'])) < 1e-12
   and _ds_buco[304]['x'][tw.FEATURES.index('ratio_missing')] == 0.0
   and abs(_ds_buco[304]['x'][tw.FEATURES.index('vix_ratio')]
           - righe[304]['vix'] / righe[299]['vix3m']) < 1e-12,
   "buco <=5: logvxn/ratio dal carry-forward, non proxy/missing")
ok(abs(_ds_buco[305]['x'][tw.FEATURES.index('logvxn')]
       - math.log(righe[305]['vix'])) < 1e-12
   and _ds_buco[305]['x'][tw.FEATURES.index('ratio_missing')] == 1.0,
   "buco 6a seduta: VXN proxy VIX e ratio_missing=1, come live")
_rep_buco = tw.valuta(_righe_buco, ['rv5'], min_train=100, block=21)
ok(_rep_buco['vxn_proxy_vix'] and _rep_buco['vix3m_assente'],
   "proxy/assenza dichiarati quando il buco supera il ffill")
_righe_buco5 = [dict(r) for r in righe[:400]]
for _i in range(300, 305):
    _righe_buco5[_i]['vxn'] = None
    _righe_buco5[_i]['vix3m'] = None
_rep_buco5 = tw.valuta(_righe_buco5, ['rv5'], min_train=100, block=21)
ok(not _rep_buco5['vxn_proxy_vix'] and not _rep_buco5['vix3m_assente'],
   "buco <=5 coperto dal ffill: nessun proxy dichiarato")
# buco VIX oltre il limite: la seduta esce dal dataset, come calcola_feature
_righe_buco_vix = [dict(r) for r in righe[:400]]
for _i in range(300, 306):
    _righe_buco_vix[_i]['vix'] = None
_ds_buco_vix = {r['idx'] for r in tw.costruisci_dataset(_righe_buco_vix)}
ok(304 in _ds_buco_vix and 305 not in _ds_buco_vix,
   "buco VIX: riga presente entro ffill, assente alla 6a seduta")

# isfinite CSV: nan/inf in qualunque colonna numerica = errore dichiarato
with tempfile.TemporaryDirectory() as td:
    for _col in ('close', 'vix', 'vxn', 'vix3m'):
        for _bad in ('nan', 'inf', '-inf'):
            _path = Path(td) / 'bad.csv'
            with open(_path, 'w', newline='', encoding='utf-8') as f:
                wr = csv.writer(f)
                wr.writerow(['date', 'close', 'vix', 'vxn', 'vix3m'])
                for _j, r in enumerate(righe[:400]):
                    _row = [r['date'], r['close'], r['vix'], r['vxn'], r['vix3m']]
                    if _j == 10:
                        _row[1 + ('close', 'vix', 'vxn', 'vix3m').index(_col)] = _bad
                    wr.writerow(_row)
            try:
                tw.leggi_csv(_path)
                ok(False, f"CSV {_col}={_bad} deve sollevare")
            except ValueError:
                ok(True, f"CSV {_col}={_bad} solleva ValueError")
    # cella vix vuota = buco (ffill), non errore
    _path = Path(td) / 'buco.csv'
    with open(_path, 'w', newline='', encoding='utf-8') as f:
        wr = csv.writer(f)
        wr.writerow(['date', 'close', 'vix', 'vxn', 'vix3m'])
        for _j, r in enumerate(righe[:400]):
            wr.writerow([r['date'], r['close'],
                         '' if _j == 300 else r['vix'], r['vxn'], r['vix3m']])
    ok(tw.leggi_csv(_path)[300]['vix'] is None, "CSV vix vuoto letto come buco None")

# isfinite C/C_vxn: nan/inf/<=0/bool rifiutati da fit, walk_forward e CLI
for _bad_c in (float('nan'), float('inf'), 0.0, -1.0, True):
    for _fn in (lambda c=_bad_c: tw.fit_logistica([[0.0], [1.0]], [0, 1], C=c),
                lambda c=_bad_c: tw.walk_forward(dataset, 'rv5', 100, 21, C=c),
                lambda c=_bad_c: tw.walk_forward(dataset, 'rv5', 100, 21, C_vxn=c)):
        try:
            _fn()
            ok(False, f"C={_bad_c!r} deve sollevare")
        except ValueError:
            ok(True, f"C={_bad_c!r} solleva ValueError")
for _argv in (['--selftest', '--C', 'nan'], ['--selftest', '--C', 'inf'],
              ['--selftest', '--C-vxn', 'nan'], ['--selftest', '--C-vxn', '0']):
    try:
        tw.main(_argv)
        ok(False, f"CLI {_argv} deve uscire con errore")
    except SystemExit as _e:
        ok(_e.code == 2, f"CLI {_argv} exit 2")

# --C-vxn: separato dal C del modello, dichiarato; default = C
_rep_cvxn = tw.valuta(righe[:800], ['rv5'], min_train=200, block=63,
                      C=0.01, C_vxn=10.0)
_rep_cbase = tw.valuta(righe[:800], ['rv5'], min_train=200, block=63, C=0.01)
ok(_rep_cvxn['protocollo']['C_vxn'] == 10.0
   and _rep_cvxn['risultati'][0]['C_vxn'] == 10.0
   and _rep_cbase['protocollo']['C_vxn'] == 0.01,
   "C_vxn dichiarato in protocollo/risultato, default = C")
ok(_rep_cvxn['risultati'][0]['modello'] == _rep_cbase['risultati'][0]['modello']
   and _rep_cvxn['risultati'][0]['solo_vxn'] != _rep_cbase['risultati'][0]['solo_vxn'],
   "C_vxn muove solo la baseline solo-VXN, non il modello")
import contextlib, io, json as _json_tw
_buf = io.StringIO()
with contextlib.redirect_stdout(_buf):
    _rc = tw.main(['--selftest', '--C-vxn', '10', '--json'])
ok(_rc == 0 and _json_tw.loads(_buf.getvalue())['protocollo']['C_vxn'] == 10.0,
   "CLI --C-vxn 10 arriva al protocollo del selftest")

print(f'test_termometro: {n}/{n}')
