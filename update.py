"""

Exemple:
  python update.py --login                       # prima data: autentificare Copernicus
  python update.py                               # o rulare pentru azi
  python update.py --date 2026-08-20             # o rulare pentru o data din trecut
  python update.py --backfill 2026-05-01 2026-11-28 --every 30   # construieste istoricul
  python update.py --loop --every 5              # ruleaza la nesfarsit, la fiecare 5 zile (Docker)
  python update.py --no-download                 # refoloseste rasterele deja descarcate (test)
"""
import argparse
import json
import logging
import os
import sqlite3
import time
import traceback
from datetime import date, datetime, timedelta
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from rasterio.enums import Resampling

import config
import ml_features

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("update")

DB = Path(os.environ.get("TW_DB", config.DATA / "timberwatch.gpkg"))
RUNS = config.DATA / "runs"
WEB = os.environ.get("TW_WEB")                    # folderul web/public/data (optional)
FEREASTRA_ZILE = int(os.environ.get("TW_FEREASTRA", 45))
ACOPERIRE_MIN = 0.25    # sub 25% padure vizibila fara nori/zapada -> rularea nu e concludenta
ZILE_ACTIVA = 90        # o alerta nevazuta de 90 de zile devine "veche"
# Detectie doar in sezonul de vegetatie: toamna fagii pierd frunzele la date diferite
# de la an la an (= scadere de NDVI care arata ca o taiere), iarna e zapada.
LUNI_SEZON = {int(x) for x in os.environ.get("TW_LUNI", "5,6,7,8,9").split(",")}


# ================================================================ perioade
def cu_un_an_inainte(d):
    try:
        return d.replace(year=d.year - 1)
    except ValueError:              # 29 februarie
        return d.replace(year=d.year - 1, day=28)


def ferestre(ziua):
    dupa = (ziua - timedelta(days=FEREASTRA_ZILE), ziua)
    inainte = (cu_un_an_inainte(dupa[0]), cu_un_an_inainte(dupa[1]))
    return inainte, dupa


# ================================================================ descarcare
def conectare():
    import openeo
    return openeo.connect(config.OPENEO_URL).authenticate_oidc()


def descarca(run_dir, inainte, dupa):
    import ml_step1_download as dl
    conn = conectare()
    for nume, per in (("s2_before.tif", inainte), ("s2_after.tif", dupa)):
        per = [per[0].isoformat(), per[1].isoformat()]
        log.info("openEO: %s %s ...", nume, per)
        dl.s2_composite(conn, per).execute_batch(
            outputfile=run_dir / nume, title=f"TimberWatch update {run_dir.name} {nume}")
    # straturile statice (padure, relief) se descarca o singura data
    for nume, col, band, met in (("worldcover.tif", config.COLECTIE_WORLDCOVER, "MAP", "near"),
                                 ("dem.tif", config.COLECTIE_DEM, "DEM", "bilinear")):
        if not (config.ML_DIR / nume).exists():
            config.ML_DIR.mkdir(parents=True, exist_ok=True)
            log.info("openEO: %s (o singura data) ...", nume)
            dl.static_layer(conn, col, band, met).execute_batch(outputfile=config.ML_DIR / nume)


def incarca_stack(run_dir):
    """La fel ca ml_features.load_stack(), dar cu rasterele S2 ale rularii."""
    import rasterio
    with rasterio.open(run_dir / "s2_before.tif") as src:
        ref = src.profile.copy()
        before = src.read().astype("float32")
    after = ml_features._read_aligned(run_dir / "s2_after.tif", ref, Resampling.nearest)
    wc = ml_features._read_aligned(config.ML_DIR / "worldcover.tif", ref, Resampling.nearest)[0]
    dem = ml_features._read_aligned(config.ML_DIR / "dem.tif", ref, Resampling.bilinear)[0]
    for arr in (before, after):
        arr[arr <= 0] = np.nan
    return {"before": before, "after": after, "worldcover": wc, "dem": dem, "profile": ref}


