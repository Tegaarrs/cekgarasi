import json
import os
import time
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import (
    adjusted_rand_score,
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_score,
)
from sklearn.metrics.pairwise import euclidean_distances
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sqlalchemy.orm import Session

from . import models

try:
    import kmedoids as _kmedoids_pkg
except ImportError:
    _kmedoids_pkg = None

# Paths to verified artifacts
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCALER_PATH = os.path.join(BASE_DIR, "artifacts", "scaler_mobil.pkl")
MODEL_PATH = os.path.join(BASE_DIR, "artifacts", "model_kmeans.pkl")
KMEDOIDS_MODEL_PATH = os.path.join(BASE_DIR, "artifacts", "model_kmedoids.pkl")
EVAL_JSON_PATH = os.path.join(BASE_DIR, "artifacts", "evaluasi_kmeans.json")

# Load production artifacts
scaler = joblib.load(SCALER_PATH)
kmeans = joblib.load(MODEL_PATH)

MEAN = scaler.mean_
SCALE = scaler.scale_
CENTERS = kmeans.cluster_centers_  # feature order: [tahun, km_ribu, harga_rp, total_fitur]

KMEDOIDS_ARTIFACT: Dict[str, Any] = (
    joblib.load(KMEDOIDS_MODEL_PATH) if os.path.isfile(KMEDOIDS_MODEL_PATH) else {}
)
MEDOID_CENTERS_Z: np.ndarray = np.asarray(
    KMEDOIDS_ARTIFACT.get("medoid_centers_z", CENTERS), dtype=float
)
MEDOID_CAR_IDS: List[int] = [int(x) for x in KMEDOIDS_ARTIFACT.get("medoid_car_ids", [206, 97, 295])]

# Cache for stats_segmen
_STATS_CACHE: Optional[Dict[int, Dict[str, Any]]] = None
_MEDOID_CARS_CACHE: Optional[Dict[int, Dict[str, Any]]] = None


def invalidate_stats_cache():
    global _STATS_CACHE, _MEDOID_CARS_CACHE
    _STATS_CACHE = None
    _MEDOID_CARS_CACHE = None


def _fallback_pam(dist_matrix: np.ndarray, k: int, random_state: int = 42):
    """Pure-NumPy PAM SWAP fallback if kmedoids C/Rust wheel is unavailable."""
    rng = np.random.default_rng(random_state)
    n = dist_matrix.shape[0]
    medoids = rng.choice(n, size=k, replace=False)
    for _ in range(50):
        d_to_med = dist_matrix[:, medoids]
        labels = d_to_med.argmin(axis=1)
        changed = False
        for cl in range(k):
            members = np.where(labels == cl)[0]
            if len(members) == 0:
                continue
            sub_dist = dist_matrix[np.ix_(members, members)].sum(axis=1)
            best_member = int(members[sub_dist.argmin()])
            if best_member != medoids[cl]:
                medoids[cl] = best_member
                changed = True
        if not changed:
            break
    d_final = dist_matrix[:, medoids]
    labels = d_final.argmin(axis=1)
    loss = float(d_final.min(axis=1).sum())
    return labels, [int(m) for m in medoids], loss


def run_fasterpam(dist_matrix: np.ndarray, k: int, random_state: int = 42) -> tuple[np.ndarray, List[int], float]:
    """Run FasterPAM (Schubert & Rousseeuw) on a precomputed distance matrix."""
    if _kmedoids_pkg is not None:
        res = _kmedoids_pkg.fasterpam(dist_matrix, k, random_state=random_state)
        return np.asarray(res.labels, dtype=int), [int(m) for m in res.medoids], float(res.loss)
    return _fallback_pam(dist_matrix, k, random_state=random_state)


def align_k3_labels(labels: np.ndarray, harga: np.ndarray, km: np.ndarray) -> tuple[np.ndarray, Dict[int, int]]:
    """Map raw K=3 cluster indices to 0=Premium, 1=Keluarga Muda, 2=Ekonomis."""
    df_tmp = pd.DataFrame({"cl": labels, "harga": harga, "km": km})
    means = df_tmp.groupby("cl")[["harga", "km"]].mean()
    id_prem = int(means["harga"].idxmax())
    sisa = means.drop(index=id_prem)
    id_eko = int(sisa["km"].idxmax())
    id_kel = int([i for i in sisa.index if i != id_eko][0])
    raw_to_seg = {id_prem: 0, id_kel: 1, id_eko: 2}
    aligned = np.array([raw_to_seg[int(c)] for c in labels], dtype=int)
    return aligned, raw_to_seg


def _z(v):
    return (np.asarray(v, float) - MEAN) / SCALE


def vektor_z(car_or_features: Any) -> np.ndarray:
    """Extract and standardize 4 features [tahun, km_ribu, harga_rp, total_fitur]."""
    if hasattr(car_or_features, "tahun"):
        tahun = float(car_or_features.tahun)
        km = float(car_or_features.jarak_tempuh_ribu_km)
        harga = float(car_or_features.harga_rp)
        total_fitur = float(getattr(car_or_features, "total_fitur", 0))
    elif isinstance(car_or_features, dict):
        tahun = float(car_or_features.get("tahun", 0))
        km = float(car_or_features.get("jarak_tempuh_ribu_km", car_or_features.get("km", 0)))
        harga = float(car_or_features.get("harga_rp", car_or_features.get("harga", 0)))
        total_fitur = float(car_or_features.get("total_fitur", 0))
    else:
        v = list(car_or_features)
        tahun, km, harga, total_fitur = float(v[0]), float(v[1]), float(v[2]), float(v[3])

    vec = np.array([tahun, km, harga, total_fitur], dtype=float)
    return (vec - MEAN) / SCALE


