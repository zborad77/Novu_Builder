# Plán přestavby NovuBuilderu (NovuConstruct)

| | |
|---|---|
| Datum | 2026-11-14 |
| Typ | Plán (návrh ke schválení) |
| Revize | 5 – oprava podle review revize 4 (F1, F2, F5, F6, F10) |
| Podklad | docs/architecture/SIMPLIFICATION_ANALYSIS.md, zadání vlastníka „NovuConstruct – cílová architektura“ a návrh datového modelu (globální DB + DB a úložiště per klient) |
| Flow | revize a87610a8, fáze PH-00001 |
| Stav | Proposed |

## 1. Cíl

NovuConstruct je modulární systém pro tvorbu zakázek. Využívá stejné konstrukční principy jako NovuServer, ale má vlastní čisté Core a vlastní doménové moduly; nejde o další NovuServer. Výpočet je deterministický, AI je volitelný pomocník a nikdy nepočítá cenu. První obor (řemeslné práce nebo stavebnictví) je balíček dat.

## 2. Cílový a přechodný stav

### Cílový stav (konceptuální)

- **Klienti:** web, desktop, mobil, admin (rozsah první verze určí D2).
- **API:** veřejné API jen pro registraci, přihlášení, obnovení tokenu a health. Ostatní operace jsou interní a dostupné jen přes WireGuard.
- **Core:** Identity & Access, Organizations, Permissions, Projects, Files & Storage, AI Integration.
- **Doménové moduly:** Construction, Catalog, Pricing, Estimation, Offers, Photo Analysis.
- **Datový model (D7):** globální DB drží účty, uživatele, předplacené plány a registr klientů. Každý klient (firma i živnostník, 1 nebo N uživatelů) má vlastní DB a vlastní kořen lokálního úložiště. Klient s jedním uživatelem je zároveň admin; rozšíření o zaměstnance nemění kód. Pozdější škálování = přesun DB a úložiště klienta na jiný server, výpočty mohou běžet na dalších serverech Hetzner.
- **Infrastruktura:** PostgreSQL, lokální úložiště Hetzner (svazek nebo storage pool), systemd (1 API proces a 1 worker), nginx, jedna síť WireGuard, fronta jobů v PostgreSQL.
- Moduly mají tvar podle vzoru NovuServeru (register.py + MODULE_META); nevznikají samostatné technologické ostrovy.

### Přechodný stav (existuje dnes, není cílem)

Gateway (BFF) s vlastním Redisem a HMAC, 3 zónové instance API, Garage S3, Redis, druhá síť WG, 16 systemd unit. Dál se nerozšiřují. B4 je nemění ani nevypíná. Odstraní je až B9, a to až po: ověřeném převodu dat (B5.3), ověřené konzistentní sadě pořízené po převodu (P7.3), úspěšné obnově této sady do čistého prostředí (B9.1) a existenci náhradních bezpečnostních testů (B1.4). Data Garage zůstávají jako archiv jen pro čtení do schválení P13; fyzické smazání jen štítkem Delete, maže vlastník.

## 3. Umístění práce

- Jediný repozitář J:/Github/Novu_Builder je samostatný repozitář NovuConstruct; zůstane v něm historie, data i hotová práce. Práce probíhá na větvi z master. Druhá kopie ani worktree nevzniká. Potvrzuje D1.
- NovuServer je reference jen pro čtení; přebírají se principy, ne moduly.

## 4. Struktura plánu

Plán tvoří tři bloky plan předané v odpovědi kroku Project Analysis, revize 5. Po schválení je zdrojem pravdy Flow.

| Blok | Milník | Reference |
|---|---|---|
| 1 | Inventura a cílová architektura NovuConstruct (nový, PH-00001) | A0 (A0.1–A0.4), A1, A2, A3 |
| 2 | Čisté Core a doménové moduly (nový, PH-00001) | B1 (B1.1–B1.5), B2 (B2.1–B2.2), B3 (B3.1–B3.4), B4 (B4.1–B4.2), B5 (B5.1–B5.3), B6 (B6.1–B6.2), B9 (B9.1–B9.2), B7 = TK-00049 (B7.1–B7.2), B8 (B8.1–B8.6) |
| 3 | MS-00001 Pilotní nasazení NovuConstruct (revize) | P1–P13 = TK-00041 až TK-00054 bez TK-00049 |