def acoperire(stack):
    """Ce fractie din padure e vizibila (fara nori/zapada) in AMBELE compozite."""
    padure = stack["worldcover"] == 10
    ok = np.isfinite(stack["before"][0]) & np.isfinite(stack["after"][0])
    return float((ok & padure).sum() / max(padure.sum(), 1))


# ================================================================ model
RAPORT_SWIR = 0.6   # filtrul de ceata, ca in filter_haze.py


def filtru_ceata(alerte, stack):
    """Scoate alertele care sunt ceata / nor subtire, nu taieri (vezi filter_haze.py).
    Taiere: SWIR (B12) creste mai mult decat rosul (B04). Ceata: albastrul creste mai mult
    decat rosul, sau SWIR aproape nu se schimba."""
    if not len(alerte):
        return alerte, 0
    from rasterio.features import rasterize
    from scipy import ndimage
    ref = stack["profile"]
    g = alerte.to_crs(ref["crs"])
    ids = rasterize(((geom, i + 1) for i, geom in enumerate(g.geometry)),
                    out_shape=(ref["height"], ref["width"]), transform=ref["transform"],
                    fill=0, dtype="int32")
    idx = np.arange(1, len(g) + 1)
    B = ml_features.B

    def medie(arr):
        ok = np.isfinite(arr)
        with np.errstate(invalid="ignore", divide="ignore"):
            return ndimage.sum(np.where(ok, arr, 0), ids, idx) / ndimage.sum(ok, ids, idx)

    def crestere(banda):
        return medie(stack["after"][B[banda]]) - medie(stack["before"][B[banda]])

    d02, d04, d12 = crestere("B02"), crestere("B04"), crestere("B12")
    with np.errstate(invalid="ignore", divide="ignore"):
        raport = np.where(d04 > 0, d12 / d04, np.nan)
    ceata = (d02 - d04 > 0) | (raport < RAPORT_SWIR)
    return alerte[~ceata].copy(), int(ceata.sum())


def clasifica(cand):
    if config.ML_MODEL.exists() and len(cand):
        import joblib
        b = joblib.load(config.ML_MODEL)
        cand["probability"] = b["model"].predict_proba(cand[b["features"]].fillna(b["medians"]))[:, 1].round(3)
        return cand[cand["probability"] >= config.ML_PRAG_PROBABILITATE].copy()
    log.info("Nu exista model.joblib -> pastrez toti candidatii (fara probabilitate)")
    cand["probability"] = np.nan
    return cand


# ================================================================ baza de date
def straturi():
    if not DB.exists():
        return []
    import pyogrio
    return [l[0] for l in pyogrio.list_layers(DB)]


def citeste_istoric():
    if "alerte_istoric" in straturi():
        return gpd.read_file(DB, layer="alerte_istoric").to_crs(3844)
    return gpd.GeoDataFrame(
        {"alert_id": pd.Series(dtype=str), "prima_detectare": pd.Series(dtype=str),
         "ultima_detectare": pd.Series(dtype=str), "n_detectari": pd.Series(dtype=int),
         "probability": pd.Series(dtype=float), "area_ha": pd.Series(dtype=float),
         "ndvi_drop": pd.Series(dtype=float)},
        geometry=gpd.GeoSeries([], crs=3844))


