import os
import sys
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.main import app  # noqa: E402

client = TestClient(app)


@pytest.fixture(scope="module")
def admin_headers():
    res = client.post(
        "/api/auth/masuk",
        json={"email": "admin@cekgarasi.test", "password": "adminsecretpassword123"},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_health_and_public_segmen_dual_model():
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["cars_count"] == 609

    seg = client.get("/api/segmen")
    assert seg.status_code == 200
    body = seg.json()
    assert body["total_mobil"] == 609
    assert abs(body["global"]["silhouette_k3"] - 0.3061) < 1e-3
    assert abs(body["global"]["kmedoids_silhouette_k3"] - 0.3028) < 1e-3
    assert abs(body["global"]["ari_kmeans_kmedoids"] - 0.8167) < 1e-3
    assert abs(body["global"]["konsensus_persen"] - 93.27) < 0.05

    medoid_ids = [s["medoid_mobil"]["car_id"] for s in body["segmen"]]
    assert medoid_ids == [206, 97, 295]


def test_car_detail_bi_dual_model_and_medoid_zero_distance():
    res = client.get("/api/bi/mobil/206")
    assert res.status_code == 200, res.text
    data = res.json()
    dm = data["dual_model"]
    assert dm["konsensus"] is True
    assert dm["klaster_kmeans"] == 0
    assert dm["klaster_kmedoids"] == 0
    assert dm["jarak_medoid"] == 0.0
    assert dm["medoid_segmen"]["car_id"] == 206


def test_metodologi_k_means_vs_k_medoids_notebook_alignment():
    res = client.get("/api/bi/metodologi")
    assert res.status_code == 200, res.text
    m = res.json()
    assert m["jumlah_data"] == 609
    assert len(m["kurva_k"]) == 9  # K = 2..10

    k3 = next(r for r in m["kurva_k"] if r["k"] == 3)
    assert abs(k3["silhouette"] - 0.3061) < 1e-3
    assert abs(k3["kmed_silhouette"] - 0.3028) < 1e-3
    assert abs(k3["ari_km_vs_kmed"] - 0.8167) < 1e-3

    cm = m["kmedoids_produksi"]["confusion_matrix"]
    assert sum(sum(row) for row in cm) == 609
    assert (cm[0][0] + cm[1][1] + cm[2][2]) == 568
    assert len(m["eda"]["outlier_iqr"]) == 4


def test_admin_dual_model_endpoints_and_simulator(admin_headers):
    # 1. BI Dashboard
    bi = client.get("/api/bi/dashboard", headers=admin_headers)
    assert bi.status_code == 200, bi.text
    bi_json = bi.json()
    assert bi_json["kpi"]["total_unit"] == 609
    assert abs(bi_json["dual_model"]["kmedoids"]["agreement_pct"] - 93.27) < 0.05
    assert [x["car_id"] for x in bi_json["dual_model"]["medoids"]] == [206, 97, 295]

    # 2. Admin evaluasi-k & ringkasan
    ev = client.get("/api/admin/evaluasi-k", headers=admin_headers)
    assert ev.status_code == 200, ev.text
    ev_json = ev.json()
    assert ev_json["k_terpilih"] == 3
    assert abs(ev_json["kmedoids_produksi"]["ari_vs_kmeans"] - 0.8167) < 1e-3
    assert [x["car_id"] for x in ev_json["kmedoids_produksi"]["medoids"]] == [206, 97, 295]

    rk = client.get("/api/admin/ringkasan", headers=admin_headers)
    assert rk.status_code == 200, rk.text
    assert rk.json()["kpi"]["total_mobil"] == 609
    assert abs(rk.json()["kpi"]["kmedoids_silhouette_score"] - 0.3028) < 1e-3

    # 3. Admin eksperimen-k & prediksi-segmen
    ek = client.post("/api/admin/eksperimen-k", json={"k": 3}, headers=admin_headers)
    assert ek.status_code == 200, ek.text
    ek_json = ek.json()
    assert "kmedoids" in ek_json
    assert abs(ek_json["kmedoids"]["silhouette"] - 0.3028) < 1e-3
    assert ek_json["points_count"] == 609

    ps = client.post(
        "/api/admin/prediksi-segmen",
        json={"tahun": 2019, "jarak_tempuh_ribu_km": 57.056, "harga_rp": 219000000, "total_fitur": 2},
        headers=admin_headers,
    )
    assert ps.status_code == 200, ps.text
    ps_json = ps.json()
    assert ps_json["klaster"] == 0
    assert ps_json["konsensus"] is True
    assert ps_json["kmedoids"]["medoid_acuan"]["car_id"] == 206

    # 4. Algorithm simulator komparasi skenario
    sim = client.post(
        "/api/uji-komparasi-skenario",
        json={
            "harga_rp": 219000000,
            "tahun": 2019,
            "jarak_tempuh_ribu_km": 57.056,
            "total_fitur": 2,
            "tipe_bodi": "SUV",
        },
    )
    assert sim.status_code == 200, sim.text
    sim_json = sim.json()
    assert "kmedoids_produksi" in sim_json
    assert sim_json["evaluasi"]["konsensus_km_kmed"] is True
    assert sim_json["kmedoids_produksi"]["medoid_acuan"]["car_id"] == 206


def test_buyer_budget_finder_prioritizes_price():
    """Budget < 100 Jt with year 2024 and untouched km=40/fitur=3 (or even fitur=11) must NOT predict Premium."""
    for fitur_val in (1, 3, 11):
        res = client.post(
            "/api/uji-komparasi-skenario",
            json={
                "harga_rp": 90_000_000,
                "tahun": 2024,
                "jarak_tempuh_ribu_km": 40,
                "total_fitur": fitur_val,
                "tipe_bodi": "MPV",
                "prioritaskan_harga": True,
            },
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["produksi"]["klaster"] == 1
        assert body["kmedoids_produksi"]["klaster"] == 1
        assert body["evaluasi"]["konsensus_km_kmed"] is True

    # Low budget + older year + high mileage -> Ekonomis (2)
    res_eko = client.post(
        "/api/uji-komparasi-skenario",
        json={
            "harga_rp": 90_000_000,
            "tahun": 2015,
            "jarak_tempuh_ribu_km": 110,
            "total_fitur": 1,
            "tipe_bodi": "MPV",
            "prioritaskan_harga": True,
        },
    )
    assert res_eko.status_code == 200, res_eko.text
    assert res_eko.json()["produksi"]["klaster"] == 2
    assert res_eko.json()["kmedoids_produksi"]["klaster"] == 2

    # Sweeping ONLY price at balanced defaults (tahun=2018, km=60, fitur=1) must reach all 3 segments
    seen_clusters = set()
    for price_rp in (90_000_000, 165_000_000, 260_000_000):
        r = client.post(
            "/api/uji-komparasi-skenario",
            json={
                "harga_rp": price_rp,
                "tahun": 2018,
                "jarak_tempuh_ribu_km": 60,
                "total_fitur": 1,
                "tipe_bodi": "MPV",
                "prioritaskan_harga": True,
            },
        )
        assert r.status_code == 200, r.text
        seen_clusters.add(r.json()["produksi"]["klaster"])
    assert seen_clusters == {0, 1, 2}


def test_catalog_empty_filter_returns_closest_similar_cars():
    """Strict criteria with 0 exact matches (e.g., Rp 70 Jt + 2024 + low KM) must still return closest similar cars."""
    res = client.get("/api/cari?harga_max=70000000&tahun_min=2024&km_max=20&segmen=ekonomis")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"] == 0
    assert len(body["items"]) == 0
    assert len(body["rekomendasi_alternatif"]) == 9
    assert body["diagnosis"] is not None
    assert len(body["diagnosis"]["saran"]) >= 1

