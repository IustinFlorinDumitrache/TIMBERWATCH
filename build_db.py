
import argparse
import json
import logging
import re
import sqlite3
from pathlib import Path

import geopandas as gpd
import pandas as pd

try:
    import config
    DATA_DIR = Path(config.DATA)
    ALERTS = Path(config.ALERTS_FILE)
except Exception: 
    DATA_DIR = Path("data")
    ALERTS = DATA_DIR / "alerts.geojson"

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("build_db")


JUDETE_WEB = {"AG": "arges", "SB": "sibiu", "BV": "brasov"}



_LITERE = "ăâîșțşţĂÂÎȘȚŞŢéöüőáó"


def _stricat(c):
    return "".join(bytes([b]).decode("cp1250", errors="ignore") or chr(b) for b in c.encode("utf-8"))


_REPARA = {_stricat(c): c for c in _LITERE}


def repara_text(s):
    if not isinstance(s, str):
        return s
    for rau, bun in _REPARA.items():
        s = s.replace(rau, bun)
    s = s.replace("S\x98", "Ș")
    s = re.sub(r"[\x80-\x9f]", "", s)          
    return re.sub(r"\s+", " ", s).strip() or None


def fara_diacritice(s):
    tab = str.maketrans("ăâîșțşţĂÂÎȘȚŞŢ", "aaiststAAISTST")
    return (s or "").translate(tab).lower().replace("-", " ").strip()



def citeste_catalog(cale):
    cale = str(cale)
    if cale.lower().endswith(".zip"):
        import zipfile
        with zipfile.ZipFile(cale) as z:
            shp = [n for n in z.namelist() if n.lower().endswith(".shp")][0]
        cale = f"zip://{Path(cale).resolve().as_posix()}!{shp}"
    log.info("Citesc catalogul: %s", cale)
    g = gpd.read_file(cale)
    if g.crs is None:
        g = g.set_crs(3844)                     # Stereo 70
    log.info("  %d poligoane, CRS %s", len(g), g.crs)

    for c in g.columns:
        if g[c].dtype == object and c != "geometry":
            g[c] = g[c].map(repara_text)

    cat = g["Virg_cvasi"].map({"virg": "virgină", "cvasi": "cvasivirgină"}).fillna("nespecificat")
    out = gpd.GeoDataFrame({
        "nr_catalog": g["Nr"],
        "nume": g["Nume_pad"],
        "categorie": cat,
        "judet": g["Judet"],
        "detinator": g["Detin_Adm"],
        "up": g["UP"],
        "ua": g["UA"],
        "tip_padure": g["TP"],
        "proprietate": g["Tip_propr"],
        "fundamentare": g["Studiu"],
        "amenajament_an": g["Amenaj_an"].replace(0, None),
        "altit_min": g["Altit_min"].replace(0, None),
        "altit_max": g["Altit_max"].replace(0, None),
        "suprafata_catalog_ha": g["Suprafata"],
        "unesco": g["Observ"],
    }, geometry=g.geometry.make_valid(), crs=g.crs)
    out["suprafata_gis_ha"] = (out.geometry.area / 1e4).round(2)   
    out["judet_cod"] = out["judet"].map(fara_diacritice)
    out = out.to_crs(4326)
    log.info("  virgine: %d | cvasivirgine: %d | total GIS: %.0f ha",
             (out.categorie == "virgină").sum(), (out.categorie == "cvasivirgină").sum(),
             out.suprafata_gis_ha.sum())
    return out