def urmareste(alerte, ziua):
    """Leaga alertele noi de zonele deja cunoscute. Returneaza (istoric, detectari, n_noi)."""
    ist = citeste_istoric()
    zi = ziua.isoformat()
    detectari, noi = [], []
    contor = 0
    for _, a in alerte.to_crs(3844).iterrows():
        g = a.geometry
        hit = ist.index[ist.intersects(g.buffer(20))] if len(ist) else []
        if len(hit):
            i = hit[0]
            if ist.at[i, "ultima_detectare"] != zi:
                ist.at[i, "n_detectari"] = int(ist.at[i, "n_detectari"]) + 1
            ist.at[i, "ultima_detectare"] = zi
            ist.at[i, "probability"] = np.nanmax([ist.at[i, "probability"], a["probability"]])
            ist.at[i, "geometry"] = ist.at[i, "geometry"].union(g)
            ist.at[i, "area_ha"] = round(ist.at[i, "geometry"].area / 1e4, 2)
            ist.at[i, "ndvi_drop"] = round(float(a["ndvi_drop"]), 2)
            aid = ist.at[i, "alert_id"]
        else:
            contor += 1
            aid = f"TW-{ziua:%Y%m%d}-{contor:03d}"
            noi.append({"alert_id": aid, "prima_detectare": zi, "ultima_detectare": zi,
                        "n_detectari": 1, "probability": a["probability"],
                        "area_ha": round(g.area / 1e4, 2), "ndvi_drop": round(float(a["ndvi_drop"]), 2),
                        "geometry": g})
        detectari.append({"alert_id": aid, "probability": a["probability"],
                          "area_ha": round(g.area / 1e4, 2), "ndvi_drop": round(float(a["ndvi_drop"]), 2),
                          "geometry": g})
    if noi:
        ist = pd.concat([ist, gpd.GeoDataFrame(noi, geometry="geometry", crs=3844)], ignore_index=True)
    ist = gpd.GeoDataFrame(ist, geometry="geometry", crs=3844)
    det = gpd.GeoDataFrame(detectari, geometry="geometry", crs=3844) if detectari else None
    return ist, det, contor


def context_paduri_virgine(gdf):
    """Adauga padurea virgina in care cade zona + distanta pana la cea mai apropiata."""
    gdf = gdf.copy()
    gdf["padure_virgina"] = None
    gdf["dist_padure_virgina_m"] = np.nan
    if "paduri_virgine" not in straturi() or not len(gdf):
        return gdf
    pv = gpd.read_file(DB, layer="paduri_virgine").to_crs(3844)[["nume", "categorie", "geometry"]]
    j = gpd.sjoin_nearest(gdf[["geometry"]], pv, how="left", distance_col="d")
    j = j[~j.index.duplicated()]
    gdf["dist_padure_virgina_m"] = j["d"].round(0)
    inside = j["d"] == 0
    gdf.loc[inside, "padure_virgina"] = j.loc[inside, "nume"] + " (" + j.loc[inside, "categorie"] + ")"
    return gdf


def salveaza(run, ist, det):
    DB.parent.mkdir(parents=True, exist_ok=True)
    if ist is not None and len(ist):
        ist = context_paduri_virgine(ist)
        ist.to_crs(4326).to_file(DB, layer="alerte_istoric", driver="GPKG")  # rescrie doar stratul
    with sqlite3.connect(DB) as con:
        pd.DataFrame([run]).to_sql("rulari", con, if_exists="append", index=False)
        if det is not None and len(det):
            d = pd.DataFrame(det.drop(columns="geometry"))
            d.insert(0, "run_id", run["run_id"])
            d.to_sql("detectari", con, if_exists="append", index=False)
    return ist


