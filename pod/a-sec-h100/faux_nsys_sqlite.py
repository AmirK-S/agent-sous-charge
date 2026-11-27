"""Faux `nsys export --type sqlite` (répétition à sec de la clôture) : une base aux tables que lit charge.cloture.nsys_sqlite
(CUPTI_ACTIVITY_KIND_KERNEL, TARGET_INFO_SESSION_START_TIME, ANALYSIS_DETAILS). Le moteur k (capture-k) : sans MPS, ses
noyaux alternent avec ceux de l'autre (1 ms chacun, à tour de rôle : recouvrement nul) ; avec MPS (le fichier
les deux faux vLLM clients d'un démon MPS vivant), ils tournent en même temps (recouvrement presque total). Capture de 3 s, sessions décalées
de 5 ms en heure UTC (horloge commune : le décalage est compensé).

  python faux_nsys_sqlite.py SORTIE.sqlite RAPPORT.nsys-rep
"""
import os
import re
import sqlite3
import sys

sortie, rapport = sys.argv[1], sys.argv[2]
k = int((re.search(r"capture-(\d+)", rapport) or re.search(r"(\d+)", "1")).group(1))
# avec MPS : les deux faux vLLM étaient clients d'un démon vivant au début de la capture (écrit par le faux « nsys start »)
m = re.search(r"clients_mps=(\d+)", open(rapport).read()) if os.path.exists(rapport) else None
mps = bool(m and int(m.group(1)) >= 2)
debut_utc = 1_700_000_000_000_000_000 + (k - 1) * 5_000_000      # la session k commence 5 ms après la première
decalage = (k - 1) * 5_000_000                                    # donc ses instants relatifs sont 5 ms plus petits
if os.path.exists(sortie):
    os.remove(sortie)
db = sqlite3.connect(sortie)
db.execute("CREATE TABLE TARGET_INFO_SESSION_START_TIME (utcEpochNs INTEGER, utcTime TEXT, localTime TEXT)")
db.execute("INSERT INTO TARGET_INFO_SESSION_START_TIME VALUES (?, '', '')", (debut_utc,))
db.execute("CREATE TABLE ANALYSIS_DETAILS (globalVid INTEGER, duration INTEGER, startTime INTEGER, stopTime INTEGER)")
db.execute("INSERT INTO ANALYSIS_DETAILS VALUES (0, 3000000000, ?, ?)", (100_000_000 - decalage, 3_100_000_000 - decalage))
db.execute("CREATE TABLE CUPTI_ACTIVITY_KIND_KERNEL (start INTEGER, end INTEGER, deviceId INTEGER, streamId INTEGER)")
lignes = []
t = 100_000_000   # en heure commune, relative au début de la première session
while t < 3_100_000_000:
    if mps:
        a = t                                   # les deux moteurs ensemble : 1,5 ms de calcul toutes les 2 ms
        lignes.append((a - decalage, a + 1_500_000 - decalage, 0, 7))
    else:
        a = t + (k - 1) * 1_000_000             # à tour de rôle : le moteur 1 sur [0, 1 ms), le 2 sur [1, 2 ms)
        lignes.append((a - decalage, a + 1_000_000 - decalage, 0, 7))
    t += 2_000_000
db.executemany("INSERT INTO CUPTI_ACTIVITY_KIND_KERNEL VALUES (?, ?, ?, ?)", lignes)
db.commit()
db.close()