def jarak2(a: Any, b: Any) -> float:
    """Squared Euclidean distance between two z-vectors (or objects convertible via vektor_z)."""
    za = a if isinstance(a, np.ndarray) and a.shape == (4,) else (a if isinstance(a, np.ndarray) else vektor_z(a))
    zb = b if isinstance(b, np.ndarray) and b.shape == (4,) else (b if isinstance(b, np.ndarray) else vektor_z(b))
    return float(np.sum((np.asarray(za, dtype=float) - np.asarray(zb, dtype=float)) ** 2))


def prediksi_segmen(tahun: float, km_ribu: float, harga_rp: float, total_fitur: float) -> int:
    z_val = _z([tahun, km_ribu, harga_rp, total_fitur]).reshape(1, -1)
    return int(kmeans.predict(z_val)[0])


def prediksi_segmen_kmedoids(tahun: float, km_ribu: float, harga_rp: float, total_fitur: float) -> int:
    """Predict segment (0=Premium, 1=Keluarga Muda, 2=Ekonomis) by nearest FasterPAM medoid in Z-space."""
    z_val = _z([tahun, km_ribu, harga_rp, total_fitur])
    dists = np.linalg.norm(MEDOID_CENTERS_Z - z_val, axis=1)
    return int(dists.argmin())


def medoid_cars_info(db: Session, force_refresh: bool = False) -> Dict[int, Dict[str, Any]]:
    """Fetch the 3 real representative Medoid cars (FasterPAM K=3) keyed by segment 0, 1, 2."""
    global _MEDOID_CARS_CACHE
    if _MEDOID_CARS_CACHE is not None and not force_refresh:
        return _MEDOID_CARS_CACHE

    segs = {s.id: s for s in db.query(models.Segment).all()}
    result: Dict[int, Dict[str, Any]] = {}

    for seg_id, car_id in enumerate(MEDOID_CAR_IDS):
        car = db.query(models.Car).filter(models.Car.id == car_id).first()
        s = segs.get(seg_id)
        if car:
            merek = car.car_model.brand.nama if car.car_model and car.car_model.brand else ""
            tipe_bodi = car.car_model.tipe_bodi if car.car_model else None
            result[seg_id] = {
                "klaster": seg_id,
                "nama_pendek": s.nama_pendek if s else f"Segmen {seg_id}",
                "nama_lengkap": s.nama_lengkap if s else f"Segmen {seg_id}",
                "warna_hex": s.warna_hex if s else "#2557D6",
                "car_id": int(car.id),
                "nama_mobil": car.nama_mobil,
                "merek": merek,
                "tipe_bodi": tipe_bodi,
                "tahun": int(car.tahun),
                "jarak_tempuh_ribu_km": round(float(car.jarak_tempuh_ribu_km), 3),
                "harga_rp": int(car.harga_rp),
                "total_fitur": int(car.total_fitur),
                "transmisi": car.transmisi,
                "lokasi": car.lokasi,
                "foto_url": car.foto_url,
            }
        else:
            raw_vals = MEDOID_CENTERS_Z[seg_id] * SCALE + MEAN
            result[seg_id] = {
                "klaster": seg_id,
                "nama_pendek": s.nama_pendek if s else f"Segmen {seg_id}",
                "nama_lengkap": s.nama_lengkap if s else f"Segmen {seg_id}",
                "warna_hex": s.warna_hex if s else "#2557D6",
                "car_id": car_id,
                "nama_mobil": f"Unit Medoid #{car_id}",
                "merek": "",
                "tipe_bodi": None,
                "tahun": int(round(raw_vals[0])),
                "jarak_tempuh_ribu_km": round(float(raw_vals[1]), 3),
                "harga_rp": int(round(raw_vals[2])),
                "total_fitur": int(round(raw_vals[3])),
                "transmisi": "Automatic",
                "lokasi": None,
                "foto_url": None,
            }

    _MEDOID_CARS_CACHE = result
    return result


def prediksi_dual_model(
    tahun: float,
    km_ribu: float,
    harga_rp: float,
    total_fitur: float,
    db: Optional[Session] = None,
    prioritaskan_harga: bool = False,
) -> Dict[str, Any]:
    """Compare K-Means (nearest centroid) vs K-Medoids FasterPAM (nearest real medoid unit) for any car profile."""
    z_val = _z([tahun, km_ribu, harga_rp, total_fitur])
    if prioritaskan_harga:
        # Buyer budget & mileage finder mode:
        # Primary drivers: Estimasi Harga (index 2) & Jarak Tempuh KM (index 1).
        # Because raw K-Means centroids for Keluarga Muda (~148 Jt) and Ekonomis (~146 Jt)
        # overlap on price, anchor the 3 buyer price tiers (Premium=255 Jt, Keluarga Muda=165 Jt,
        # Ekonomis=105 Jt) while preserving real cluster tahun/km/fitur centroids so all 3
        # segments are cleanly reachable and balanced when adjusting price or mileage.
        z_eff = z_val.copy()
        z_eff[3] = float(np.clip(z_eff[3], -2.5, 3.0))
        price_anchors_z = (np.array([255_000_000.0, 165_000_000.0, 105_000_000.0]) - MEAN[2]) / SCALE[2]
        centers_eff = CENTERS.copy()
        medoids_eff = MEDOID_CENTERS_Z.copy()
        centers_eff[:, 2] = price_anchors_z
        medoids_eff[:, 2] = price_anchors_z
        sqrt_w = np.sqrt(np.array([0.5, 2.5, 4.5, 0.25], dtype=float))
        km_dists = np.linalg.norm((centers_eff - z_eff) * sqrt_w, axis=1)
        kmed_dists = np.linalg.norm((medoids_eff - z_eff) * sqrt_w, axis=1)
    else:
        km_dists = np.linalg.norm(CENTERS - z_val, axis=1)
        kmed_dists = np.linalg.norm(MEDOID_CENTERS_Z - z_val, axis=1)

    klaster_km = int(km_dists.argmin())
    klaster_kmed = int(kmed_dists.argmin())
    konsensus = bool(klaster_km == klaster_kmed)

    segs = {s.id: s for s in db.query(models.Segment).all()} if db else {}
    medoids_map = medoid_cars_info(db) if db else {}

    def _seg_meta(cid: int) -> Dict[str, Any]:
        s = segs.get(cid)
        if s:
            return {
                "klaster": int(s.id),
                "nama_pendek": s.nama_pendek,
                "nama_lengkap": s.nama_lengkap,
                "warna_hex": s.warna_hex,
                "deskripsi": s.deskripsi or "",
            }
        fallback_names = {0: "Premium", 1: "Keluarga Muda", 2: "Ekonomis"}
        fallback_colors = {0: "#2557D6", 1: "#0CA678", 2: "#AE3EC9"}
        return {
            "klaster": cid,
            "nama_pendek": fallback_names.get(cid, f"K{cid}"),
            "nama_lengkap": fallback_names.get(cid, f"Segmen {cid}"),
            "warna_hex": fallback_colors.get(cid, "#2557D6"),
            "deskripsi": "",
        }

    return {
        "kmeans": {
            **_seg_meta(klaster_km),
            "algoritma": "K-Means (Centroid)",
            "jarak": round(float(km_dists[klaster_km]), 3),
            "semua_jarak": {str(i): round(float(km_dists[i]), 3) for i in range(len(km_dists))},
        },
        "kmedoids": {
            **_seg_meta(klaster_kmed),
            "algoritma": "K-Medoids (FasterPAM)",
            "jarak": round(float(kmed_dists[klaster_kmed]), 3),
            "semua_jarak": {str(i): round(float(kmed_dists[i]), 3) for i in range(len(kmed_dists))},
            "medoid_acuan": medoids_map.get(klaster_kmed),
        },
        "konsensus": konsensus,
        "ari_produksi_k3": float(KMEDOIDS_ARTIFACT.get("ari_vs_kmeans_k3", 0.8167)),
        "konsensus_dataset_persen": float(KMEDOIDS_ARTIFACT.get("agreement_pct_k3", 93.27)),
    }