# ================================================================ export site
def exporta_web(web, run, ist, det, stack):
    web = Path(web)
    (web / "runs").mkdir(parents=True, exist_ok=True)
    t1, t2 = run["inainte_end"], run["dupa_end"]
    fname = f"runs/alerts_{run['run_id']}.geojson"

    if det is not None and len(det):
        info = ist.drop(columns="geometry").set_index("alert_id")
        out = det.copy()
        for c in ("prima_detectare", "n_detectari", "padure_virgina", "dist_padure_virgina_m"):
            out[c] = out["alert_id"].map(info[c])
        out = out.rename(columns={"area_ha": "ha"})
        out["id"] = out["alert_id"]
        out["t1"], out["t2"] = t1, t2
        out = out.to_crs(4326)
        try:   # imagini inainte/dupa pentru popup (refolosim codul din export_to_web)
            import export_to_web
            ml_features.load_stack = lambda: stack
            (web / "img" / run["run_id"]).mkdir(parents=True, exist_ok=True)
            export_to_web.make_images(out, web / "img" / run["run_id"])
            out["img_before"] = f"img/{run['run_id']}/" + out["id"] + "_before.png"
            out["img_after"] = f"img/{run['run_id']}/" + out["id"] + "_after.png"
        except Exception as e:
            log.warning("Fara imagini: %s", e)
        out.to_file(web / fname, driver="GeoJSON")
    else:
        (web / fname).write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")

    idx_p = web / "index.json"
    idx = json.loads(idx_p.read_text(encoding="utf-8")) if idx_p.exists() else {"counties": {}}
    for c in config.WEB_JUDETE:
        per = [p for p in idx["counties"].get(c, []) if not (p["t1"] == t1 and p["t2"] == t2)]
        per.append({"t1": t1, "t2": t2, "file": fname, "run": run["run_id"]})
        # rularile automate primele (cea mai noua sus), apoi analizele anuale
        auto = sorted([p for p in per if p.get("run")], key=lambda p: p["run"], reverse=True)
        idx["counties"][c] = auto + [p for p in per if not p.get("run")]
    idx["updated"] = datetime.now().isoformat(timespec="minutes")
    idx_p.write_text(json.dumps(idx, indent=2, ensure_ascii=False), encoding="utf-8")

    with sqlite3.connect(DB) as con:
        rulari = pd.read_sql("select * from rulari order by data_rulare", con)
    prag = (date.fromisoformat(run["data_rulare"]) - timedelta(days=ZILE_ACTIVA)).isoformat()
    activ = ist[ist["ultima_detectare"] >= prag] if len(ist) else ist
    hist = {"updated": idx["updated"], "zone_unice": int(len(ist)), "zone_active": int(len(activ)),
            "ha_total": round(float(ist["area_ha"].sum()), 1) if len(ist) else 0,
            "rulari": rulari.where(rulari.notna(), None).to_dict(orient="records")}
    (web / "history.json").write_text(json.dumps(hist, indent=1, ensure_ascii=False), encoding="utf-8")
    log.info("Site actualizat: %s, index.json, history.json", fname)


def reset_istoric(web):
    """Sterge rularile automate: tabelele de istoric din baza si fisierele lor de pe site."""
    import shutil
    if DB.exists():
        with sqlite3.connect(DB) as con:
            for t in ("rulari", "detectari"):
                con.execute(f'DROP TABLE IF EXISTS "{t}"')
        if "alerte_istoric" in straturi():
            with sqlite3.connect(DB) as con:   # stratul GPKG: tabela + inregistrarile de metadate
                con.execute('DROP TABLE IF EXISTS "alerte_istoric"')
                for meta in ("gpkg_contents", "gpkg_geometry_columns"):
                    con.execute(f"DELETE FROM {meta} WHERE table_name='alerte_istoric'")
                for t in [r[0] for r in con.execute(
                        "SELECT name FROM sqlite_master WHERE name LIKE 'rtree_alerte_istoric%'")]:
                    con.execute(f'DROP TABLE IF EXISTS "{t}"')
    shutil.rmtree(RUNS, ignore_errors=True)
    if web:
        web = Path(web)
        shutil.rmtree(web / "runs", ignore_errors=True)
        idx_p = web / "index.json"
        if idx_p.exists():
            idx = json.loads(idx_p.read_text(encoding="utf-8"))
            for c, per in idx.get("counties", {}).items():
                idx["counties"][c] = [p for p in per if not p.get("run")]
            idx_p.write_text(json.dumps(idx, indent=2, ensure_ascii=False), encoding="utf-8")
        for f in (web / "img").glob("*"):
            if f.is_dir() and f.name.isdigit():
                shutil.rmtree(f, ignore_errors=True)
        (web / "history.json").unlink(missing_ok=True)
    log.info("Istoricul rularilor automate a fost sters. Catalogul padurilor virgine a ramas.")


