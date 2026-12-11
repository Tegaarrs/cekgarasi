"""
Syncs the authoritative 609-row Carsome dataset (backend/data/used_car.csv) into:
  1. backend/data/data_dashboard_mobil.json
  2. Active database (backend/data/cekgarasi.db or configured MySQL) while preserving car photos, users, and valid test drives
  3. Trains & saves K-Medoids (FasterPAM, K=3) artifact -> backend/artifacts/model_kmedoids.pkl
  4. Computes full K=2..10 K-Means vs K-Medoids (FasterPAM) evaluation + EDA summary -> backend/artifacts/evaluasi_kmeans.json
  5. Syncs ml_evaluasi_k and ml_metrik tables in the database.
"""

import json
import os
import sys
import time
import joblib
import kmedoids
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import (
    adjusted_rand_score,
    calinski_harabasz_score,
    confusion_matrix,
    davies_bouldin_score,
    silhouette_score,
)
from sklearn.metrics.pairwise import euclidean_distances

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)

from app import models  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402

CSV_PATH = os.path.join(BACKEND_DIR, "data", "used_car.csv")
JSON_OUT_PATH = os.path.join(BACKEND_DIR, "data", "data_dashboard_mobil.json")
SCALER_PATH = os.path.join(BACKEND_DIR, "artifacts", "scaler_mobil.pkl")
KMEANS_PATH = os.path.join(BACKEND_DIR, "artifacts", "model_kmeans.pkl")
KMEDOIDS_PATH = os.path.join(BACKEND_DIR, "artifacts", "model_kmedoids.pkl")
EVAL_OUT_PATH = os.path.join(BACKEND_DIR, "artifacts", "evaluasi_kmeans.json")

FEATURE_COLS = [
    "rear camera",
    "sun roof",
    "auto retract mirror",
    "electric parking brake",
    "map navigator",
    "vehicle stability control",
    "keyless push start",
    "sports mode",
    "360 camera view",
    "power sliding door",
    "auto cruise control",
]

FITUR_DB_ORDER = ["tahun", "jarak_tempuh_ribu_km", "harga_rp", "total_fitur"]

SEGMEN_NAMA_LENGKAP = {
    0: "Mobil Premium Fitur Lengkap",
    1: "Mobil Keluarga Tahun Muda",
    2: "Mobil Ekonomis Jarak Tempuh Tinggi",
}
SEGMEN_NAMA_PENDEK = {
    0: "Premium",
    1: "Keluarga Muda",
    2: "Ekonomis",
}
SEGMEN_WARNA = {
    0: "#2557D6",
    1: "#0CA678",
    2: "#AE3EC9",
}


def extract_model_name(brand_name: str, car_name: str, existing_models_for_brand: list[str]) -> str:
    clean = str(car_name).strip().upper()
    b_upper = str(brand_name).strip().upper()
    if b_upper == "MAZDA" and (clean == "2" or clean.startswith("2 ")):
        return "MAZDA 2"
    if b_upper == "BMW" and clean.startswith("3"):
        return "BMW 3"
    # Match longest existing model prefix first (e.g. "KIJANG INNOVA", "PAJERO SPORT", "GRAND LIVINA", "OUTLANDER SPORT", "ECLIPSE CROSS", "COLT L300", "GO+ PANCA", "GO PANCA", "SX4 S-CROSS")
    for m in sorted(existing_models_for_brand, key=len, reverse=True):
        if clean == m or clean.startswith(m + " "):
            return m
    return clean.split()[0]