def load_cached_evaluation() -> Dict[str, Any]:
    if os.path.isfile(EVAL_JSON_PATH):
        with open(EVAL_JSON_PATH, "r", encoding="utf-8") as fh:
            return json.load(fh)
    return {}


def segmen_cocok(tahun: Optional[float] = None, harga_rp: Optional[float] = None) -> Optional[int]:
    """Nearest centroid on ONLY the dimensions given (idx 0 for tahun, idx 2 for harga_rp)."""
    idx, pref = [], []
    if tahun is not None:
        idx.append(0)
        pref.append((float(tahun) - MEAN[0]) / SCALE[0])
    if harga_rp is not None:
        idx.append(2)
        pref.append((float(harga_rp) - MEAN[2]) / SCALE[2])
    if not idx:
        return None
    diff = CENTERS[:, idx] - np.array(pref)
    dist = (diff ** 2).sum(axis=1)
    return int(dist.argmin())


def preferensi_midpoint(
    tahun_min: Optional[int] = None,
    tahun_max: Optional[int] = None,
    harga_min: Optional[int] = None,
    harga_max: Optional[int] = None,
) -> tuple[Optional[float], Optional[float]]:
    """Calculate preference midpoints. If only one bound is given use that bound."""
    mid_tahun = None
    if tahun_min is not None and tahun_max is not None:
        mid_tahun = (tahun_min + tahun_max) / 2.0
    elif tahun_min is not None:
        mid_tahun = float(tahun_min)
    elif tahun_max is not None:
        mid_tahun = float(tahun_max)

    mid_harga = None
    if harga_min is not None and harga_max is not None:
        mid_harga = (harga_min + harga_max) / 2.0
    elif harga_min is not None:
        mid_harga = float(harga_min)
    elif harga_max is not None:
        mid_harga = float(harga_max)

    return mid_tahun, mid_harga


def rekomendasi(df_seg: pd.DataFrame, tahun: Optional[float], harga_rp: Optional[float], exclude_ids: List[int], n: int = 10) -> pd.DataFrame:
    """df_seg columns: id, tahun, harga_rp (+ other fields). Ranked by closeness to requested year & price."""
    if df_seg.empty:
        return df_seg
    d = df_seg[~df_seg["id"].isin(exclude_ids)].copy()
    if d.empty:
        return d
    dist = np.zeros(len(d))
    if tahun is not None:
        dist += ((d["tahun"] - tahun) / SCALE[0]) ** 2
    if harga_rp is not None:
        dist += ((d["harga_rp"] - harga_rp) / SCALE[2]) ** 2
    return d.assign(jarak=dist).sort_values("jarak").head(n)


def stats_segmen(db: Session, force_refresh: bool = False) -> Dict[int, Dict[str, Any]]:
    """Cached segment statistics computed from DB."""
    global _STATS_CACHE
    if _STATS_CACHE is not None and not force_refresh:
        return _STATS_CACHE

    cars = db.query(
        models.Car.id,
        models.Car.klaster,
        models.Car.tahun,
        models.Car.jarak_tempuh_ribu_km,
        models.Car.harga_rp,
        models.Car.transmisi,
        models.Car.total_fitur,
    ).filter(models.Car.status == "tayang").all()

    if not cars:
        return {}

    df = pd.DataFrame([{
        "id": c.id,
        "klaster": c.klaster,
        "tahun": float(c.tahun),
        "km": float(c.jarak_tempuh_ribu_km),
        "harga": float(c.harga_rp),
        "is_matic": 1 if c.transmisi == "Automatic" else 0,
        "total_fitur": float(c.total_fitur),
    } for c in cars])

    total_count = len(df)
    stats: Dict[int, Dict[str, Any]] = {}

    for k in [0, 1, 2]:
        sub = df[df["klaster"] == k]
        if sub.empty:
            continue
        q1 = float(sub["harga"].quantile(0.25))
        q3 = float(sub["harga"].quantile(0.75))
        median_harga = float(sub["harga"].median())
        median_tahun = int(sub["tahun"].median())
        mean_km = float(sub["km"].mean())
        mean_total_fitur = float(sub["total_fitur"].mean())
        share_auto = float(sub["is_matic"].mean())
        count = len(sub)
        share = count / total_count if total_count > 0 else 0.0

        stats[k] = {
            "count": count,
            "share": share,
            "q1_harga": q1,
            "median_harga": median_harga,
            "q3_harga": q3,
            "median_tahun": median_tahun,
            "mean_km": mean_km,
            "mean_total_fitur": mean_total_fitur,
            "share_automatic": share_auto,
        }

    _STATS_CACHE = stats
    return stats