Reference A*, B* a P* jsou jednoznačné napříč bloky. Každá úloha a podúloha má typ, execution, roli, pět faktorů složitosti, dependsOn a ověřitelnou akceptaci.

## 5. Brány a závislosti

1. A0 → A1 → A2 → A3. Bez A3 nezačne žádná úloha B ani P5, P7 a P8.
2. B1 a B2 závisí na A3. B3 a B4 na B1 a B2. B5 na A0, A1, B2 a B3. B6 na B1 a B3.
3. B9 závisí na B1, B5 a P7; uvnitř B9.1 → B9.2.
4. B7 (TK-00049) závisí na B1–B6, B9, P1, P2, P7 a P8. B8 závisí na B7.
5. P4 závisí na P3 a A1. P5 na A3 a P4. P7 na A3, B2 a B4. P8 na A3, B4 a P7.
6. P9 (TK-00050) závisí na B7, B8 a P2; P9.1 → P9.2 → P9.3 → P9.4.
7. P10 závisí na P9, P4, P5, P7 a P8. P11 na P10, P12 na P10 a P7, P13 na P11 a P12.

Graf je acyklický: P7 nezávisí na B5 ani B9; B9 závisí na P7, B7 na B9.

### Rozhodovací větve

| Rozhodnutí | Větev | Dopad | Brána |
|---|---|---|---|
| D3 server | sdílený | P5 se provede (ST-00002 jen pro PostgreSQL, ST-00004) | P5 hotové doloženým ST-00004 |
| D3 server | dedikovaný | ST-00002 a ST-00004 se navrhnou ke zrušení | P5 se uzavře schváleným zápisem „neaplikovatelné“, P10 není blokováno |
| Úložiště | – | Cílem je jen lokální úložiště; B2 je bezpodmínečné. ST-00005 a ST-00006 se navrhují ke zrušení jednotlivě, se zachováním historie | P10 a P12 ověří lokální úložiště |
| Přechodné komponenty | – | Odstraní je B9 | B9.1 a B1.4 |
| D5 data | reálná data | B5 převede data a ověří počty a SHA-256 | Shoda s DATA_INVENTORY.md |
| D5 data | bez dat | B5 zapíše „převod nepoužit“ | Odkaz na DATA_INVENTORY.md |

## 6. Bezpečný přechod a konzistence dat

| Oblast | Postup | Důkaz |
|---|---|---|
| Inventura | A0: každý modul, klient, komponenta, zdroj dat, test a položka Flow dostane verdikt převzít / předělat / nepotřebujeme | INVENTORY.md, DATA_INVENTORY.md |
| Doména | Logika z catalog, quoting, offers, exports, cases, workflow, identity a audit se převádí do nových hranic Core a doménových modulů | B1–B3, B7.2 |
| Izolace klientů | DB a úložiště per klient; dotaz klienta A nevrátí data klienta B | B1.3 |
| Bezpečnost | A0.4 mapuje HMAC, CSRF, session/JWT, rate limit, TrustedProxy, izolaci tenantů, exposure guard a podepsané URL na náhradní testy (B1.4). Test se odstraní jen s existující náhradou | B1.4, B9.2, B7.2 |
| Migrace | Historie Alembic zůstává; nové revize expand/contract, každá s downgrade; migrace běží přes všechny DB klientů | B5.1, P8.3 |
| Klienti | /api/v1 pro endpointy používané klienty zůstává; změnu schvaluje vlastník | B6, B8 |
| Zápis souborů | Soubor se zapíše a provede se fsync před commitem DB; klíč se nepřepisuje (nová verze = nový klíč); DB ukládá SHA-256 a velikost | B2.1 |
| Mazání souborů | Smazání zapíše jen tombstone. GC fyzicky smaže verzi pouze tehdy, když pro klienta neexistuje sada ve stavu running ani completed-neověřená a tombstone je starší než T0 poslední ověřené sady. Ochrana tedy trvá do dokončení a ověření sady, bez ohledu na délku zálohy. Sada failed blokaci uvolní a vyvolá alert; sada běžící déle než limit vyvolá alert | B2.2, P7.4 |
| Běžná záloha | Per klient: záznam running s T0 → pg_dump (jeden snapshot) → kopie souborů odkazovaných dumpem → completed → automatické ověření manifestu → verified/failed. Globální DB se zálohuje samostatně | P7.3 |
| Záloha před migrací | API v režimu údržby (zápisy 503), worker zastavený po celou dobu zálohy | P7.3, P8.3 |
| Ověření dlouhé zálohy | Kopie zpomalená nad interval GC i záloh; během ní nahrání, nahrazení, smazání a vynucený GC. Výsledek: GC smaže 0 verzí s tombstone ≥ T0, obnova 0 chybějících klíčů a 0 nesedících SHA-256, nahrazená fotka ve verzi platné v T0 | P7.4, B7.2 |
| Vyřazení Garage | Až po B5.3, ověřené sadě po převodu a obnově B9.1; Garage zůstává archivem jen pro čtení | B9 |
| Obnova | Čisté prostředí: 0 chybějících klíčů, 0 nesedících SHA-256 | B9.1, P12 |
| Rollback | Vratná migrace: downgrade a předchozí SHA. Nevratná: obnova sady před migrací a předchozí SHA | P8.4, P12 |

