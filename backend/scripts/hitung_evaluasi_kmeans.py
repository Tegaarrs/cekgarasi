"""
Menghitung evaluasi Dual-Model K-Means & K-Medoids (FasterPAM)
dari dataset resmi used_car.csv (609 unit) dan menyimpannya ke
artifacts/model_kmedoids.pkl serta artifacts/evaluasi_kmeans.json.

    cd backend
    venv\\Scripts\\python.exe scripts\\hitung_evaluasi_kmeans.py
"""
from sync_dataset_and_train_kmedoids import main

if __name__ == "__main__":
    main()
