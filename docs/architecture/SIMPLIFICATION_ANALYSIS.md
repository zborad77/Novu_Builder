# Analýza složitosti NovuBuilderu a srovnání s NovuServerem

| | |
|---|---|
| Datum | 2026-11-14 |
| Typ | Analýza (jen čtení, nic se neměnilo) |
| Referenční projekt | J:/Github/NovuServer (jen čtení) |
| Stav | Návrh k rozhodnutí |

## 1. Zadání

NovuBuilder je zbytečně složitý. Cílem je postavit ho podle vzoru NovuServeru: modulární systém na tvorbu zakázek s deterministickým jádrem a AI jako pomocníkem, první obory jsou řemeslné práce a stavebnictví, úložiště fotek na stejném serveru Hetzner (storage pool / svazek), bez korporátní infrastruktury, ale jednoduše škálovatelné.

## 2. Kontrola na začátku

- Větev (z `.git/HEAD`): `feat/nc-007-secure-web-platform`.
- `git status`: **neověřeno** – Git odmítl repozitář (`dubious ownership`). Globální konfigurace nebyla měněna.
- `build/` obsahuje `n11`, `npm-cache`, `pip-cache`, `qt612-wt`, `st8`, `st8b`, `tmp`, `npm-audit-frontend.json`, `st7-checks.json`. `qt612-wt` a číslované složky jsou podezření na porušení hygieny (worktree / paralelní složky) – **zaznamenáno, nic nesmazáno**.
- V kořeni repozitáře je 7 auditních a reportových souborů (`AUDIT_*.md`, `PRODUCTION_VERDICT.md`) – volné dokumenty v kořeni.

## 3. Fakta: NovuBuilder (stav)

| Část | Stav | Doklad |
|---|---|---|
| Backend FastAPI, 11 modulů (admin, offers, exports, workflow, quoting, analysis, catalog, media, cases, identity, audit) | Implemented, Unverified | `src/backend/app/modules/` – 224 `.py` souborů; testy nespuštěny |
| Modulární monolit s porty, `public.py`, composition root, import-linter | Implemented, Unverified | `app/composition/wiring.py`, `pyproject.toml [tool.importlinter]`, `tests/architecture/` |
| Zmrazené kontrakty (OpenAPI, pořadí rout, middleware, bezpečnostní povrch) | Implemented | `src/contracts/`, `tests/architecture/baseline/` |
| Testy | Implemented, Unverified | 125 souborů v `src/backend/tests/` |
| Migrace | Implemented | 59 souborů v `alembic/versions` |
| Web gateway / BFF (vlastní služba, Redis session, HMAC vůči core) | Implemented, Unverified | `src/gateway/` (NC-007 etapa 1) |
| Desktop Qt6 | Partially Implemented, Unverified | `src/desktop/src` – 24 `.cpp` |
| Frontend React (admin) | Implemented, Unverified | `src/frontend/` |
| Mobil | Frozen | `novu-mobile/` |
| Linux nasazení | Implemented, nenasazeno | `deploy/linux/` – 56 souborů, 16 systemd unit (`nc-api@` × zóny, `nc-gateway`, `nc-gateway-redis`, `nc-garage`, `nc-worker`, `nc-offer-worker`, `nc-backup`, `nc-egress-refresh`, `nc-wg-metrics`, targety), 2 WG sítě, nftables pro variantu A i B, `nc-provision` |
| Objektové úložiště | Implemented, Unverified | Garage S3 (`deploy/linux/garage`), `app/platform/storage/s3_photo_storage.py` |
| Dokumentace | rozsáhlá | ~100 `.md` v `docs/`, 14 v `docs/security/`, auditní brožury, investorské dokumenty |
| Plán MS-00001 | otevřený | TK-00041 Failed, TK-00044–TK-00054 Queued; obsahem je výhradně nasazení infrastruktury výše |

## 4. Fakta: NovuServer (vzor)

| Část | Doklad |
|---|---|
| ~40 modulů, 341 `.py` souborů – kódu je víc než v NovuBuilderu | `modules/`, `core/`, `infrastructure/` |
| Modul = jedna složka: `register.py` (`MODULE_META` name/required/depends_on), `models`, `schemas`, `repository`, `service`, `router` | `modules/storage/register.py`, `docs/architecture/MODULE_SYSTEM.md` |
| Jednoduchý DI kontejner (`register/resolve`) | `core/container.py` |
| Jeden proces uvicorn `--workers 1` za nginx, systemd | `systemd/novuserver.service` |
| Lokální úložiště pod sdíleným datovým adresářem | `modules/storage/storage_backend.py` (`LocalStorageBackend`, `core/paths.storage_root`) |
| Nasazení: git push do bare repa na serveru → checkout → deploy.sh → health → rollback | `deploy/README.md`, `deploy/remote/novu-deploy.sh` |
| Síť: 1 nftables soubor, 4 nginx vhosty, zóny přes hlavičku z nginx | `ops/firewall/`, `ops/nginx/`, `core/network_zones.py` |