## 7. Existující položky a návrhy stavů

Nic se nemaže a nic se nepozastavuje hromadně. Každý proposedStatus schvaluje vlastník jednotlivě v D6. Historické výsledky a logy zůstávají (keepHistory).

| Položka | Dnešní stav | Ref | Vazba | Návrh stavu |
|---|---|---|---|---|
| TK-00041 | Failed | P1 | continues | To Do; nové P1.1–P1.3 (parentTaskId TK-00041) |
| TK-00042 | To Do | P2 | continues | To Do |
| TK-00043 | Done | P3 | continues | Done, bez reopen |
| TK-00044 | Queued | P4 | continues | Queued, po A1 |
| TK-00045 | Queued | P5 | continues | Queued, po A3 a P4 |
| ST-00001 | Done | P5.1 | continues, parentTaskId TK-00045 | Done |
| ST-00002 | Blocked | P5.2 | continues, parentTaskId TK-00045 | To Do (sdílený, jen PostgreSQL) / Cancelled (dedikovaný) |
| ST-00003 | Done | P5.3 | continues, parentTaskId TK-00045 | Done |
| ST-00004 | Queued | P5.4 | continues, parentTaskId TK-00045 | Queued (sdílený) / Cancelled (dedikovaný) |
| TK-00046 | Done | P6 | continues | Done, bez reopen |
| ST-00005 | Failed | P6.1 | continues, parentTaskId TK-00046 | Cancelled, historie Failed zůstává |
| ST-00006 | Queued | P6.2 | continues, parentTaskId TK-00046 | Cancelled |
| TK-00047 | Failed | P7 | continues | To Do po A3, B2 a B4 |
| ST-00008 | Done | P7.1 | continues, parentTaskId TK-00047 | Done |
| ST-00007 | Done | P7.2 | continues, parentTaskId TK-00047 | Done |
| – | nová | P7.3 | parentTaskId TK-00047 | konzistentní sada per klient |
| ST-00009 | Queued | P7.4 | continues, parentTaskId TK-00047 | Queued; včetně testu dlouhé zálohy |
| TK-00048 | Queued | P8 | continues | Queued, po A3, B4 a P7 |
| ST-00010 | Queued | P8.1 | continues, parentTaskId TK-00048 | Queued |
| ST-00011 | Done | P8.2 | continues, parentTaskId TK-00048 | Done, bez reopen |
| – | nová | P8.3 | parentTaskId TK-00048 | deploy.sh pro cílový runtime |
| ST-00012 | Queued | P8.4 | continues, parentTaskId TK-00048 | Queued |
| TK-00049 | Queued | B7 | continues | Queued, přesun do milníku Čisté Core a doménové moduly |
| TK-00050 | Queued | P9 | continues | Queued |
| ST-00013, ST-00014, ST-00015 | Queued | P9.1–P9.3 | continues, parentTaskId TK-00050 | Queued |
| – | nová | P9.4 | parentTaskId TK-00050 | scénáře nad release SHA |
| TK-00051 | Queued | P10 | continues | Queued |
| ST-00016, ST-00017, ST-00018 | Queued | P10.1–P10.3 | continues, parentTaskId TK-00051 | Queued |
| TK-00052 | Queued | P11 | continues | Queued |
| TK-00053 | Queued | P12 | continues | Queued |
| TK-00054 | Queued | P13 | continues | Queued |