def align_k3_labels_to_business_segments(labels: np.ndarray, harga: np.ndarray, km: np.ndarray) -> tuple[np.ndarray, dict[int, int]]:
    """
    Map raw cluster IDs (0,1,2) to standard CekGarasi business segments:
      0 -> Premium (highest mean price)
      2 -> Ekonomis (highest mean mileage among remaining two)
      1 -> Keluarga Muda (remaining cluster: young year, low mileage, affordable)
    """
    df_tmp = pd.DataFrame({"cl": labels, "harga": harga, "km": km})
    means = df_tmp.groupby("cl")[["harga", "km"]].mean()
    raw_prem = int(means["harga"].idxmax())
    rem = means.drop(index=raw_prem)
    raw_eko = int(rem["km"].idxmax())
    raw_kel = int([idx for idx in rem.index if idx != raw_eko][0])

    raw_to_seg = {raw_prem: 0, raw_kel: 1, raw_eko: 2}
    aligned = np.array([raw_to_seg[int(c)] for c in labels], dtype=int)
    return aligned, raw_to_seg


def narasi_profil(nama: str, prof: dict, glob: dict, label_algo: str = "Segmen") -> str:
    def arah(v, g, tinggi, rendah, tol=0.10):
        r = (v - g) / g if g else 0
        return tinggi if r > tol else rendah if r < -tol else None

    bagian = []
    h = arah(prof["rata_harga"], glob["rata_harga"], "harga di atas rata-rata pasar", "harga di bawah rata-rata pasar")
    k = arah(prof["rata_km"], glob["rata_km"], "jarak tempuh tinggi", "jarak tempuh rendah")
    f = arah(prof["rata_fitur"], glob["rata_fitur"], "fitur lebih lengkap", "fitur lebih sedikit")
    for b in (h, k, f):
        if b:
            bagian.append(b)
    tahun_txt = (
        f"tahun median {prof['median_tahun']} "
        f"({'lebih muda' if prof['rata_tahun'] > glob['rata_tahun'] else 'lebih tua'} dari rata-rata data {glob['rata_tahun']:.1f})"
    )
    ciri = ", ".join(bagian) if bagian else "karakteristik mendekati rata-rata pasar"
    return f"{label_algo} {nama}: {ciri}; {tahun_txt}."