## 5. Kde je složitost (závěr z faktů)

Složitost NovuBuilderu **není v doménovém kódu**, ale v:

1. **Runtime topologii** – 3 zónové instance API + samostatná gateway s vlastním Redisem + Garage + 2 workery + 2 WG sítě + 2 varianty firewallu. NovuServer zvládá podobné požadavky jedním procesem.
2. **Governance vrstvě** – zmrazené kontrakty, baseline middleware a bezpečnostního povrchu, import-linter, porty a wiring, release gate. Každá změna vyžaduje aktualizaci baseline.
3. **Dokumentaci a procesu** – desítky auditů a plánů; celý aktuální milník řeší jen nasazení infrastruktury.

Předpoklad (neověřeno během): značná část infrastruktury pro pilot s jedním serverem a malým počtem uživatelů není potřeba.

## 6. Navrhovaná cílová architektura (podle NovuServeru)

**Provoz (jeden server Hetzner):**
- systemd: `novubuilder-api` (uvicorn, 127.0.0.1) a `novubuilder-worker` (stejný kód, jiný entrypoint).
- PostgreSQL lokálně; Redis jen pokud je potřeba fronta (jinak fronta v PostgreSQL).
- Fotky a velká data: lokální adresář na Hetzner Volume / storage poolu (např. `/srv/novubuilder/data`), `LocalStorageBackend` podle NovuServeru; podepsané krátkodobé URL zůstávají přes API.
- nginx: veřejný vhost (web + API s JWT/cookie), správa přes WireGuard; jeden nftables soubor.
- Nasazení stejným frameworkem jako NovuServer (`deploy/deploy.sh` + `services/novubuilder.conf`).
- Zálohy: `pg_dump` + rsync/restic datového adresáře mimo server.

**Kód:**
- Moduly ve tvaru NovuServeru (`register.py`, `MODULE_META`, závislosti deklarované, ne vynucované linterem).
- **Deterministické jádro:** zakázka → položky z katalogu prací → ceník/profil → kalkulace → nabídka/export. Bez AI musí fungovat celé.
- **AI jako pomocník:** modul, který z fotek navrhne položky a míry; uživatel potvrdí; cenu počítá vždy jádro.
- **Obory jako balíčky dat:** řemeslné práce, stavebnictví = katalog prací, jednotky, pravidla výpočtu, šablony nabídek. Nový obor = nová data, ne nový kód.

**Škálování později (jen když bude potřeba):** worker na druhý server → druhý API server za nginx → teprve pak S3 kompatibilní úložiště (rozhraní `StorageBackend` to dovolí bez změny modulů).

## 7. Co převzít z NovuBuilderu

- Doménové modely a logiku: `catalog` (work catalog, pricebook, pricing profile), `quoting` (návrhy, varianty, přepočet), `cases` (stavový automat), `media` (fotky, značky), `exports`.
- Seed data katalogu a testy doménové logiky.
- Z bezpečnosti jen to, co má NovuServer také (JWT, rate limit, zóny přes nginx), bez samostatné BFF služby.

Kandidáti k vyřazení v pilotu: `src/gateway`, Garage, zónové instance `nc-api@`, `nc-gateway-redis`, `nc-egress-refresh`, druhá WG síť, varianta A firewallu, zmrazené baseline kontraktů (nahradit běžnými testy API).

## 8. Varianty provedení

| Varianta | Popis | Hodnocení |
|---|---|---|
| **A (doporučeno)** | Nový repozitář podle šablony NovuServeru, doménová logika převzatá po modulech | čistý start, nejmenší dědictví; vyžaduje přenos a nové testy |
| B | Zjednodušit stávající repozitář na místě | zachová historii; odstraňování vrstev je pracné a riskantní |
| C | NovuBuilder jako modul(y) v NovuServeru | nejméně infrastruktury; míchá produkty a jejich releasy |

## 9. Dopad na plán

Milník MS-00001 (TK-00044 až TK-00054) nasazuje infrastrukturu, kterou cílový stav opouští. Doporučeno úlohy pozastavit do rozhodnutí o variantě; zrušení navrhnout až v revizi plánu.

## 10. Otevřená rozhodnutí

1. Varianta A / B / C.
2. Osud MS-00001.
3. Zůstává desktop Qt a webový admin?
4. Typ serveru Hetzner (Cloud + Volume, nebo dedikovaný se ZFS poolem).
5. První obor pro pilot (řemeslo / stavebnictví).

## 11. Co nebylo ověřeno

Build, testy ani CI nebyly v rámci této analýzy spuštěny. Stav pracovní kopie nebyl zjištěn (viz kap. 2). Počty souborů jsou z výpisu souborového systému k 2026-11-14.