def posisi_harga(arg1: Any, arg2: Any, arg3: Any = None) -> Dict[str, Any]:
    """Segment Q1/Q3/median + verdict ('di dalam rentang' | 'di atas rentang' | 'di bawah rentang')."""
    if isinstance(arg1, Session):
        db = arg1
        klaster = int(arg2)
        harga = float(arg3)
    elif hasattr(arg1, "klaster") and hasattr(arg1, "harga_rp"):
        car = arg1
        db = arg2
        klaster = int(car.klaster)
        harga = float(car.harga_rp)
    else:
        klaster = int(arg1)
        harga = float(arg2)
        db = arg3

    st = stats_segmen(db).get(klaster) if db else None
    if not st:
        return {
            "q1": None,
            "median": None,
            "q3": None,
            "verdict": "tidak diketahui",
            "selisih_median_rp": 0,
        }

    q1 = st["q1_harga"]
    q3 = st["q3_harga"]
    median = st["median_harga"]

    if harga < q1:
        verdict = "di bawah rentang"
    elif harga > q3:
        verdict = "di atas rentang"
    else:
        verdict = "di dalam rentang"

    return {
        "q1": q1,
        "median": median,
        "q3": q3,
        "verdict": verdict,
        "selisih_median_rp": harga - median,
    }


def mobil_serupa(arg1: Any, arg2: Any, n: int = 4) -> List[models.Car]:
    """Nearest cars in the same segment by squared z-distance over all 4 features."""
    if isinstance(arg1, Session):
        db = arg1
        car = arg2
    else:
        car = arg1
        db = arg2

    peers = db.query(models.Car).filter(
        models.Car.klaster == car.klaster,
        models.Car.id != car.id,
        models.Car.status == "tayang",
    ).all()

    if not peers:
        return []

    target_z = _z([car.tahun, float(car.jarak_tempuh_ribu_km), float(car.harga_rp), car.total_fitur])
    peer_matrix = np.array([
        _z([p.tahun, float(p.jarak_tempuh_ribu_km), float(p.harga_rp), p.total_fitur])
        for p in peers
    ])

    dists = ((peer_matrix - target_z) ** 2).sum(axis=1)
    sorted_indices = np.argsort(dists)[:n]
    return [peers[i] for i in sorted_indices]


def _build_named_cluster_profiles(df_base: pd.DataFrame, labels: np.ndarray, k: int) -> tuple[List[Dict[str, Any]], Dict[int, Dict[str, str]]]:
    df = df_base.copy()
    df["cluster"] = labels
    median_prices = df.groupby("cluster")["harga"].median().sort_values()

    name_map: Dict[int, Dict[str, str]] = {}
    if k == 3:
        mean_stats = df.groupby("cluster")[["harga", "km"]].mean()
        id_prem = int(mean_stats["harga"].idxmax())
        sisa = mean_stats.drop(index=id_prem)
        id_eko = int(sisa["km"].idxmax())
        id_kel = int([i for i in sisa.index if i != id_eko][0])
        name_map = {
            id_prem: {"nama": "Mobil Premium Fitur Lengkap", "nama_pendek": "Premium", "warna": "#2557D6"},
            id_kel: {"nama": "Mobil Keluarga Tahun Muda", "nama_pendek": "Keluarga Muda", "warna": "#0CA678"},
            id_eko: {"nama": "Mobil Ekonomis Jarak Tempuh Tinggi", "nama_pendek": "Ekonomis", "warna": "#AE3EC9"},
        }
    else:
        letters = ["A", "B", "C", "D", "E", "F"]
        colors = ["#2557D6", "#0CA678", "#AE3EC9", "#FA5252", "#FD7E14", "#7950F2"]
        for rank, cl_id in enumerate(median_prices.index):
            name_map[int(cl_id)] = {
                "nama": f"Segmen {letters[rank]}",
                "nama_pendek": f"Segmen {letters[rank]}",
                "warna": colors[rank % len(colors)],
            }

    cluster_profiles = []
    for cl_id in median_prices.index:
        sub = df[df["cluster"] == cl_id]
        meta = name_map[int(cl_id)]
        cluster_profiles.append({
            "cluster_id": int(cl_id),
            "nama": meta["nama"],
            "nama_pendek": meta["nama_pendek"],
            "warna": meta["warna"],
            "count": int(len(sub)),
            "share": float(len(sub) / len(df)),
            "median_harga": float(sub["harga"].median()),
            "mean_harga": float(sub["harga"].mean()),
            "median_tahun": int(sub["tahun"].median()),
            "mean_km": float(sub["km"].mean()),
            "mean_total_fitur": float(sub["total_fitur"].mean()),
        })
    return cluster_profiles, name_map


