"""
ml_train_efda.py - antreneaza Random Forest FARA etichetare manuala.

Etichetele vin din European Forest Disturbance Atlas (EFDA, Viana-Soto & Senf, TU Munchen,
https://zenodo.org/records/13333034), harta anuala a perturbarilor padurii 1985-2023.
Atlasul se opreste in 2023, deci:
  1. rulam acelasi pipeline pe o perioada VECHE: vara 2019 vs vara 2022
  2. fiecare candidat primeste eticheta din EFDA:
        1 = EFDA are perturbare in 2020-2022 pe >= 25% din candidat
        0 = EFDA nu are nicio perturbare in 2020-2022 in candidat
        (cazurile intre ele sunt aruncate - prea nesigure)
  3. antrenam Random Forest si il aplicam apoi pe perioada noua (2023 -> 2026)

    python ml_train_efda.py --efda /cale/romania.zip

--efda poate fi zip-ul descarcat (nu trebuie dezarhivat) sau un folder cu .tif-urile.
Modelul vechi (etichetat manual) e pastrat ca model_manual.joblib.
"""
import argparse
import logging
import re
import shutil
import zipfile
from pathlib import Path

import geopandas as gpd
import joblib
import numpy as np
import pandas as pd
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject
from scipy import ndimage
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import StratifiedKFold, cross_val_predict

import config
import ml_features

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("efda")

PERIOADA_VECHE_INAINTE = ["2019-06-01", "2019-08-31"]
PERIOADA_VECHE_DUPA = ["2022-06-01", "2022-08-31"]
ANI_PERTURBARE = (2020, 2022)
PRAG_POZITIV = 0.25
DIR = config.ML_DIR / "efda"


# ---------------------------------------------------------------- straturi EFDA
def gaseste_straturi(efda):
    """Returneaza caile GDAL pentru stratul 'latest' si 'greatest' (anul perturbarii)."""
    efda = Path(efda)
    if efda.suffix.lower() == ".zip":
        with zipfile.ZipFile(efda) as z:
            nume = [n for n in z.namelist() if n.lower().endswith((".tif", ".tiff"))]
        prefix = f"zip://{efda.resolve().as_posix()}!"
    else:
        nume = [str(p.relative_to(efda)) for p in efda.rglob("*.tif")]
        prefix = f"{efda.resolve().as_posix()}/"
    log.info("Fisiere .tif in EFDA (%d): %s", len(nume), ", ".join(Path(n).name for n in nume[:25]))

    def alege(cuvant):
        cand = [n for n in nume if cuvant in Path(n).name.lower()
                and "agent" not in Path(n).name.lower() and "severity" not in Path(n).name.lower()]
        return prefix + sorted(cand, key=len)[0] if cand else None

    latest, greatest = alege("latest"), alege("greatest")
    if not latest and not greatest:
        # rezerva: orice strat cu "year" in nume
        yr = [n for n in nume if "year" in Path(n).name.lower()]
        if not yr:
            raise SystemExit("Nu am gasit stratul cu anul perturbarii in EFDA. Trimite lista de mai sus.")
        latest = prefix + yr[0]
    return [s for s in (latest, greatest) if s]


def an_perturbare_pe_grila(straturi, ref):
    """Pentru fiecare pixel al grilei noastre: 1 daca EFDA are perturbare in ANI_PERTURBARE."""
    masca = np.zeros((ref["height"], ref["width"]), dtype=bool)
    for s in straturi:
        log.info("Citesc %s", s.split("!")[-1])
        with rasterio.open(s) as src:
            dst = np.zeros((ref["height"], ref["width"]), dtype="float32")
            reproject(source=rasterio.band(src, 1), destination=dst,
                      dst_transform=ref["transform"], dst_crs=ref["crs"],
                      resampling=Resampling.nearest, dst_nodata=0)
        an = dst.astype(int)
        log.info("  ani gasiti in zona: %s", sorted(set(np.unique(an)) - {0})[-8:])
        masca |= (an >= ANI_PERTURBARE[0]) & (an <= ANI_PERTURBARE[1])
    log.info("Pixeli perturbati %d-%d in zona: %d (%.2f%%)", *ANI_PERTURBARE,
             masca.sum(), 100 * masca.mean())
    return masca


# ---------------------------------------------------------------- date Sentinel-2 vechi
def descarca_vechi():
    DIR.mkdir(parents=True, exist_ok=True)
    lipsa = [n for n in ("s2_before.tif", "s2_after.tif") if not (DIR / n).exists()]
    if not lipsa:
        log.info("Compozitele 2019/2022 exista deja in %s", DIR)
        return
    import openeo
    import ml_step1_download as dl
    conn = openeo.connect(config.OPENEO_URL).authenticate_oidc()
    for nume, per in (("s2_before.tif", PERIOADA_VECHE_INAINTE), ("s2_after.tif", PERIOADA_VECHE_DUPA)):
        if (DIR / nume).exists():
            continue
        log.info("openEO: %s %s ...", nume, per)
        dl.s2_composite(conn, per).execute_batch(outputfile=DIR / nume,
                                                 title=f"TimberWatch EFDA {nume}")