## 8. Ověřovací scénáře klienta (B8)

Každý scénář je samostatná podúloha (Manual Verification, execution user) s protokolem se SHA z B7.

| Ref | Scénář | Očekávaný výsledek |
|---|---|---|
| B8.1 | S-A kalkulace bez AI | Částka shodná s fixture B3.2 |
| B8.2 | S-B návrh AI | Cena se změní až po potvrzení |
| B8.3 | S-C oborový balíček | Položky oboru D4 v katalogu |
| B8.4 | S-D export | Otevře se z podepsané URL, po vypršení 403 |
| B8.5 | S-E celý průchod | Fotka → kalkulace → nabídka → odeslání |
| B8.6 | S-F hranice API | Interní endpoint mimo WG nedostupný, přihlášení veřejně funguje |

P9.4 opakuje S-A, S-E a S-F nad release SHA.

## 9. Rozhodnutí vlastníka

Zatím nejsou zapsána. Zapíšou se sem v úloze A1, každé s datem:

- D1 – repozitář: NovuConstruct v J:/Github/Novu_Builder (varianta A na místě).
- D2 – klienti první verze (desktop, admin, web, mobil).
- D3 – server: sdílený s NovuServerem / dedikovaný; typ Hetzner a storage pool.
- D4 – první obor (řemeslné práce nebo stavebnictví).
- D5 – data: reálná data / bez dat (podle DATA_INVENTORY.md).
- D6 – jednotlivé návrhy stavů z kap. 7.
- D7 – datový model: globální DB + DB a úložiště per klient.

## 10. Úklid pracovní kopie (TK-00041)

1. P1.1: vlastník vyřeší dubious ownership.
2. P1.2: u každé položky (build/qt612-wt, n11, st8, st8b, tmp, st7-checks.json, .pdfbuild, test-data) se ověří účel, poslední změna, jestli jde o worktree, unikátní změny a aktivita.
3. P1.3: štítek Delete dostanou jen bezpeční kandidáti. Nic se nemaže.

## 11. Zásady

- AI nikdy nepočítá cenu; návrh AI potvrzuje uživatel.
- Nový obor = nová data, ne nový kód.
- Push, PR a merge provádí agent jen se souhlasem vlastníka.
- Build a pytest nejsou Dev Commands pro agenty; spouští je vlastník (B7.1, B7.2, P9.3).

## 12. Co nebylo ověřeno

Build ani testy nebyly spuštěny. git status končí kódem 128 (dubious ownership). INVENTORY.md, DATA_INVENTORY.md a TARGET_ARCHITECTURE.md zatím neexistují.

## Review Notes – revize plánu, 2026-11-14

Verdikty review: revize 1 revise (F1–F7), revize 2 revise (F1–F6 open, F7 fixed, F8 new), revize 3 revise (F1, F2, F3, F5, F6 open; F4, F7, F8 fixed; F9 new), revize 4 revise (F1, F2, F5, F6 open; F3, F9 fixed; F10 new). Řešení v revizi 5:

- **F1** – tři skutečné bloky plan jsou v odpovědi kroku Project Analysis, revize 5; jejich hierarchie je v kap. 4 a 7.
- **F2** – každá existující položka má continues, každá podúloha parentTaskId a vlastní proposedStatus s keepHistory; ST-00005 (P6.1) a ST-00006 (P6.2) jsou podúlohy TK-00046 s jednotlivým návrhem Cancelled.
- **F5** – scénáře S-A až S-F jsou podúlohy B8.1–B8.6; všechny úlohy a podúlohy mají typ, execution, roli, pět faktorů složitosti, dependsOn a ověřitelnou akceptaci.
- **F6** – pevná lhůta mazání nahrazena zámkem GC podle stavu sad záloh (running / completed-neověřená blokují); test dlouhé zálohy se změnami, mazáním a GC v P7.4 (kap. 6).
- **F10** – B4 jen připravuje cílový runtime; vyřazení přechodných komponent je nová úloha B9 podmíněná B5.3, ověřenou sadou P7.3 po převodu a obnovou B9.1; Garage zůstává archivem jen pro čtení.
