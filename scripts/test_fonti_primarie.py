#!/usr/bin/env python3
import sys
sys.path.insert(0, 'scripts')
from fonti_primarie import parse_treasury_xml, parse_bce_sdmx_csv, parse_boj, parse_bls_v1, backup_macro, FONTI_V553
xml='<feed><entry><content><m:properties xmlns:m="urn:x"><d:NEW_DATE xmlns:d="urn:y">2026-12-11T00:00:00</d:NEW_DATE><d:BC_10YEAR xmlns:d="urn:y">4.88</d:BC_10YEAR></m:properties></content></entry></feed>'
assert parse_treasury_xml(xml)['curve']['10YEAR']==4.88
assert parse_bce_sdmx_csv('TIME_PERIOD,OBS_VALUE\n2026-12-11,1.16\n')['valore']==1.16
assert parse_boj('date,value\n2026-12-11,161.3\n')['valore']==161.3
assert parse_bls_v1({'Results':{'series':[{'seriesID':'PAYEMS','data':[{'year':'2026','period':'M11','value':'159000'}]}]}})['PAYEMS']['data']=='2026-11-01'
out=backup_macro(get=lambda url: (_ for _ in ()).throw(RuntimeError('ko')))
assert out['fonti']==FONTI_V553 and 'errore' in out['treasury_curve']
print('test_fonti_primarie: 5/5')