def eksperimen_k(k: int, db: Session) -> Dict[str, Any]:
    """
    Fits BOTH KMeans(n_clusters=k, random_state=42, n_init=10) AND
    K-Medoids FasterPAM(k, random_state=42) IN MEMORY on z-scored DB data.
    NEVER writes to the DB and NEVER replaces production models.
    """
    if k < 2 or k > 6:
        raise ValueError("k harus antara 2 dan 6")

    cars = db.query(
        models.Car.id,
        models.Car.nama_mobil,
        models.Car.tahun,
        models.Car.jarak_tempuh_ribu_km,
        models.Car.harga_rp,
        models.Car.total_fitur,
    ).order_by(models.Car.id.asc()).all()

    if not cars:
        return {}

    raw = np.array([
        [c.tahun, float(c.jarak_tempuh_ribu_km), float(c.harga_rp), c.total_fitur]
        for c in cars
    ], dtype=float)

    z_scored = (raw - MEAN) / SCALE

    # 1. K-Means in-memory
    t0 = time.perf_counter()
    model_k = KMeans(n_clusters=k, random_state=42, n_init=10)
    labels_km = model_k.fit_predict(z_scored)
    km_time_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    inertia = float(model_k.inertia_)
    sil_km = float(silhouette_score(z_scored, labels_km))
    dbi_km = float(davies_bouldin_score(z_scored, labels_km))
    chi_km = float(calinski_harabasz_score(z_scored, labels_km))

    # 2. K-Medoids (FasterPAM) in-memory
    dist_mat = euclidean_distances(z_scored)
    t0 = time.perf_counter()
    labels_kmed, medoid_indices, kmed_loss = run_fasterpam(dist_mat, k, random_state=42)
    kmed_time_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    sil_kmed = float(silhouette_score(z_scored, labels_kmed))
    dbi_kmed = float(davies_bouldin_score(z_scored, labels_kmed))
    chi_kmed = float(calinski_harabasz_score(z_scored, labels_kmed))
    ari_pair = float(adjusted_rand_score(labels_km, labels_kmed))

    # Compute PCA for visualization
    pca = PCA(n_components=2, random_state=42)
    coords = pca.fit_transform(z_scored)

    df_base = pd.DataFrame({
        "id": [c.id for c in cars],
        "nama_mobil": [c.nama_mobil for c in cars],
        "tahun": raw[:, 0],
        "km": raw[:, 1],
        "harga": raw[:, 2],
        "total_fitur": raw[:, 3],
        "pca1": coords[:, 0],
        "pca2": coords[:, 1],
    })

    cluster_profiles, name_map_km = _build_named_cluster_profiles(df_base, labels_km, k)
    kmed_profiles, name_map_kmed = _build_named_cluster_profiles(df_base, labels_kmed, k)

    medoid_car_ids_set = {int(cars[idx].id) for idx in medoid_indices}
    medoid_cars = []
    for cl_idx, row_idx in enumerate(medoid_indices):
        c_row = cars[row_idx]
        meta_m = name_map_kmed.get(cl_idx, {"nama_pendek": f"K{cl_idx}", "warna": "#2557D6"})
        medoid_cars.append({
            "cluster_id": int(cl_idx),
            "nama_segmen": meta_m["nama_pendek"],
            "warna": meta_m["warna"],
            "car_id": int(c_row.id),
            "nama_mobil": c_row.nama_mobil,
            "tahun": int(c_row.tahun),
            "km": round(float(c_row.jarak_tempuh_ribu_km), 3),
            "harga_rp": int(c_row.harga_rp),
            "total_fitur": int(c_row.total_fitur),
            "pca1": round(float(coords[row_idx, 0]), 4),
            "pca2": round(float(coords[row_idx, 1]), 4),
        })

    points = [{
        "id": int(row["id"]),
        "nama_mobil": row["nama_mobil"],
        "cluster_id": int(labels_km[i]),
        "nama_segmen": name_map_km[int(labels_km[i])]["nama_pendek"],
        "warna": name_map_km[int(labels_km[i])]["warna"],
        "kmed_cluster_id": int(labels_kmed[i]),
        "kmed_nama_segmen": name_map_kmed[int(labels_kmed[i])]["nama_pendek"],
        "kmed_warna": name_map_kmed[int(labels_kmed[i])]["warna"],
        "is_medoid": int(row["id"]) in medoid_car_ids_set,
        "pca1": round(float(row["pca1"]), 4),
        "pca2": round(float(row["pca2"]), 4),
        "tahun": int(row["tahun"]),
        "km": round(float(row["km"]), 3),
        "harga": int(row["harga"]),
        "total_fitur": int(row["total_fitur"]),
    } for i, (_, row) in enumerate(df_base.iterrows())]

    return {
        "k": k,
        "inertia": round(inertia, 2),
        "silhouette": round(sil_km, 4),
        "davies_bouldin": round(dbi_km, 4),
        "calinski_harabasz": round(chi_km, 2),
        "km_time_ms": km_time_ms,
        "is_production": 1 if k == 3 else 0,
        "profiles": cluster_profiles,
        "kmedoids": {
            "loss": round(kmed_loss, 2),
            "silhouette": round(sil_kmed, 4),
            "davies_bouldin": round(dbi_kmed, 4),
            "calinski_harabasz": round(chi_kmed, 2),
            "time_ms": kmed_time_ms,
            "profiles": kmed_profiles,
            "medoids": medoid_cars,
        },
        "ari_km_vs_kmed": round(ari_pair, 4),
        "points_count": len(points),
        "points": points,
    }


def _prepare_scenario_data(db: Session):
    cars = db.query(models.Car).join(models.Car.car_model).all()
    records = []
    for c in cars:
        records.append({
            "id": c.id,
            "harga_rp": float(c.harga_rp),
            "tahun": int(c.tahun),
            "jarak_tempuh_ribu_km": float(c.jarak_tempuh_ribu_km),
            "total_fitur": int(c.total_fitur),
            "tipe_bodi": c.car_model.tipe_bodi or "MPV",
        })
    return pd.DataFrame(records)


def _get_scenario_features_and_matrix(df: pd.DataFrame, skenario: str):
    if skenario == "produksi":
        cols = ["harga_rp", "tahun", "jarak_tempuh_ribu_km", "total_fitur"]
        X = StandardScaler().fit_transform(df[cols])
        return cols, 0, X
    if skenario == "A":
        cols_num = ["harga_rp", "tahun"]
        X_num = StandardScaler().fit_transform(df[cols_num])
        ohe = pd.get_dummies(df["tipe_bodi"], dtype=float).reindex(
            columns=["Hatchback", "MPV", "Niaga", "SUV", "Sedan"], fill_value=0.0
        )
        X = np.hstack([X_num, ohe.values])
        return ["harga_rp", "tahun", "tipe_bodi"], 1, X
    if skenario == "B":
        cols = ["harga_rp", "jarak_tempuh_ribu_km", "total_fitur"]
        X = StandardScaler().fit_transform(df[cols])
        return cols, 0, X
    raise ValueError(f"Skenario '{skenario}' tidak dikenal. Pilih 'produksi', 'A', atau 'B'.")