def incarca_stack():
    with rasterio.open(DIR / "s2_before.tif") as src:
        ref = src.profile.copy()
        before = src.read().astype("float32")
    after = ml_features._read_aligned(DIR / "s2_after.tif", ref, Resampling.nearest)
    wc = ml_features._read_aligned(config.ML_DIR / "worldcover.tif", ref, Resampling.nearest)[0]
    dem = ml_features._read_aligned(config.ML_DIR / "dem.tif", ref, Resampling.bilinear)[0]
    for arr in (before, after):
        arr[arr <= 0] = np.nan
    return {"before": before, "after": after, "worldcover": wc, "dem": dem, "profile": ref}


# ---------------------------------------------------------------- etichete + model
def eticheteaza(cand, masca, ref):
    """Fractia din fiecare candidat acoperita de perturbari EFDA."""
    from rasterio.features import rasterize
    cand = cand.to_crs(ref["crs"]).reset_index(drop=True)
    ids = rasterize(((g, i + 1) for i, g in enumerate(cand.geometry)),
                    out_shape=(ref["height"], ref["width"]), transform=ref["transform"],
                    fill=0, dtype="int32")
    idx = np.arange(1, len(cand) + 1)
    total = ndimage.sum(np.ones_like(ids), ids, idx)
    pert = ndimage.sum(masca.astype(int), ids, idx)
    with np.errstate(invalid="ignore", divide="ignore"):
        cand["efda_frac"] = np.where(total > 0, pert / total, np.nan)
    cand["label"] = np.where(cand["efda_frac"] >= PRAG_POZITIV, 1,
                             np.where(cand["efda_frac"] == 0, 0, -1))
    return cand


def antreneaza(df):
    feats = ml_features.FEATURES
    df = df[df["label"] >= 0]
    X = df[feats].fillna(df[feats].median())
    y = df["label"].astype(int)
    log.info("Exemple: %d  (perturbari EFDA: %d, fara perturbare: %d)", len(df), y.sum(), (y == 0).sum())
    if y.nunique() < 2 or min(y.sum(), (y == 0).sum()) < 5:
        raise SystemExit("Prea putine exemple dintr-o clasa.")
    rf = RandomForestClassifier(n_estimators=400, min_samples_leaf=2, class_weight="balanced",
                                random_state=42, n_jobs=-1)
    folds = min(5, int(min(y.sum(), (y == 0).sum())))
    proba = cross_val_predict(rf, X, y, cv=StratifiedKFold(folds, shuffle=True, random_state=42),
                              method="predict_proba")[:, 1]
    pred = (proba >= config.ML_PRAG_PROBABILITATE).astype(int)
    print(f"\n=== Validare incrucisata ({folds} fold-uri), etichete EFDA ===")
    print(classification_report(y, pred, target_names=["fara perturbare", "perturbare"], digits=2))
    print("Matrice de confuzie [rand = real, coloana = prezis]:")
    print(confusion_matrix(y, pred))
    rf.fit(X, y)
    print("\nImportanta caracteristicilor:")
    for imp, name in sorted(zip(rf.feature_importances_, feats), reverse=True)[:10]:
        print(f"  {name:15s} {imp:.3f}  {'#' * int(imp * 100)}")
    return {"model": rf, "features": feats, "medians": X.median().to_dict(),
            "sursa_etichete": "EFDA v2.1.1 (Viana-Soto & Senf 2024), perturbari 2020-2022",
            "perioada_antrenare": [PERIOADA_VECHE_INAINTE, PERIOADA_VECHE_DUPA]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--efda", required=True, help="romania.zip sau folder cu .tif-urile EFDA")
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args()

    straturi = gaseste_straturi(a.efda)
    if not a.no_download:
        descarca_vechi()
    log.info("Calculez candidatii 2019 -> 2022 ...")
    stack = incarca_stack()
    cand = ml_features.build_candidates(stack)
    log.info("Candidati: %d", len(cand))
    masca = an_perturbare_pe_grila(straturi, stack["profile"])
    cand = eticheteaza(cand, masca, stack["profile"])
    cand.to_file(DIR / "candidates_efda.gpkg", driver="GPKG")
    bundle = antreneaza(cand)

    if config.ML_MODEL.exists() and not (config.ML_DIR / "model_manual.joblib").exists():
        shutil.copy(config.ML_MODEL, config.ML_DIR / "model_manual.joblib")
        log.info("Modelul vechi (manual) pastrat ca model_manual.joblib")
    joblib.dump(bundle, config.ML_MODEL)
    log.info("Model nou salvat -> %s", config.ML_MODEL)


if __name__ == "__main__":
    main()
