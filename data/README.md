# Data sources

Every file in `data/` is static reference data. No AI output is stored here.

| File / folder | What | Source | Licence | Downloaded |
|---|---|---|---|---|
| `bkk_roads.json.gz` | Every named highway way inside the Bangkok bounding box (name, alt/old/official names, geometry) | OpenStreetMap via Overpass API, built by `backend/scripts/build_osm_index.py` | ODbL, © OpenStreetMap contributors | date is stored in the file (`built`) |
| `osm_cache/*.json` | Cached answers from Overpass and Nominatim (road/soi geometry, place points, district polygons). Each file stores the query and `fetched_at` | OpenStreetMap (Overpass API, Nominatim) | ODbL, © OpenStreetMap contributors | per file, `fetched_at` |
| `backend/app/reference/districts.py` | Names of the 50 districts (เขต) of Bangkok | Bangkok Metropolitan Administration administrative list | public information | 2026-11-29 |

Map tiles in the web app are loaded live from tile.openstreetmap.org (© OpenStreetMap contributors).

## Live feeds (pulled at run time, never stored in advance)

| Feed | Endpoint | Schedule |
|---|---|---|
| Air4Thai PM2.5 (Pollution Control Department) | `air4thai.pcd.go.th/services/getNewAQI_JSON.php` | hourly |
| MWA pipe repairs / water outages (GIS 1125) | `gisonline.mwa.co.th/GIS1125/SRC/src/06-Map MWA/rest/services/content-proxy-search.php` | every 15 min |
| MEA planned power outages (HTML table) | `mea.or.th/public-relations/power-outage-notifications/power-outage-maintainence-announcement` | hourly |
| Longdo Traffic events | `event.longdo.com/feed/json` | every 5 min |

Only Bangkok items that have not ended are sent to the AI, each item once, at most `SYNC_MAX_NEW_PER_RUN` per feed per run.

## Prepared input data

None. The repository holds no demo households and no prepared notice texts: notices come from the live feeds above or are pasted by the admin, and households sign up through the form.

## Air4Thai TLS intermediate (`data/certs/lets-encrypt-yr1.pem`)

`air4thai.pcd.go.th` serves a leaf issued by Let's Encrypt **YR1** but sends a mismatched Sectigo chain, so Python
fails with `CERTIFICATE_VERIFY_FAILED` (browsers/curl fetch the missing intermediate on their own). The public YR1
intermediate was downloaded on 2026-11-29 from the certificate's own AIA URL (`http://yr1.i.lencr.org/`), issuer
ISRG Root YR, valid until 2028-09-02, SHA-256 `13:94:96:34:…:05:75:8D:3F`. It is added to the trust store next to
`certifi`; certificate verification stays on. Replace the file if Let's Encrypt rotates the intermediate.