def uji_skenario(skenario: str, k: int, db: Session) -> Dict[str, Any]:
    """
    Runs in-memory K-Means AND K-Medoids (FasterPAM) clustering experiment
    for given scenario and k (2..6). Never touches cars, segments, or production artifacts.
    Caches evaluation metrics in ml_uji_skenario.
    """
    if skenario not in ("produksi", "A", "B"):
        raise ValueError(f"Skenario '{skenario}' tidak valid. Harus 'produksi', 'A', atau 'B'.")
    if k < 2 or k > 6:
        raise ValueError("k harus antara 2 dan 6.")

    df = _prepare_scenario_data(db)
    if df.empty:
        raise ValueError("Basis data mobil kosong.")

    fitur_list, pakai_tipe, X = _get_scenario_features_and_matrix(df, skenario)

    # 1. K-Means full fit
    km_full = KMeans(n_clusters=k, random_state=42, n_init=10).fit(X)
    labels_full = km_full.labels_

    sil = round(float(silhouette_score(X, labels_full)), 4)
    db_idx = round(float(davies_bouldin_score(X, labels_full)), 3)
    ch = round(float(calinski_harabasz_score(X, labels_full)), 1)

    # 2. K-Medoids (FasterPAM) full fit on exact same feature matrix
    dist_mat = euclidean_distances(X)
    labels_kmed_full, _, kmed_loss = run_fasterpam(dist_mat, k, random_state=42)
    kmed_sil = round(float(silhouette_score(X, labels_kmed_full)), 4)
    kmed_dbi = round(float(davies_bouldin_score(X, labels_kmed_full)), 3)
    kmed_chi = round(float(calinski_harabasz_score(X, labels_kmed_full)), 1)
    ari_km_kmed = round(float(adjusted_rand_score(labels_full, labels_kmed_full)), 4)

    # 30-run stability (80/20 split with seeds 0..29)
    sil_tests = []
    aris = []
    n_samples = len(df)

    for seed in range(30):
        tr_idx, te_idx = train_test_split(np.arange(n_samples), test_size=0.2, random_state=seed)
        df_tr = df.iloc[tr_idx]
        df_te = df.iloc[te_idx]
        sc = StandardScaler()

        if skenario == "produksi":
            cols = ["harga_rp", "tahun", "jarak_tempuh_ribu_km", "total_fitur"]
            X_tr = sc.fit_transform(df_tr[cols])
            X_te = sc.transform(df_te[cols])
        elif skenario == "A":
            X_tr_num = sc.fit_transform(df_tr[["harga_rp", "tahun"]])
            X_te_num = sc.transform(df_te[["harga_rp", "tahun"]])
            ohe_tr = pd.get_dummies(df_tr["tipe_bodi"], dtype=float).reindex(
                columns=["Hatchback", "MPV", "Niaga", "SUV", "Sedan"], fill_value=0.0
            )
            ohe_te = pd.get_dummies(df_te["tipe_bodi"], dtype=float).reindex(
                columns=["Hatchback", "MPV", "Niaga", "SUV", "Sedan"], fill_value=0.0
            )
            X_tr = np.hstack([X_tr_num, ohe_tr.values])
            X_te = np.hstack([X_te_num, ohe_te.values])
        else:
            cols = ["harga_rp", "jarak_tempuh_ribu_km", "total_fitur"]
            X_tr = sc.fit_transform(df_tr[cols])
            X_te = sc.transform(df_te[cols])

        km_tr = KMeans(n_clusters=k, random_state=42, n_init=10).fit(X_tr)
        labels_te = km_tr.predict(X_te)
        sil_te = float(silhouette_score(X_te, labels_te))
        ari_te = float(adjusted_rand_score(labels_full[te_idx], labels_te))
        sil_tests.append(sil_te)
        aris.append(ari_te)

    sil_uji = round(float(np.mean(sil_tests)), 4)
    ari_rata = round(float(np.mean(aris)), 4)
    ari_min = round(float(np.min(aris)), 4)

    profiles = []
    for cl in range(k):
        sub = df[labels_full == cl]
        top_2 = sub["tipe_bodi"].value_counts().head(2).index.tolist()
        profiles.append({
            "klaster": int(cl),
            "count": int(len(sub)),
            "median_price": float(sub["harga_rp"].median()),
            "median_year": int(sub["tahun"].median()),
            "median_mileage": round(float(sub["jarak_tempuh_ribu_km"].median()), 2),
            "mean_total_fitur": round(float(sub["total_fitur"].mean()), 2),
            "top_2_tipe_bodi": top_2,
        })

    try:
        cached = db.query(models.MLUjiSkenario).filter(
            models.MLUjiSkenario.nama == skenario,
            models.MLUjiSkenario.k == k,
        ).first()
        if not cached:
            cached = models.MLUjiSkenario(
                nama=skenario,
                fitur=fitur_list,
                pakai_tipe=pakai_tipe,
                k=k,
                silhouette=sil,
                davies_bouldin=db_idx,
                calinski_harabasz=ch,
                silhouette_uji=sil_uji,
                ari_rata=ari_rata,
                ari_min=ari_min,
            )
            db.add(cached)
        else:
            cached.fitur = fitur_list
            cached.pakai_tipe = pakai_tipe
            cached.silhouette = sil
            cached.davies_bouldin = db_idx
            cached.calinski_harabasz = ch
            cached.silhouette_uji = sil_uji
            cached.ari_rata = ari_rata
            cached.ari_min = ari_min
        db.commit()
    except Exception:
        db.rollback()

    return {
        "skenario": skenario,
        "k": k,
        "fitur": fitur_list,
        "pakai_tipe": pakai_tipe,
        "silhouette": sil,
        "davies_bouldin": db_idx,
        "calinski_harabasz": ch,
        "silhouette_uji": sil_uji,
        "ari_rata": ari_rata,
        "ari_min": ari_min,
        "kmed_silhouette": kmed_sil,
        "kmed_davies_bouldin": kmed_dbi,
        "kmed_calinski_harabasz": kmed_chi,
        "kmed_loss": round(kmed_loss, 2),
        "ari_km_vs_kmed": ari_km_kmed,
        "profile": profiles,
        "_labels": labels_full,
        "_kmed_labels": labels_kmed_full,
    }


