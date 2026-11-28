"""Pregateste stratul Natura 2000 pentru site: data/natura2000.geojson (WGS84, properties: code, name).

1. Descarcati limitele Natura 2000 de la Agentia Europeana de Mediu (EEA):
   cautati "Natura 2000 spatial data" pe eea.europa.eu -> fisier shapefile sau GeoPackage.
2. Rulati:
       python make_natura.py "C:\\cale\\catre\\Natura2000.shp" "C:\\CASSINI\\web\\public\\data"

Pastreaza doar siturile din Romania care se intersecteaza cu zona analizata (config.ML_ZONA),
ca fisierul sa fie mic si harta rapida.
"""
import sys
from pathlib import Path

import geopandas as gpd
from shapely.geometry import box

import config


def pick(cols, *names):
    for n in names:
        for c in cols:
            if c.lower() == n.lower():
                return c
    raise SystemExit(f"Nu gasesc niciuna dintre coloanele {names}. Coloane disponibile: {list(cols)}")


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    src = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else config.DATA / "web"
    out.mkdir(parents=True, exist_ok=True)

    z = config.ML_ZONA
    zona = box(z["west"], z["south"], z["east"], z["north"])
    print(f"Citesc {src} ...")
    gdf = gpd.read_file(src, bbox=gpd.GeoSeries([zona], crs=4326))
    if gdf.crs is not None and gdf.crs.to_epsg() != 4326:
        gdf = gdf.to_crs(4326)
    gdf = gdf[gdf.intersects(zona)]

    code_col = pick(gdf.columns, "SITECODE", "site_code", "code")
    name_col = pick(gdf.columns, "SITENAME", "site_name", "name")
    gdf = gdf[gdf[code_col].astype(str).str.startswith("RO")]

    res = gpd.GeoDataFrame({"code": gdf[code_col].astype(str), "name": gdf[name_col].astype(str)},
                           geometry=gdf.geometry.simplify(0.0003, preserve_topology=True), crs=4326)
    res = res.dissolve(by="code", aggfunc="first").reset_index()
    res.to_file(out / "natura2000.geojson", driver="GeoJSON")
    print(f"Situri Natura 2000 in zona: {len(res)} -> {out / 'natura2000.geojson'}")
    print(res[["code", "name"]].to_string(index=False))


if __name__ == "__main__":
    main()