"""Exporta rezultatele pipeline-ului pentru site (frontend Vite: public/data/).

Scrie in folderul dat:
    index.json                  -> ce judete au analize si pentru ce perioade (citit de src/api.js)
    alerts_<t1>_<t2>.geojson    -> zonele cu pierdere de vegetatie (WGS84)
    img/<id>_before.png, img/<id>_after.png -> imaginile inainte/dupa pentru fiecare zona

    python export_to_web.py "C:\\CASSINI\\web\\public\\data"

Fara argument, scrie in data/web/.
"""
import json
import sys
from pathlib import Path

import numpy as np
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from rasterio.transform import rowcol

import config
import ml_features

CHIP = 40  # pixeli in jurul centrului (40 x 20 m = 800 m in fiecare directie)


def rgb_chip(img, r0, r1, c0, c1):
    b = ml_features.B
    x = np.stack([img[b["B04"], r0:r1, c0:c1], img[b["B03"], r0:r1, c0:c1],
                  img[b["B02"], r0:r1, c0:c1]], axis=-1)
    return np.clip(np.nan_to_num(x) / 2500, 0, 1) ** 0.8


def make_images(alerts, out_img):
    stack = ml_features.load_stack()
    tr, crs = stack["profile"]["transform"], stack["profile"]["crs"]
    H, W = stack["before"].shape[1:]
    for (_, row), geom in zip(alerts.iterrows(), alerts.to_crs(crs).geometry):
        r, c = rowcol(tr, geom.centroid.x, geom.centroid.y)
        r0, r1, c0, c1 = max(r - CHIP, 0), min(r + CHIP, H), max(c - CHIP, 0), min(c + CHIP, W)
        polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
        for which in ("before", "after"):
            fig = plt.figure(figsize=(4, 4), dpi=100)
            ax = fig.add_axes([0, 0, 1, 1]); ax.axis("off")
            ax.imshow(rgb_chip(stack[which], r0, r1, c0, c1),
                      extent=(c0 - 0.5, c1 - 0.5, r1 - 0.5, r0 - 0.5))
            for p in polys:
                xs, ys = p.exterior.xy
                rr, cc = rowcol(tr, list(xs), list(ys))
                ax.plot(cc, rr, color="#FF6B4A", lw=1.5)
            fig.savefig(out_img / f"{row['id']}_{which}.png")
            plt.close(fig)


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else config.DATA / "web"
    (out / "img").mkdir(parents=True, exist_ok=True)

    t1 = int(config.PERIOADA_INAINTE[0][:4])
    t2 = int(config.PERIOADA_DUPA[0][:4])

    alerts = gpd.read_file(config.ALERTS_FILE).to_crs(4326)
    print(f"Alerte: {len(alerts)}  (perioada {t1} vs. {t2})")

    print("Generez imaginile inainte/dupa...")
    make_images(alerts, out / "img")

    # campurile folosite de site: ha (suprafata), t1, t2 (ani), plus restul din pipeline
    web = alerts.copy()
    web["ha"] = web["area_ha"].astype(float)
    web["t1"], web["t2"] = t1, t2
    web["img_before"] = "img/" + web["id"] + "_before.png"
    web["img_after"] = "img/" + web["id"] + "_after.png"
    if "ndvi_drop" in web:
        web["ndvi_drop"] = web["ndvi_drop"].astype(float).round(2)
    fname = f"alerts_{t1}_{t2}.geojson"
    web.to_file(out / fname, driver="GeoJSON")

    # index.json: aceeasi analiza pentru toate judetele pe care le acopera zona
    index_path = out / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {"counties": {}}
    for county in config.WEB_JUDETE:
        periods = [p for p in index["counties"].get(county, []) if not (p["t1"] == t1 and p["t2"] == t2)]
        periods.append({"t1": t1, "t2": t2, "file": fname})
        index["counties"][county] = periods
    index_path.write_text(json.dumps(index, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Gata -> {out}")
    print(f"  {fname} ({len(web)} zone), index.json (judete: {', '.join(config.WEB_JUDETE)}), img/")


if __name__ == "__main__":
    main()