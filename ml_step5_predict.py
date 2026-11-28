"""ML PASUL 5: aplica modelul pe toti candidatii si scrie alertele pentru harta.

    python ml_step5_predict.py

Iesire: data/alerts.geojson  (doar candidatii cu probabilitate >= prag, cu campul "probability")
"""
import joblib
import geopandas as gpd

import config


def main():
    bundle = joblib.load(config.ML_MODEL)
    model, feats, med = bundle["model"], bundle["features"], bundle["medians"]

    cand = gpd.read_file(config.ML_CANDIDATI)
    X = cand[feats].fillna(med)
    cand["probability"] = model.predict_proba(X)[:, 1].round(3)

    alerts = cand[cand["probability"] >= config.ML_PRAG_PROBABILITATE].copy()
    alerts = alerts.sort_values("probability", ascending=False).reset_index(drop=True)
    alerts["id"] = [f"TW-{i + 1:03d}" for i in range(len(alerts))]
    alerts["area_ha"] = alerts["area_ha"].round(2)
    alerts["ndvi_drop"] = alerts["ndvi_drop"].round(2)
    alerts["date_before"] = config.ETICHETA_INAINTE
    alerts["date_after"] = config.ETICHETA_DUPA
    alerts["protected_area"] = None   # completat de Membrul 2 (Natura 2000)
    alerts["priority"] = "unknown"    # completat de Membrul 2
    alerts["img_before"] = "img/" + alerts["id"] + "_before.png"
    alerts["img_after"] = "img/" + alerts["id"] + "_after.png"

    cols = ["id", "cand_id", "probability", "area_ha", "ndvi_drop", "date_before", "date_after",
            "protected_area", "priority", "img_before", "img_after", "geometry"]
    alerts[cols].to_crs(4326).to_file(config.ALERTS_FILE, driver="GeoJSON")

    print(f"Candidati: {len(cand)}  ->  alerte (p >= {config.ML_PRAG_PROBABILITATE}): {len(alerts)}")
    print(alerts[["id", "probability", "area_ha", "ndvi_drop"]].head(10).to_string(index=False))
    print(f"Scris -> {config.ALERTS_FILE}")


if __name__ == "__main__":
    main()