def citeste_evolutie(cale):
    df = pd.read_excel(cale, header=None)
    ani = [re.match(r"\d{4}", str(a)).group(0) for a in df.iloc[1, 1:] if pd.notna(a)]
    ev = pd.DataFrame({
        "an": [int(a) for a in ani],
        "virgine_ha": df.iloc[2, 1:1 + len(ani)].astype(float).values,
        "cvasivirgine_ha": df.iloc[3, 1:1 + len(ani)].astype(float).values,
        "total_ha": df.iloc[4, 1:1 + len(ani)].astype(float).round(2).values,
    })
    log.info("Evolutie catalog: %d ani (%d-%d)", len(ev), ev.an.min(), ev.an.max())
    return ev


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shp", required=True, help="ZIP-ul MMAP sau .shp")
    ap.add_argument("--evolutie", help="00.evolutie_catalog_pe_ani.xlsx")
    ap.add_argument("--alerte", default=str(ALERTS), help="alerts.geojson din pipeline")
    ap.add_argument("--natura", help="natura2000.geojson (optional)")
    ap.add_argument("--db", default=str(DATA_DIR / "timberwatch.gpkg"))
    ap.add_argument("--web", help="folderul web/public/data pentru export")
    a = ap.parse_args()

    db = Path(a.db)
    db.parent.mkdir(parents=True, exist_ok=True)


    paduri = citeste_catalog(a.shp)
    paduri.to_file(db, layer="paduri_virgine", driver="GPKG")

    stats = {"sursa": "MMAP - Catalogul național al pădurilor virgine și cvasivirgine"}
    if a.evolutie:
        ev = citeste_evolutie(a.evolutie)
        with sqlite3.connect(db) as con:
            ev.to_sql("evolutie_catalog", con, index=False, if_exists="replace")
        stats["evolutie"] = ev.to_dict(orient="records")

    if a.natura and Path(a.natura).exists():
        gpd.read_file(a.natura).to_crs(4326).to_file(db, layer="arii_protejate", driver="GPKG")
        log.info("Arii protejate adaugate")

    if a.alerte and Path(a.alerte).exists():
        alerte = gpd.read_file(a.alerte).to_crs(4326)
        if "id" not in alerte.columns:
            alerte["id"] = [f"A{i:05d}" for i in range(len(alerte))]
        alerte.to_file(db, layer="alerte", driver="GPKG")
        j = gpd.sjoin(alerte[["id", "geometry"]],
                      paduri[["nume", "categorie", "detinator", "up", "ua", "geometry"]],
                      predicate="intersects", how="inner").drop(columns="index_right")
        with sqlite3.connect(db) as con:
            pd.DataFrame(j.drop(columns="geometry")).to_sql("alerte_in_paduri_virgine", con, index=False, if_exists="replace")
        log.info("Alerte: %d, din care in paduri virgine/cvasivirgine: %d",
                 len(alerte), j["id"].nunique())
        stats["alerte_in_paduri_virgine"] = int(j["id"].nunique())
    else:
        log.info("Nu am gasit alerte (%s) - sar peste intersectie", a.alerte)

    log.info("Baza de date scrisa: %s", db.resolve())

    if a.web:
        web = Path(a.web)
        web.mkdir(parents=True, exist_ok=True)
        sel = paduri.copy()  # toata tara; site-ul incarca doar zona vizibila
        sel["geometry"] = sel.to_crs(3844).geometry.simplify(10).make_valid().to_crs(4326)
        sel = sel.rename(columns={"nume": "name", "categorie": "category",
                                  "suprafata_gis_ha": "ha", "detinator": "ocol"})
        cols = ["name", "category", "ha", "judet", "ocol", "up", "ua", "unesco", "geometry"]
        sel[cols].to_file(web / "virgin_forests.geojson", driver="GeoJSON",
                          COORDINATE_PRECISION=5)
        stats["judete_web"] = "toate"
        stats["poligoane_web"] = len(sel)
        stats["ha_web"] = round(float(sel.ha.sum()), 1)
        (web / "catalog_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1),
                                                encoding="utf-8")
        kb = (web / "virgin_forests.geojson").stat().st_size / 1024
        log.info("Export web: %d poligoane (%.0f ha), %.0f KB -> %s",
                 len(sel), stats["ha_web"], kb, web)


if __name__ == "__main__":
    main()
