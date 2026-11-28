"""
filter_haze.py - scoate alertele care sunt de fapt ceata / nor subtire, nu taieri.

Ideea (ca la HOT, Haze Optimized Transform, Zhang et al. 2002):
  - ceata si norii subtiri sunt albastrui: albastrul (B02) creste MAI MULT decat rosul (B04)
  - solul gol al unei taieri e maroniu-roscat: rosul (B04) creste MAI MULT decat albastrul
  - la o taiere, infrarosul SWIR (B12) creste MAI MULT decat rosul: solul gol si resturile
    de lemn sunt foarte stralucitoare in SWIR; ceata trece aproape neobservata in SWIR
Comparam cresterile ABSOLUTE (reflectanta x 10000), nu relative.
O alerta e "ceata" daca:
    (crestere B02) - (crestere B04) > PRAG          albastrul creste mai mult decat rosul
 sau (crestere B12) / (crestere B04) < RAPORT_SWIR  SWIR-ul aproape nu se schimba
Pragurile sunt calibrate pe zone verificate vizual (TW-143, TW-146 ceata; TW-001, TW-004, TW-084 taieri).

    python filter_haze.py              # arata tabelul si scrie alertele filtrate
    python filter_haze.py --doar-tabel # doar tabelul, nu schimba nimic

Apoi:  python export_to_web.py "C:\\CASSINI\\web\\public\\data"
"""
import argparse
import shutil

import geopandas as gpd
import numpy as np
from rasterio.features import rasterize
from scipy import ndimage

import config
import ml_features

PRAG = 0          # albastrul creste mai mult decat rosul
RAPORT_SWIR = 0.6 # la taieri B12/B04 > 1.4, la ceata < 0.6
CONTROL = ["TW-143", "TW-146", "TW-001", "TW-004", "TW-084"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doar-tabel", action="store_true")
    ap.add_argument("--prag", type=float, default=PRAG)
    ap.add_argument("--raport", type=float, default=RAPORT_SWIR)
    a = ap.parse_args()

    alerte = gpd.read_file(config.ALERTS_FILE)
    stack = ml_features.load_stack()
    ref = stack["profile"]
    g = alerte.to_crs(ref["crs"])
    ids = rasterize(((geom, i + 1) for i, geom in enumerate(g.geometry)),
                    out_shape=(ref["height"], ref["width"]), transform=ref["transform"],
                    fill=0, dtype="int32")
    idx = np.arange(1, len(g) + 1)
    B = ml_features.B

    def medie(arr):
        ok = np.isfinite(arr)
        s = ndimage.sum(np.where(ok, arr, 0), ids, idx)
        n = ndimage.sum(ok, ids, idx)
        with np.errstate(invalid="ignore", divide="ignore"):
            return s / n

    def crestere(banda):
        return medie(stack["after"][B[banda]]) - medie(stack["before"][B[banda]])

    alerte["d_b02"] = np.round(crestere("B02"))
    alerte["d_b04"] = np.round(crestere("B04"))
    alerte["d_b12"] = np.round(crestere("B12"))
    alerte["albastru_minus_rosu"] = alerte["d_b02"] - alerte["d_b04"]
    with np.errstate(invalid="ignore", divide="ignore"):
        alerte["swir_pe_rosu"] = np.round(alerte["d_b12"] / alerte["d_b04"].where(alerte["d_b04"] > 0), 2)
    alerte["ceata"] = (alerte["albastru_minus_rosu"] > a.prag) | (alerte["swir_pe_rosu"] < a.raport)

    cols = ["id", "area_ha", "probability", "d_b02", "d_b04", "d_b12", "albastru_minus_rosu", "swir_pe_rosu", "ceata"]
    cols = [c for c in cols if c in alerte.columns]
    t = alerte.sort_values("swir_pe_rosu")[cols]
    print("Cele mai probabile zone cu ceata (SWIR/rosu mic):")
    print(t.head(25).to_string(index=False))
    print("\nZone de control (TW-143, TW-146 = suspecte de ceata; TW-001, TW-004, TW-084 = probabil taieri):")
    print(t[t["id"].isin(CONTROL)].to_string(index=False))
    n = int(alerte["ceata"].sum())
    print(f"\nAlerte: {len(alerte)}  ->  marcate ceata/nor: {n}  ->  raman: {len(alerte) - n}")
    if n:
        print("Marcate:", ", ".join(alerte.loc[alerte["ceata"], "id"].astype(str)))

    if a.doar_tabel:
        print("\n(--doar-tabel: nu am schimbat nimic)")
        return
    backup = config.ALERTS_FILE.with_name("alerts_nefiltrat.geojson")
    if not backup.exists():
        shutil.copy(config.ALERTS_FILE, backup)
        print(f"Copie de siguranta: {backup}")
    alerte[~alerte["ceata"]].drop(columns=["ceata"]).to_file(config.ALERTS_FILE, driver="GeoJSON")
    print(f"Scris {config.ALERTS_FILE} (fara zonele cu ceata). Urmeaza: python export_to_web.py ...")


if __name__ == "__main__":
    main()