# ================================================================ o rulare
def ruleaza(ziua, descarcare=True, web=WEB):
    inainte, dupa = ferestre(ziua)
    run_id = f"{ziua:%Y%m%d}"
    run_dir = RUNS / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    run = {"run_id": run_id, "data_rulare": ziua.isoformat(),
           "inainte_start": inainte[0].isoformat(), "inainte_end": inainte[1].isoformat(),
           "dupa_start": dupa[0].isoformat(), "dupa_end": dupa[1].isoformat(),
           "acoperire_pct": None, "n_candidati": 0, "n_alerte": 0, "n_noi": 0,
           "status": "ok", "pornit_la": datetime.now().isoformat(timespec="seconds")}
    log.info("=== Rulare %s: inainte %s..%s | dupa %s..%s", run_id, run["inainte_start"],
             run["inainte_end"], run["dupa_start"], run["dupa_end"])
    ist = det = stack = None
    if dupa[0].month not in LUNI_SEZON or dupa[1].month not in LUNI_SEZON:
        run["status"] = "in_afara_sezonului"
        log.info("Fereastra iese din sezonul de vegetatie (luni %s) - nu rulez detectia.",
                 sorted(LUNI_SEZON))
        salveaza(run, None, None)
        return run
    try:
        if descarcare:
            descarca(run_dir, inainte, dupa)
        stack = incarca_stack(run_dir)
        run["acoperire_pct"] = round(100 * acoperire(stack), 1)
        log.info("Padure vizibila fara nori/zapada: %.1f%%", run["acoperire_pct"])
        if run["acoperire_pct"] < 100 * ACOPERIRE_MIN:
            run["status"] = "acoperire_insuficienta"
        else:
            cand = ml_features.build_candidates(stack)
            run["n_candidati"] = int(len(cand))
            alerte = clasifica(cand)
            alerte, n_ceata = filtru_ceata(alerte, stack)
            if n_ceata:
                log.info("Filtrul de ceata a scos %d alerte", n_ceata)
            run["n_alerte"] = int(len(alerte))
            ist, det, run["n_noi"] = urmareste(alerte, ziua)
            log.info("Candidati %d -> alerte %d (noi: %d, zone in istoric: %d)",
                     run["n_candidati"], run["n_alerte"], run["n_noi"], len(ist))
    except Exception as e:
        msg = str(e).splitlines()[0][:200]
        run["status"] = "fara_imagini" if "NoDataAvailable" in repr(e) else f"eroare: {msg}"
        log.error("Rulare esuata: %s", msg)
        traceback.print_exc()

    ist = salveaza(run, ist, det)
    if web and run["status"] == "ok":
        exporta_web(web, run, ist, det, stack)
    log.info("=== Gata %s: %s", run_id, run["status"])
    return run


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", type=date.fromisoformat, help="data rularii (implicit azi)")
    ap.add_argument("--backfill", nargs=2, type=date.fromisoformat, metavar=("DE_LA", "PANA_LA"))
    ap.add_argument("--every", type=int, default=int(os.environ.get("TW_EVERY_DAYS", 5)),
                    help="zile intre rulari (backfill / loop)")
    ap.add_argument("--loop", action="store_true", help="ruleaza periodic, la nesfarsit")
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--web", default=WEB, help="folderul web/public/data")
    ap.add_argument("--login", action="store_true", help="doar autentificare Copernicus")
    ap.add_argument("--reset-istoric", action="store_true",
                    help="sterge tot istoricul rularilor automate (baza + site); catalogul ramane")
    a = ap.parse_args()

    if a.reset_istoric:
        reset_istoric(a.web)
        return
    if a.login:
        conectare()
        log.info("Autentificat. Tokenul ramane salvat pentru rularile automate.")
        return
    if a.backfill:
        d = a.backfill[0]
        while d <= a.backfill[1]:
            ruleaza(d, not a.no_download, a.web)
            d += timedelta(days=a.every)
        return
    if a.loop:
        while True:
            ruleaza(date.today(), not a.no_download, a.web)
            log.info("Urmatoarea rulare peste %d zile", a.every)
            time.sleep(a.every * 86400)
    ruleaza(a.date or date.today(), not a.no_download, a.web)


if __name__ == "__main__":
    main()