def ringkasan_uji_skenario(db: Session, k: int = 3) -> Dict[str, Any]:
    """Returns the three scenarios at k (default 3) for both K-Means and K-Medoids plus pairwise ARI matrix."""
    res_prod = uji_skenario("produksi", k, db)
    res_a = uji_skenario("A", k, db)
    res_b = uji_skenario("B", k, db)

    lbl_prod = res_prod["_labels"]
    lbl_a = res_a["_labels"]
    lbl_b = res_b["_labels"]

    ari_prod_b = round(float(adjusted_rand_score(lbl_prod, lbl_b)), 3)
    ari_prod_a = round(float(adjusted_rand_score(lbl_prod, lbl_a)), 3)
    ari_a_b = round(float(adjusted_rand_score(lbl_a, lbl_b)), 3)

    strip_keys = {"_labels", "_kmed_labels"}
    prod_clean = {k_: v for k_, v in res_prod.items() if k_ not in strip_keys}
    a_clean = {k_: v for k_, v in res_a.items() if k_ not in strip_keys}
    b_clean = {k_: v for k_, v in res_b.items() if k_ not in strip_keys}

    matrix = {
        "produksi": {"produksi": 1.0, "A": ari_prod_a, "B": ari_prod_b},
        "A": {"produksi": ari_prod_a, "A": 1.0, "B": ari_a_b},
        "B": {"produksi": ari_prod_b, "A": ari_a_b, "B": 1.0},
    }

    pairs = [
        {"pair": "Produksi - Skenario B", "scenario1": "produksi", "scenario2": "B", "ari": ari_prod_b, "kesamaan": f"{'Tinggi' if ari_prod_b >= 0.7 else 'Moderat' if ari_prod_b >= 0.4 else 'Rendah'} ({ari_prod_b:.3f})"},
        {"pair": "Produksi - Skenario A", "scenario1": "produksi", "scenario2": "A", "ari": ari_prod_a, "kesamaan": f"{'Tinggi' if ari_prod_a >= 0.7 else 'Moderat' if ari_prod_a >= 0.4 else 'Rendah'} ({ari_prod_a:.3f})"},
        {"pair": "Skenario A - Skenario B", "scenario1": "A", "scenario2": "B", "ari": ari_a_b, "kesamaan": f"{'Tinggi' if ari_a_b >= 0.7 else 'Moderat' if ari_a_b >= 0.4 else 'Rendah'} ({ari_a_b:.3f})"},
    ]

    return {
        "skenario": {
            "produksi": prod_clean,
            "A": a_clean,
            "B": b_clean,
        },
        "matrix": matrix,
        "pairs": pairs,
        "k": k,
    }


_SCENARIO_PRED_CACHE: Dict[str, Any] = {}


def get_scenario_predictors(db: Session):
    global _SCENARIO_PRED_CACHE
    if "km_a" in _SCENARIO_PRED_CACHE and "km_b" in _SCENARIO_PRED_CACHE:
        return _SCENARIO_PRED_CACHE

    df = _prepare_scenario_data(db)

    # 1. Scenario A
    cols_a = ["harga_rp", "tahun"]
    sc_a = StandardScaler().fit(df[cols_a])
    X_num_a = sc_a.transform(df[cols_a])
    ohe_a = pd.get_dummies(df["tipe_bodi"], dtype=float).reindex(
        columns=["Hatchback", "MPV", "Niaga", "SUV", "Sedan"], fill_value=0.0
    )
    X_a = np.hstack([X_num_a, ohe_a.values])
    km_a = KMeans(n_clusters=3, random_state=42, n_init=10).fit(X_a)
    _, map_a = align_k3_labels(km_a.labels_, df["harga_rp"].to_numpy(), df["jarak_tempuh_ribu_km"].to_numpy())

    # 2. Scenario B
    cols_b = ["harga_rp", "jarak_tempuh_ribu_km", "total_fitur"]
    sc_b = StandardScaler().fit(df[cols_b])
    X_b = sc_b.transform(df[cols_b])
    km_b = KMeans(n_clusters=3, random_state=42, n_init=10).fit(X_b)
    _, map_b = align_k3_labels(km_b.labels_, df["harga_rp"].to_numpy(), df["jarak_tempuh_ribu_km"].to_numpy())

    _SCENARIO_PRED_CACHE = {
        "sc_a": sc_a,
        "km_a": km_a,
        "map_a": map_a,
        "sc_b": sc_b,
        "km_b": km_b,
        "map_b": map_b,
    }
    return _SCENARIO_PRED_CACHE