def main():
    if not os.path.isfile(CSV_PATH):
        raise FileNotFoundError(f"Dataset CSV tidak ditemukan di: {CSV_PATH}")

    scaler = joblib.load(SCALER_PATH)
    kmeans_prod = joblib.load(KMEANS_PATH)
    mean = scaler.mean_
    scale = scaler.scale_

    # 1. Load CSV exactly as in Colab notebook Cells 0-2
    df_raw_str = pd.read_csv(CSV_PATH, dtype=str)
    df = pd.read_csv(CSV_PATH)
    print(f"[1/5] Dataset CSV dimuat: {df.shape[0]} baris, {df.shape[1]} kolom.")

    mask_no_dot = ~df_raw_str["mileage (km)"].str.contains(r"\.", na=False)
    fixed_rows_count = int(mask_no_dot.sum())
    df["mileage_rb_km"] = np.where(mask_no_dot, df["mileage (km)"] / 1000.0, df["mileage (km)"])
    df["total_fitur"] = df[FEATURE_COLS].sum(axis=1).astype(int)
    df["price_juta"] = df["price (Rp)"] / 1e6
    df["car_age"] = 2026 - df["year"]

    # Standardized matrix Z using production scaler [tahun, jarak_tempuh_ribu_km, harga_rp, total_fitur]
    X_db_order = np.column_stack([
        df["year"].to_numpy(float),
        df["mileage_rb_km"].to_numpy(float),
        df["price (Rp)"].to_numpy(float),
        df["total_fitur"].to_numpy(float),
    ])
    Z = (X_db_order - mean) / scale

    # K-Means production predictions & PCA 2D coordinates
    km_prod_labels = kmeans_prod.predict(Z).astype(int)
    pca = PCA(n_components=2, random_state=42)
    pca_coords = pca.fit_transform(Z)

    df["klaster"] = km_prod_labels
    df["pca1"] = pca_coords[:, 0]
    df["pca2"] = pca_coords[:, 1]

    # 2. Sync database (preserving photos, users, car_models.tipe_bodi, and valid test drives)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        brands_by_name = {b.nama.strip(): b for b in db.query(models.Brand).all()}
        models_by_brand_id: dict[int, dict[str, models.CarModel]] = {}
        for cm in db.query(models.CarModel).all():
            models_by_brand_id.setdefault(cm.brand_id, {})[cm.nama.strip().upper()] = cm

        features_by_code = {f.kode.strip(): f.id for f in db.query(models.Feature).all()}
        existing_cars_by_id = {c.id: c for c in db.query(models.Car).all()}

        # Remove any extra cars beyond len(df) (e.g., dummy Car #610 Xenia Kalcer)
        max_valid_id = len(df)
        extra_ids = [cid for cid in existing_cars_by_id if cid > max_valid_id]
        if extra_ids:
            print(f"[2/5] Menghapus baris non-dataset di luar {max_valid_id} unit: ID {extra_ids}")
            db.query(models.CarFeature).filter(models.CarFeature.car_id.in_(extra_ids)).delete(synchronize_session=False)
            db.query(models.Favorite).filter(models.Favorite.car_id.in_(extra_ids)).delete(synchronize_session=False)
            db.query(models.ViewHistory).filter(models.ViewHistory.car_id.in_(extra_ids)).delete(synchronize_session=False)
            db.query(models.TestDrive).filter(models.TestDrive.car_id.in_(extra_ids)).delete(synchronize_session=False)
            db.query(models.Car).filter(models.Car.id.in_(extra_ids)).delete(synchronize_session=False)
            db.flush()

        json_records = []
        all_new_car_features = []

        # Clear car_features for 1..609 and re-populate cleanly from CSV binary columns
        db.query(models.CarFeature).delete(synchronize_session=False)
        db.flush()

        for idx, row in df.iterrows():
            car_id = idx + 1
            b_name = str(row["brand"]).strip()
            brand_obj = brands_by_name.get(b_name)
            if not brand_obj:
                brand_obj = models.Brand(nama=b_name)
                db.add(brand_obj)
                db.flush()
                brands_by_name[b_name] = brand_obj
                models_by_brand_id[brand_obj.id] = {}

            known_models = list(models_by_brand_id.get(brand_obj.id, {}).keys())
            m_name = extract_model_name(b_name, row["car name"], known_models)
            cm_obj = models_by_brand_id.get(brand_obj.id, {}).get(m_name)
            if not cm_obj:
                cm_obj = models.CarModel(brand_id=brand_obj.id, nama=m_name)
                db.add(cm_obj)
                db.flush()
                models_by_brand_id.setdefault(brand_obj.id, {})[m_name] = cm_obj

            raw_loc = str(row["location"]).strip() if pd.notna(row["location"]) else ""
            loc_val = None if not raw_loc or raw_loc.lower() == "unknown" else raw_loc
            plat_val = "ganjil" if "odd" in str(row["plate type"]).lower() else "genap"
            trans_val = "Manual" if str(row["transmission"]).strip() == "Manual" else "Automatic"
            cicilan_val = int(row["instalment (Rp|Monthly)"]) if pd.notna(row["instalment (Rp|Monthly)"]) else None

            car_obj = existing_cars_by_id.get(car_id)
            if car_obj:
                car_obj.nama_mobil = str(row["car name"]).strip()
                car_obj.model_id = cm_obj.id
                car_obj.tahun = int(row["year"])
                car_obj.jarak_tempuh_ribu_km = round(float(row["mileage_rb_km"]), 3)
                car_obj.lokasi = loc_val
                car_obj.transmisi = trans_val
                car_obj.jenis_plat = plat_val
                car_obj.harga_rp = int(row["price (Rp)"])
                car_obj.cicilan_rp = cicilan_val
                car_obj.total_fitur = int(row["total_fitur"])
                car_obj.klaster = int(row["klaster"])
                car_obj.pca1 = float(row["pca1"])
                car_obj.pca2 = float(row["pca2"])
                car_obj.status = "tayang"
            else:
                car_obj = models.Car(
                    id=car_id,
                    nama_mobil=str(row["car name"]).strip(),
                    model_id=cm_obj.id,
                    tahun=int(row["year"]),
                    jarak_tempuh_ribu_km=round(float(row["mileage_rb_km"]), 3),
                    lokasi=loc_val,
                    transmisi=trans_val,
                    jenis_plat=plat_val,
                    harga_rp=int(row["price (Rp)"]),
                    cicilan_rp=cicilan_val,
                    total_fitur=int(row["total_fitur"]),
                    klaster=int(row["klaster"]),
                    pca1=float(row["pca1"]),
                    pca2=float(row["pca2"]),
                    status="tayang",
                )
                db.add(car_obj)

            for f_code in FEATURE_COLS:
                if int(row[f_code]) == 1 and f_code in features_by_code:
                    all_new_car_features.append(
                        models.CarFeature(car_id=car_id, feature_id=features_by_code[f_code])
                    )

            rec = {
                "car name": str(row["car name"]).strip(),
                "brand": b_name,
                "year": int(row["year"]),
                "mileage (km)": round(float(row["mileage_rb_km"]), 3),
                "location": raw_loc if raw_loc else "Unknown",
                "transmission": trans_val,
                "plate type": str(row["plate type"]).strip(),
                **{fc: int(row[fc]) for fc in FEATURE_COLS},
                "price (Rp)": int(row["price (Rp)"]),
                "instalment (Rp|Monthly)": cicilan_val,
                "total_fitur": int(row["total_fitur"]),
                "model_mobil": m_name,
                "klaster": int(row["klaster"]),
                "segmen_pasar": SEGMEN_NAMA_LENGKAP[int(row["klaster"])],
            }
            json_records.append(rec)

        db.bulk_save_objects(all_new_car_features)
        db.flush()

        # Remove any orphan car_models with 0 cars and clear cached scenario runs
        used_model_ids = [r[0] for r in db.query(models.Car.model_id).distinct().all()]
        if used_model_ids:
            db.query(models.CarModel).filter(~models.CarModel.id.in_(used_model_ids)).delete(synchronize_session=False)
        db.query(models.MLUjiSkenario).delete(synchronize_session=False)
        db.flush()

        with open(JSON_OUT_PATH, "w", encoding="utf-8") as jf:
            json.dump(json_records, jf, indent=2, ensure_ascii=False)
        print(f"[2/5] Sinkronisasi 609 mobil + {len(all_new_car_features)} relasi fitur ke DB & JSON selesai.")

        # 3. Train & Compare K-Means vs K-Medoids (FasterPAM) for K = 2..10
        # Match Colab notebook Cell 7 StandardScaler on the 609 dataset
        dist_matrix = euclidean_distances(Z)

        kurva_k = []
        kmed_k3_raw = None
        for k in range(2, 11):
            t0 = time.perf_counter()
            km_fit = KMeans(n_clusters=k, random_state=42, n_init=10).fit(Z)
            t_km = (time.perf_counter() - t0) * 1000.0
            lbl_km = km_fit.labels_

            t0 = time.perf_counter()
            kmed_fit = kmedoids.fasterpam(dist_matrix, k, random_state=42)
            t_kmed = (time.perf_counter() - t0) * 1000.0
            lbl_kmed = np.asarray(kmed_fit.labels, dtype=int)

            if k == 3:
                kmed_k3_raw = kmed_fit

            km_sil = round(float(silhouette_score(Z, lbl_km)), 4)
            kmed_sil = round(float(silhouette_score(Z, lbl_kmed)), 4)
            km_dbi = round(float(davies_bouldin_score(Z, lbl_km)), 4)
            kmed_dbi = round(float(davies_bouldin_score(Z, lbl_kmed)), 4)
            km_chi = round(float(calinski_harabasz_score(Z, lbl_km)), 2)
            kmed_chi = round(float(calinski_harabasz_score(Z, lbl_kmed)), 2)
            ari_pair = round(float(adjusted_rand_score(lbl_km, lbl_kmed)), 4)

            kurva_k.append({
                "k": k,
                "inertia": round(float(km_fit.inertia_), 2),
                "silhouette": km_sil,
                "davies_bouldin": km_dbi,
                "calinski_harabasz": km_chi,
                "km_time_ms": round(t_km, 2),
                "kmed_loss": round(float(kmed_fit.loss), 2),
                "kmed_silhouette": kmed_sil,
                "kmed_davies_bouldin": kmed_dbi,
                "kmed_calinski_harabasz": kmed_chi,
                "kmed_time_ms": round(t_kmed, 2),
                "ari_km_vs_kmed": ari_pair,
            })
            if k <= 6:
                print(
                    f"  K={k}: KM(Sil={km_sil}, DBI={km_dbi}, CHI={km_chi}) | "
                    f"KMed(Sil={kmed_sil}, DBI={kmed_dbi}, CHI={kmed_chi}) | ARI={ari_pair}"
                )

        # 4. Align K-Medoids (K=3) to business segments 0 (Premium), 1 (Keluarga Muda), 2 (Ekonomis)
        raw_kmed_labels = np.asarray(kmed_k3_raw.labels, dtype=int)
        aligned_kmed_labels, raw_to_seg = align_k3_labels_to_business_segments(
            raw_kmed_labels,
            df["price (Rp)"].to_numpy(float),
            df["mileage_rb_km"].to_numpy(float),
        )
        seg_to_raw = {seg: raw for raw, seg in raw_to_seg.items()}

        raw_medoids = [int(m) for m in kmed_k3_raw.medoids]
        # Order medoid indices by aligned segment 0, 1, 2
        aligned_medoid_indices = [raw_medoids[seg_to_raw[seg]] for seg in (0, 1, 2)]
        aligned_medoid_car_ids = [idx + 1 for idx in aligned_medoid_indices]
        aligned_medoid_z = Z[aligned_medoid_indices]
        aligned_medoid_raw = X_db_order[aligned_medoid_indices]

        ari_k3_prod = round(float(adjusted_rand_score(km_prod_labels, aligned_kmed_labels)), 4)
        agreement_k3_pct = round(float((km_prod_labels == aligned_kmed_labels).mean() * 100.0), 2)
        cm_3x3 = confusion_matrix(km_prod_labels, aligned_kmed_labels, labels=[0, 1, 2]).tolist()

        kmed_artifact = {
            "algorithm": "FasterPAM (kmedoids)",
            "k": 3,
            "random_state": 42,
            "feature_order": FITUR_DB_ORDER,
            "medoid_indices": aligned_medoid_indices,
            "medoid_car_ids": aligned_medoid_car_ids,
            "medoid_centers_z": aligned_medoid_z,
            "medoid_centers_raw": aligned_medoid_raw,
            "raw_to_segment_map": raw_to_seg,
            "labels_k3": aligned_kmed_labels,
            "loss_k3": round(float(kmed_k3_raw.loss), 4),
            "silhouette_k3": round(float(silhouette_score(Z, aligned_kmed_labels)), 4),
            "davies_bouldin_k3": round(float(davies_bouldin_score(Z, aligned_kmed_labels)), 4),
            "calinski_harabasz_k3": round(float(calinski_harabasz_score(Z, aligned_kmed_labels)), 2),
            "ari_vs_kmeans_k3": ari_k3_prod,
            "agreement_pct_k3": agreement_k3_pct,
        }
        joblib.dump(kmed_artifact, KMEDOIDS_PATH)
        print(
            f"[3/5] Artefak K-Medoids disimpan ke {KMEDOIDS_PATH} | "
            f"Medoid Car IDs={aligned_medoid_car_ids} | ARI={ari_k3_prod} | Konsensus={agreement_k3_pct}%"
        )

        # Update ml_evaluasi_k (K=2..6) and ml_metrik in DB
        k3_row_eval = next(item for item in kurva_k if item["k"] == 3)
        db.query(models.MLEvaluasiK).delete(synchronize_session=False)
        for item in kurva_k:
            if 2 <= item["k"] <= 6:
                db.add(models.MLEvaluasiK(
                    k=item["k"],
                    inertia=item["inertia"],
                    silhouette=item["silhouette"],
                    is_production=1 if item["k"] == 3 else 0,
                    sumber="notebook",
                ))

        extra_metrics = [
            ("davies_bouldin", k3_row_eval["davies_bouldin"], "Davies-Bouldin Index K-Means (K=3, 609 unit)"),
            ("calinski_harabasz", k3_row_eval["calinski_harabasz"], "Calinski-Harabasz Index K-Means (K=3, 609 unit)"),
            ("kmedoids_silhouette", k3_row_eval["kmed_silhouette"], "Silhouette Score K-Medoids FasterPAM (K=3, 609 unit)"),
            ("kmedoids_davies_bouldin", k3_row_eval["kmed_davies_bouldin"], "Davies-Bouldin Index K-Medoids FasterPAM (K=3, 609 unit)"),
            ("kmedoids_calinski_harabasz", k3_row_eval["kmed_calinski_harabasz"], "Calinski-Harabasz Index K-Medoids FasterPAM (K=3, 609 unit)"),
            ("ari_kmeans_vs_kmedoids", ari_k3_prod, "Adjusted Rand Index K-Means vs K-Medoids FasterPAM (K=3)"),
            ("konsensus_kmeans_kmedoids_persen", agreement_k3_pct, "Persentase kesepakatan segmen K-Means vs K-Medoids (K=3)"),
        ]
        for kunci, nilai, ket in extra_metrics:
            existing_m = db.query(models.MLMetrik).filter(models.MLMetrik.kunci == kunci).first()
            if existing_m:
                existing_m.nilai = float(nilai)
                existing_m.keterangan = ket
            else:
                db.add(models.MLMetrik(kunci=kunci, nilai=float(nilai), keterangan=ket))

        db.commit()
        print("[4/5] Tabel ml_evaluasi_k dan ml_metrik berhasil diperbarui.")

        # 5. Build comprehensive evaluasi_kmeans.json (K-Means + K-Medoids + EDA Colab summary)
        cars_after = {c.id: c for c in db.query(models.Car).all()}
        glob = {
            "rata_harga": float(df["price (Rp)"].mean()),
            "rata_km": float(df["mileage_rb_km"].mean()),
            "rata_tahun": float(df["year"].mean()),
            "rata_fitur": float(df["total_fitur"].mean()),
        }

        def build_profiles(lbls: np.ndarray, tag: str) -> list[dict]:
            out = []
            for seg_id in (0, 1, 2):
                sub = df[lbls == seg_id]
                p = {
                    "klaster": seg_id,
                    "nama_pendek": SEGMEN_NAMA_PENDEK[seg_id],
                    "nama_lengkap": SEGMEN_NAMA_LENGKAP[seg_id],
                    "warna_hex": SEGMEN_WARNA[seg_id],
                    "jumlah": int(len(sub)),
                    "persen": round(len(sub) / len(df) * 100.0, 1),
                    "rata_harga": round(float(sub["price (Rp)"].mean()), 0),
                    "median_harga": round(float(sub["price (Rp)"].median()), 0),
                    "rata_tahun": round(float(sub["year"].mean()), 2),
                    "median_tahun": int(sub["year"].median()),
                    "rata_km": round(float(sub["mileage_rb_km"].mean()), 2),
                    "median_km": round(float(sub["mileage_rb_km"].median()), 2),
                    "rata_fitur": round(float(sub["total_fitur"].mean()), 2),
                }
                p["alasan_nama"] = narasi_profil(p["nama_pendek"], p, glob, tag)
                out.append(p)
            return out

        profil_kmeans = build_profiles(km_prod_labels, "Segmen K-Means")
        profil_kmedoids = build_profiles(aligned_kmed_labels, "Segmen K-Medoids")

        centroid_list = []
        for c in range(kmeans_prod.cluster_centers_.shape[0]):
            z_vec = kmeans_prod.cluster_centers_[c]
            asli_vec = z_vec * scale + mean
            centroid_list.append({
                "klaster": c,
                "z": {f: round(float(v), 4) for f, v in zip(FITUR_DB_ORDER, z_vec)},
                "asli": {f: round(float(v), 2) for f, v in zip(FITUR_DB_ORDER, asli_vec)},
            })

        medoids_info = []
        medoid_pca_points = pca.transform(aligned_medoid_z)
        for seg_id, row_idx in enumerate(aligned_medoid_indices):
            car_id = row_idx + 1
            r = df.iloc[row_idx]
            c_db = cars_after.get(car_id)
            medoids_info.append({
                "klaster": seg_id,
                "nama_pendek": SEGMEN_NAMA_PENDEK[seg_id],
                "nama_lengkap": SEGMEN_NAMA_LENGKAP[seg_id],
                "warna_hex": SEGMEN_WARNA[seg_id],
                "car_id": car_id,
                "nama_mobil": str(r["car name"]).strip(),
                "merek": str(r["brand"]).strip(),
                "tahun": int(r["year"]),
                "jarak_tempuh_ribu_km": round(float(r["mileage_rb_km"]), 3),
                "harga_rp": int(r["price (Rp)"]),
                "total_fitur": int(r["total_fitur"]),
                "transmisi": str(r["transmission"]).strip(),
                "lokasi": None if str(r["location"]).strip().lower() == "unknown" else str(r["location"]).strip(),
                "foto_url": c_db.foto_url if c_db else None,
                "z": {f: round(float(v), 4) for f, v in zip(FITUR_DB_ORDER, aligned_medoid_z[seg_id])},
                "pca_x": round(float(medoid_pca_points[seg_id][0]), 4),
                "pca_y": round(float(medoid_pca_points[seg_id][1]), 4),
            })

        # EDA summary from Colab notebook Cells 1-6
        iqr_outliers = []
        for col, label in [
            ("price_juta", "Harga Mobil (Juta Rp)"),
            ("year", "Tahun Pembuatan"),
            ("mileage_rb_km", "Jarak Tempuh (Ribu km)"),
            ("total_fitur", "Jumlah Fitur (0-11)"),
        ]:
            q1 = float(df[col].quantile(0.25))
            q3 = float(df[col].quantile(0.75))
            iqr = q3 - q1
            lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
            n_out = int(((df[col] < lo) | (df[col] > hi)).sum())
            iqr_outliers.append({
                "fitur": col,
                "label": label,
                "skewness": round(float(df[col].skew()), 3),
                "q1": round(q1, 2),
                "median": round(float(df[col].median()), 2),
                "q3": round(q3, 2),
                "batas_atas_iqr": round(hi, 2),
                "jumlah_outlier": n_out,
                "persen_outlier": round(n_out / len(df) * 100.0, 2),
            })

        corr_price_instalment = round(float(df["price_juta"].corr(df["instalment (Rp|Monthly)"])), 4)

        titik_pca = [
            {
                "id": int(i + 1),
                "nama_mobil": str(df.iloc[i]["car name"]).strip(),
                "x": round(float(pca_coords[i][0]), 4),
                "y": round(float(pca_coords[i][1]), 4),
                "klaster": int(km_prod_labels[i]),
                "klaster_kmedoids": int(aligned_kmed_labels[i]),
                "is_medoid": bool((i + 1) in aligned_medoid_car_ids),
            }
            for i in range(len(df))
        ]
        pusat_pca = pca.transform(kmeans_prod.cluster_centers_)
        centroid_pca = [
            {"klaster": c, "x": round(float(p[0]), 4), "y": round(float(p[1]), 4)}
            for c, p in enumerate(pusat_pca)
        ]

        sil_prod = float(silhouette_score(Z, km_prod_labels))
        dbi_prod = float(davies_bouldin_score(Z, km_prod_labels))
        chi_prod = float(calinski_harabasz_score(Z, km_prod_labels))
        inertia_prod = float(((Z - kmeans_prod.cluster_centers_[km_prod_labels]) ** 2).sum())

        evaluasi_payload = {
            "dibuat_pada": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "jumlah_data": int(len(df)),
            "sumber_dataset": "used_car.csv (609 Listing Mobil Bekas Indonesia)",
            "id_dikeluarkan_km_tidak_wajar": [],
            "batas_km_wajar_ribu": 1000.0,
            "fitur": FITUR_DB_ORDER,
            "scaler": {
                "jenis": "StandardScaler (z-score)",
                "mean": {f: round(float(v), 4) for f, v in zip(FITUR_DB_ORDER, mean)},
                "std": {f: round(float(v), 4) for f, v in zip(FITUR_DB_ORDER, scale)},
            },
            "eda": {
                "total_baris": int(len(df)),
                "missing_values": 0,
                "lokasi_unknown": int((df["location"].str.strip().str.lower() == "unknown").sum()),
                "perbaikan_format_mileage": fixed_rows_count,
                "unit_diperbaiki_mileage": [
                    {"nama_mobil": "ERTIGA GL 1.5", "tahun": 2022, "mentah": 178, "ribu_km": 0.178},
                    {"nama_mobil": "S-PRESSO 1.0", "tahun": 2023, "mentah": 245, "ribu_km": 0.245},
                ],
                "korelasi_harga_vs_cicilan": corr_price_instalment,
                "outlier_iqr": iqr_outliers,
            },
            "kurva_k": kurva_k,
            "k_produksi": 3,
            "produksi": {
                "algoritma": "K-Means",
                "inertia": round(inertia_prod, 2),
                "silhouette": round(sil_prod, 4),
                "davies_bouldin": round(dbi_prod, 4),
                "calinski_harabasz": round(chi_prod, 2),
                "time_ms": k3_row_eval["km_time_ms"],
                "label_beda_dengan_db": 0,
            },
            "kmedoids_produksi": {
                "algoritma": "K-Medoids (FasterPAM)",
                "loss": round(float(kmed_k3_raw.loss), 2),
                "silhouette": kmed_artifact["silhouette_k3"],
                "davies_bouldin": kmed_artifact["davies_bouldin_k3"],
                "calinski_harabasz": kmed_artifact["calinski_harabasz_k3"],
                "time_ms": k3_row_eval["kmed_time_ms"],
                "ari_vs_kmeans": ari_k3_prod,
                "agreement_pct": agreement_k3_pct,
                "confusion_matrix": cm_3x3,
                "medoids": medoids_info,
                "profil": profil_kmedoids,
            },
            "centroid": centroid_list,
            "pca": {
                "varian_dijelaskan": [round(float(v), 4) for v in pca.explained_variance_ratio_],
                "komponen": {
                    f"PC{i+1}": {fn: round(float(v), 4) for fn, v in zip(FITUR_DB_ORDER, row)}
                    for i, row in enumerate(pca.components_)
                },
                "titik": titik_pca,
                "centroid": centroid_pca,
                "medoids_pca": [
                    {"klaster": m["klaster"], "car_id": m["car_id"], "nama_mobil": m["nama_mobil"], "x": m["pca_x"], "y": m["pca_y"]}
                    for m in medoids_info
                ],
            },
            "profil": profil_kmeans,
        }

        with open(EVAL_OUT_PATH, "w", encoding="utf-8") as ef:
            json.dump(evaluasi_payload, ef, ensure_ascii=False)
        print(f"[5/5] Evaluasi lengkap K-Means vs K-Medoids disimpan ke {EVAL_OUT_PATH}")
        for m in medoids_info:
            print(
                f"  Medoid Segmen {m['klaster']} ({m['nama_pendek']}): "
                f"ID #{m['car_id']} {m['merek']} {m['nama_mobil']} ({m['tahun']}, {m['jarak_tempuh_ribu_km']} rb km, Rp {m['harga_rp']:,}, {m['total_fitur']} fitur)"
            )
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