def prediksi_komparasi_skenario(
    harga_rp: float,
    tahun: float,
    jarak_tempuh_ribu_km: float,
    total_fitur: float,
    tipe_bodi: str,
    db: Session,
    prioritaskan_harga: bool = False,
) -> dict:
    """
    Juxtaposes K-Means & K-Medoids (FasterPAM) + feature subset scenarios:
    - K-Means Produksi: [harga_rp, tahun, jarak_tempuh_ribu_km, total_fitur]
    - K-Medoids FasterPAM Produksi: nearest real Medoid car on the same 4 standardized features
    - Skenario A: [harga_rp, tahun] + one-hot(tipe_bodi)
    - Skenario B: [harga_rp, jarak_tempuh_ribu_km, total_fitur]
    """
    predictors = get_scenario_predictors(db)
    dual = prediksi_dual_model(
        tahun,
        jarak_tempuh_ribu_km,
        harga_rp,
        total_fitur,
        db=db,
        prioritaskan_harga=prioritaskan_harga,
    )

    c_prod = dual["kmeans"]["klaster"]
    c_kmed = dual["kmedoids"]["klaster"]

    # Scenario A Prediction
    sc_a = predictors["sc_a"]
    km_a = predictors["km_a"]
    map_a = predictors["map_a"]

    x_num_a = sc_a.transform([[harga_rp, tahun]])
    valid_bodies = ["Hatchback", "MPV", "Niaga", "SUV", "Sedan"]
    clean_body = tipe_bodi if tipe_bodi in valid_bodies else "MPV"
    ohe_vec = [[1.0 if b == clean_body else 0.0 for b in valid_bodies]]
    x_input_a = np.hstack([x_num_a, ohe_vec])
    raw_a = int(km_a.predict(x_input_a)[0])
    c_a = map_a.get(raw_a, raw_a)

    # Scenario B Prediction
    sc_b = predictors["sc_b"]
    km_b = predictors["km_b"]
    map_b = predictors["map_b"]

    x_input_b = sc_b.transform([[harga_rp, jarak_tempuh_ribu_km, total_fitur]])
    raw_b = int(km_b.predict(x_input_b)[0])
    c_b = map_b.get(raw_b, raw_b)

    segs = {s.id: s for s in db.query(models.Segment).all()}

    def get_seg_info(cid: int):
        s = segs.get(cid)
        if s:
            return {
                "klaster": s.id,
                "nama_lengkap": s.nama_lengkap,
                "nama_pendek": s.nama_pendek,
                "warna_hex": s.warna_hex,
                "deskripsi": s.deskripsi,
            }
        return {
            "klaster": cid,
            "nama_lengkap": f"Segmen {cid}",
            "nama_pendek": f"Klaster {cid}",
            "warna_hex": "#2563EB",
            "deskripsi": "",
        }

    info_prod = get_seg_info(c_prod)
    info_kmed = get_seg_info(c_kmed)
    info_a = get_seg_info(c_a)
    info_b = get_seg_info(c_b)

    selaras_km_kmed = (c_prod == c_kmed)
    selaras_ab = (c_a == c_b)
    selaras_semua = (c_prod == c_kmed == c_a == c_b)

    if selaras_semua:
        status_text = "Sangat Akurat (100% Konsensus K-Means, K-Medoids & Skenario)"
        detail = (
            f"K-Means, K-Medoids (FasterPAM), Skenario A, dan Skenario B seluruhnya sepakat menempatkan mobil ini pada "
            f"{info_prod['nama_lengkap']}. Klasifikasi sangat kokoh baik terhadap pusat rata-rata (centroid) maupun unit nyata (medoid)."
        )
        skor_keselarasan = 100
    elif selaras_km_kmed:
        status_text = "Konsensus Dual-Model Kuat (K-Means & K-Medoids Sepakat)"
        detail = (
            f"Kedua algoritma utama K-Means (Centroid) dan K-Medoids FasterPAM (Medoid Nyata) sepakat pada "
            f"{info_prod['nama_lengkap']}."
        )
        skor_keselarasan = 90 if (c_prod == c_a or c_prod == c_b) else 80
    elif selaras_ab:
        status_text = "Batas Transisi Segmen (K-Means vs K-Medoids Berbeda)"
        detail = (
            f"Unit berada di area perbatasan segmen: K-Means mendeteksi {info_prod['nama_lengkap']}, "
            f"sedangkan K-Medoids FasterPAM menariknya ke {info_kmed['nama_lengkap']} berdasarkan kemiripan unit medoid riil."
        )
        skor_keselarasan = 70
    else:
        status_text = "Divergen (Sensitif terhadap Dimensi Fitur & Algoritma)"
        detail = (
            f"Terjadi variasi lintas metode: K-Means mendeteksi {info_prod['nama_lengkap']}, "
            f"K-Medoids mendeteksi {info_kmed['nama_lengkap']}, Skenario A mendeteksi {info_a['nama_lengkap']}, "
            f"dan Skenario B mendeteksi {info_b['nama_lengkap']}."
        )
        skor_keselarasan = 50

    return {
        "produksi": {
            **info_prod,
            "algoritma": "K-Means (Centroid)",
            "jarak_centroid": dual["kmeans"]["jarak"],
            "fitur": ["harga_rp", "tahun", "jarak_tempuh_ribu_km", "total_fitur"],
        },
        "kmedoids_produksi": {
            **info_kmed,
            "algoritma": "K-Medoids (FasterPAM)",
            "jarak_medoid": dual["kmedoids"]["jarak"],
            "medoid_acuan": dual["kmedoids"]["medoid_acuan"],
            "fitur": ["harga_rp", "tahun", "jarak_tempuh_ribu_km", "total_fitur"],
        },
        "skenario_a": {
            **info_a,
            "raw_klaster": raw_a,
            "fitur": ["harga_rp", "tahun", "tipe_bodi"],
            "tipe_bodi": clean_body,
        },
        "skenario_b": {
            **info_b,
            "raw_klaster": raw_b,
            "fitur": ["harga_rp", "jarak_tempuh_ribu_km", "total_fitur"],
        },
        "evaluasi": {
            "status": status_text,
            "skor_persen": skor_keselarasan,
            "apakah_akurat": selaras_km_kmed or selaras_ab or selaras_semua,
            "konsensus_km_kmed": selaras_km_kmed,
            "detail": detail,
            "ari_km_vs_kmed_k3": dual["ari_produksi_k3"],
            "konsensus_dataset_persen": dual["konsensus_dataset_persen"],
            "ari_skenario_a_b": 0.318,
            "ari_prod_b": 0.760,
            "ari_prod_a": 0.462,
        },
    }
