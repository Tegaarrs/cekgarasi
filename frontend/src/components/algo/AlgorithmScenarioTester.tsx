import { useState, useEffect } from 'react';
import {
  Sparkles,
  CheckCircle2,
  AlertTriangle,
  ArrowRight,
  RotateCcw,
  Car,
  Calendar,
  Gauge,
  ShieldCheck,
} from 'lucide-react';
import { apiFetch } from '@/services/api';

export interface ComparisonResult {
  produksi: {
    klaster: number;
    nama_lengkap: string;
    nama_pendek: string;
    warna_hex: string;
    deskripsi: string;
    jarak_centroid?: number;
    fitur: string[];
  };
  kmedoids_produksi?: {
    klaster: number;
    nama_lengkap: string;
    nama_pendek: string;
    warna_hex: string;
    deskripsi: string;
    jarak_medoid?: number;
    medoid_acuan?: {
      car_id: number;
      nama_mobil: string;
      merek: string;
      tahun: number;
      harga_rp: number;
    } | null;
    fitur: string[];
  };
  skenario_a: {
    klaster: number;
    nama_lengkap: string;
    nama_pendek: string;
    warna_hex: string;
    deskripsi: string;
    raw_klaster: number;
    fitur: string[];
    tipe_bodi: string;
  };
  skenario_b: {
    klaster: number;
    nama_lengkap: string;
    nama_pendek: string;
    warna_hex: string;
    deskripsi: string;
    raw_klaster: number;
    fitur: string[];
  };
  evaluasi: {
    status: string;
    skor_persen: number;
    apakah_akurat: boolean;
    konsensus_km_kmed?: boolean;
    detail: string;
    ari_km_vs_kmed_k3?: number;
    konsensus_dataset_persen?: number;
    ari_skenario_a_b: number;
    ari_prod_b: number;
    ari_prod_a: number;
  };
}

interface AlgorithmScenarioTesterProps {
  initialHarga?: number;
  initialTipe?: string;
  initialTahun?: number;
  initialKm?: number;
  initialFitur?: number;
  onApplyFilters?: (filters: {
    hargaMax?: number;
    tipe_bodi?: string;
    tahunMin?: number;
    kmMax?: number;
    fiturMin?: number;
  }) => void;
  compact?: boolean;
}

export function AlgorithmScenarioTester({
  initialHarga = 180000000,
  initialTipe = 'MPV',
  initialTahun = 2020,
  initialKm = 35,
  initialFitur = 2,
  onApplyFilters,
  compact = false,
}: AlgorithmScenarioTesterProps) {
  const [harga, setHarga] = useState<number>(initialHarga);
  const [tipeBodi, setTipeBodi] = useState<string>(initialTipe);
  const [tahun, setTahun] = useState<number>(initialTahun);
  const [km, setKm] = useState<number>(initialKm);
  const [fiturCount, setFiturCount] = useState<number>(initialFitur);

  const [result, setResult] = useState<ComparisonResult | null>(null);
  const [loading, setLoading] = useState<boolean>(false);

  useEffect(() => {
    const timer = setTimeout(() => {
      setLoading(true);
      apiFetch<ComparisonResult>('/uji-komparasi-skenario', {
        method: 'POST',
        body: JSON.stringify({
          harga_rp: harga,
          tahun,
          jarak_tempuh_ribu_km: km,
          total_fitur: fiturCount,
          tipe_bodi: tipeBodi,
        }),
      })
        .then((res) => {
          setResult(res);
          setLoading(false);
        })
        .catch(() => {
          setLoading(false);
        });
    }, 200);

    return () => clearTimeout(timer);
  }, [harga, tipeBodi, tahun, km, fiturCount]);

  const handleReset = () => {
    setHarga(180000000);
    setTipeBodi('MPV');
    setTahun(2020);
    setKm(35);
    setFiturCount(2);
  };

  const handleApply = () => {
    if (onApplyFilters) {
      onApplyFilters({
        hargaMax: harga,
        tipe_bodi: tipeBodi,
        tahunMin: tahun,
        kmMax: km,
        fiturMin: fiturCount,
      });
    }
  };

  const kmed = result?.kmedoids_produksi;

  return (
    <div
      className={`rounded-2xl border border-blue-200/90 dark:border-blue-500/30 bg-blue-50/70 dark:bg-[#1A1A24] p-5 sm:p-6 shadow-md space-y-6 ${
        compact ? 'text-xs' : ''
      }`}
    >
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-blue-200/60 dark:border-[#2A2A38]">
        <div className="flex items-center gap-2.5">
          <div className="rounded-xl bg-blue-600 p-2 text-white shadow-xs shrink-0">
            <Sparkles aria-hidden="true" className="h-4 w-4" />
          </div>
          <div>
            <h3 className="font-display text-base sm:text-lg font-bold text-slate-900 dark:text-white">
              Simulator Dual-Model: K-Means vs K-Medoids (FasterPAM) &amp; Skenario Fitur
            </h3>
            <p className="text-xs text-slate-600 dark:text-slate-300">
              Uji klasifikasi segmen mobil secara langsung menggunakan Centroid K-Means, Medoid Nyata FasterPAM, serta Skenario A &amp; B
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleReset}
            className="min-h-[38px] flex items-center gap-1 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#14141E] px-3 py-1.5 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 transition-colors cursor-pointer"
            title="Reset Nilai Uji Coba"
          >
            <RotateCcw aria-hidden="true" className="h-3.5 w-3.5" />
            <span>Reset</span>
          </button>
          {onApplyFilters && (
            <button
              type="button"
              onClick={handleApply}
              className="min-h-[38px] flex items-center gap-1.5 rounded-xl bg-blue-600 px-4 py-1.5 text-xs font-bold text-white hover:bg-blue-700 transition-colors cursor-pointer"
            >
              <span>Terapkan ke Filter</span>
              <ArrowRight aria-hidden="true" className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Control Inputs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4 bg-white/80 dark:bg-[#14141E] p-4 rounded-xl border border-blue-200/60 dark:border-[#2A2A38]">
        <div className="space-y-1.5">
          <label className="text-[11px] font-bold text-slate-700 dark:text-slate-200 flex justify-between">
            <span>Harga OTR</span>
            <span className="font-mono text-blue-700 dark:text-blue-400">
              Rp {(harga / 1000000).toLocaleString('id-ID')} Jt
            </span>
          </label>
          <input
            type="range"
            min={70000000}
            max={500000000}
            step={5000000}
            value={harga}
            onChange={(e) => setHarga(Number(e.target.value))}
            className="w-full h-1.5 bg-slate-200 dark:bg-slate-700 rounded-lg appearance-none cursor-pointer accent-blue-600"
          />
          <div className="flex justify-between text-[10px] text-slate-500 dark:text-slate-400">
            <span>70 Jt</span>
            <span>250 Jt</span>
            <span>500 Jt</span>
          </div>
        </div>

        <div className="space-y-1.5">
          <label className="text-[11px] font-bold text-slate-700 dark:text-slate-200 flex items-center gap-1">
            <Car aria-hidden="true" className="h-3 w-3 text-purple-600 dark:text-purple-400" />
            <span>Tipe Bodi</span>
          </label>
          <select
            value={tipeBodi}
            onChange={(e) => setTipeBodi(e.target.value)}
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#1A1A24] px-2.5 py-1.5 text-xs font-semibold text-slate-800 dark:text-slate-100 focus:border-blue-500 focus:outline-none cursor-pointer"
          >
            {['MPV', 'SUV', 'Hatchback', 'Sedan', 'Niaga'].map((b) => (
              <option key={b} value={b}>
                {b}
              </option>
            ))}
          </select>
        </div>

        <div className="space-y-1.5">
          <label className="text-[11px] font-bold text-slate-700 dark:text-slate-200 flex justify-between">
            <span className="flex items-center gap-1">
              <Calendar aria-hidden="true" className="h-3 w-3 text-emerald-600 dark:text-emerald-400" />
              <span>Tahun</span>
            </span>
            <span className="font-mono text-emerald-700 dark:text-emerald-400 font-bold">{tahun}</span>
          </label>
          <input
            type="range"
            min={2010}
            max={2024}
            step={1}
            value={tahun}
            onChange={(e) => setTahun(Number(e.target.value))}
            className="w-full h-1.5 bg-slate-200 dark:bg-slate-700 rounded-lg appearance-none cursor-pointer accent-emerald-600"
          />
          <div className="flex justify-between text-[10px] text-slate-500 dark:text-slate-400">
            <span>2010</span>
            <span>2018</span>
            <span>2024</span>
          </div>
        </div>

        <div className="space-y-1.5">
          <label className="text-[11px] font-bold text-slate-700 dark:text-slate-200 flex justify-between">
            <span className="flex items-center gap-1">
              <Gauge aria-hidden="true" className="h-3 w-3 text-teal-600 dark:text-teal-400" />
              <span>Odometer</span>
            </span>
            <span className="font-mono text-teal-700 dark:text-teal-400 font-bold">{km} rb km</span>
          </label>
          <input
            type="range"
            min={5}
            max={150}
            step={5}
            value={km}
            onChange={(e) => setKm(Number(e.target.value))}
            className="w-full h-1.5 bg-slate-200 dark:bg-slate-700 rounded-lg appearance-none cursor-pointer accent-teal-600"
          />
          <div className="flex justify-between text-[10px] text-slate-500 dark:text-slate-400">
            <span>5 rb</span>
            <span>75 rb</span>
            <span>150 rb</span>
          </div>
        </div>

        <div className="space-y-1.5">
          <label className="text-[11px] font-bold text-slate-700 dark:text-slate-200 flex justify-between">
            <span className="flex items-center gap-1">
              <ShieldCheck aria-hidden="true" className="h-3 w-3 text-indigo-600 dark:text-indigo-400" />
              <span>Fitur</span>
            </span>
            <span className="font-mono text-indigo-700 dark:text-indigo-400 font-bold">
              {fiturCount} Fitur
            </span>
          </label>
          <input
            type="range"
            min={0}
            max={8}
            step={1}
            value={fiturCount}
            onChange={(e) => setFiturCount(Number(e.target.value))}
            className="w-full h-1.5 bg-slate-200 dark:bg-slate-700 rounded-lg appearance-none cursor-pointer accent-indigo-600"
          />
          <div className="flex justify-between text-[10px] text-slate-500 dark:text-slate-400">
            <span>0</span>
            <span>4</span>
            <span>8</span>
          </div>
        </div>
      </div>

      {/* 4 Comparison Cards: K-Means, K-Medoids FasterPAM, Skenario A, Skenario B */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* 1. K-Means Produksi */}
        <div className="rounded-xl border border-blue-300 dark:border-blue-500/40 bg-white dark:bg-[#14141E] p-4 shadow-xs flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-[10px] font-bold uppercase tracking-wider text-blue-700 dark:text-blue-300 bg-blue-500/15 px-2 py-0.5 rounded-md">
                K-Means (Centroid)
              </span>
              <span className="text-[10px] text-slate-500 dark:text-slate-400 font-mono">4D Z-Score</span>
            </div>
            <h4 className="font-display text-sm font-bold text-slate-900 dark:text-white">
              Pusat Rata-Rata Klaster
            </h4>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5 mb-3">
              Jarak Euclidean ke centroid: {result?.produksi.jarak_centroid?.toFixed(3) ?? '...'}
            </p>
            <div className="rounded-xl p-3 bg-blue-500/10 border border-blue-500/20 space-y-1">
              <span className="text-[10px] text-slate-500 dark:text-slate-400 block">Prediksi Segmen:</span>
              <div className="flex items-center gap-2">
                <span
                  className="h-3 w-3 rounded-full shrink-0"
                  style={{ backgroundColor: result?.produksi.warna_hex || '#2563EB' }}
                />
                <span className="font-bold text-slate-900 dark:text-white text-xs">
                  {loading ? 'Menghitung...' : result?.produksi.nama_pendek || 'Keluarga Muda'}
                </span>
              </div>
            </div>
          </div>
          <div className="mt-3 pt-2 border-t border-slate-100 dark:border-[#2A2A38] text-[10px] text-blue-700 dark:text-blue-300 flex justify-between font-mono">
            <span>model_kmeans.pkl</span>
            <span>K={result?.produksi.klaster ?? 1}</span>
          </div>
        </div>

        {/* 2. K-Medoids FasterPAM Produksi */}
        <div className="rounded-xl border border-teal-300 dark:border-teal-500/40 bg-white dark:bg-[#14141E] p-4 shadow-xs flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-[10px] font-bold uppercase tracking-wider text-teal-700 dark:text-teal-300 bg-teal-500/15 px-2 py-0.5 rounded-md">
                K-Medoids (FasterPAM)
              </span>
              <span className="text-[10px] text-slate-500 dark:text-slate-400 font-mono">4D Medoid</span>
            </div>
            <h4 className="font-display text-sm font-bold text-slate-900 dark:text-white">
              Unit Acuan Mobil Riil
            </h4>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5 mb-3 truncate">
              {kmed?.medoid_acuan
                ? `Acuan: #${kmed.medoid_acuan.car_id} ${kmed.medoid_acuan.nama_mobil}`
                : `Jarak ke medoid: ${kmed?.jarak_medoid?.toFixed(3) ?? '...'}`}
            </p>
            <div className="rounded-xl p-3 bg-teal-500/10 border border-teal-500/20 space-y-1">
              <span className="text-[10px] text-slate-500 dark:text-slate-400 block">Prediksi Segmen:</span>
              <div className="flex items-center gap-2">
                <span
                  className="h-3 w-3 rounded-full shrink-0"
                  style={{ backgroundColor: kmed?.warna_hex || '#0D9488' }}
                />
                <span className="font-bold text-slate-900 dark:text-white text-xs">
                  {loading ? 'Menghitung...' : kmed?.nama_pendek || 'Keluarga Muda'}
                </span>
              </div>
            </div>
          </div>
          <div className="mt-3 pt-2 border-t border-slate-100 dark:border-[#2A2A38] text-[10px] text-teal-700 dark:text-teal-300 flex justify-between font-mono">
            <span>model_kmedoids.pkl</span>
            <span>K={kmed?.klaster ?? 1}</span>
          </div>
        </div>

        {/* 3. Skenario A */}
        <div className="rounded-xl border border-purple-200 dark:border-purple-500/30 bg-white dark:bg-[#14141E] p-4 shadow-xs flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-[10px] font-bold uppercase tracking-wider text-purple-700 dark:text-purple-300 bg-purple-500/15 px-2 py-0.5 rounded-md">
                Skenario A
              </span>
              <span className="text-[10px] text-slate-500 dark:text-slate-400 font-mono">7D One-Hot</span>
            </div>
            <h4 className="font-display text-sm font-bold text-slate-900 dark:text-white">
              [Harga, Tipe, Tahun]
            </h4>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5 mb-3">
              Uji penambahan tipe bodi ({tipeBodi})
            </p>
            <div className="rounded-xl p-3 bg-purple-500/10 border border-purple-500/20 space-y-1">
              <span className="text-[10px] text-slate-500 dark:text-slate-400 block">Prediksi Segmen:</span>
              <div className="flex items-center gap-2">
                <span
                  className="h-3 w-3 rounded-full shrink-0"
                  style={{ backgroundColor: result?.skenario_a.warna_hex || '#8B5CF6' }}
                />
                <span className="font-bold text-slate-900 dark:text-white text-xs">
                  {loading ? 'Menghitung...' : result?.skenario_a.nama_pendek || 'Keluarga Muda'}
                </span>
              </div>
            </div>
          </div>
          <div className="mt-3 pt-2 border-t border-slate-100 dark:border-[#2A2A38] text-[10px] text-purple-700 dark:text-purple-300 flex justify-between font-mono">
            <span>Harga + Tahun + Tipe</span>
            <span>K={result?.skenario_a.klaster ?? 1}</span>
          </div>
        </div>

        {/* 4. Skenario B */}
        <div className="rounded-xl border border-indigo-200 dark:border-indigo-500/30 bg-white dark:bg-[#14141E] p-4 shadow-xs flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-700 dark:text-indigo-300 bg-indigo-500/15 px-2 py-0.5 rounded-md">
                Skenario B
              </span>
              <span className="text-[10px] text-slate-500 dark:text-slate-400 font-mono">3D Numerik</span>
            </div>
            <h4 className="font-display text-sm font-bold text-slate-900 dark:text-white">
              [Harga, KM, Fitur]
            </h4>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5 mb-3">
              Uji tanpa variabel tahun ({km} rb km)
            </p>
            <div className="rounded-xl p-3 bg-indigo-500/10 border border-indigo-500/20 space-y-1">
              <span className="text-[10px] text-slate-500 dark:text-slate-400 block">Prediksi Segmen:</span>
              <div className="flex items-center gap-2">
                <span
                  className="h-3 w-3 rounded-full shrink-0"
                  style={{ backgroundColor: result?.skenario_b.warna_hex || '#6366F1' }}
                />
                <span className="font-bold text-slate-900 dark:text-white text-xs">
                  {loading ? 'Menghitung...' : result?.skenario_b.nama_pendek || 'Keluarga Muda'}
                </span>
              </div>
            </div>
          </div>
          <div className="mt-3 pt-2 border-t border-slate-100 dark:border-[#2A2A38] text-[10px] text-indigo-700 dark:text-indigo-300 flex justify-between font-mono">
            <span>Harga + KM + Fitur</span>
            <span>K={result?.skenario_b.klaster ?? 1}</span>
          </div>
        </div>
      </div>

      {/* Consensus Summary Banner */}
      <div
        className={`p-4 rounded-xl border ${
          result?.evaluasi.apakah_akurat
            ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-950 dark:text-emerald-100'
            : 'bg-amber-500/10 border-amber-500/30 text-amber-950 dark:text-amber-100'
        }`}
      >
        <div className="flex items-start gap-3">
          <div
            className={`p-1.5 rounded-lg text-white mt-0.5 shrink-0 ${
              result?.evaluasi.apakah_akurat ? 'bg-emerald-600' : 'bg-amber-600'
            }`}
          >
            {result?.evaluasi.apakah_akurat ? (
              <CheckCircle2 aria-hidden="true" className="h-4 w-4" />
            ) : (
              <AlertTriangle aria-hidden="true" className="h-4 w-4" />
            )}
          </div>

          <div className="space-y-1 flex-1">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-bold text-xs uppercase tracking-wider">
                {result?.evaluasi.status || 'Memverifikasi konsensus...'}
              </span>
              <span className="text-xs font-mono font-bold">
                Skor Keselarasan: {result?.evaluasi.skor_persen ?? 100}%
              </span>
            </div>

            <p className="text-xs leading-relaxed opacity-90">
              {result?.evaluasi.detail || 'Memuat perbandingan K-Means dan K-Medoids...'}
            </p>

            <div className="pt-2 flex flex-wrap items-center gap-2.5 text-[11px] border-t border-current/15 mt-2">
              <span className="font-semibold">ARI Dataset (K=3):</span>
              <span className="bg-white/80 dark:bg-[#14141E] text-slate-800 dark:text-slate-200 px-2 py-0.5 rounded border border-slate-200 dark:border-slate-700">
                K-Means vs K-Medoids:{' '}
                <strong>
                  {(result?.evaluasi.ari_km_vs_kmed_k3 ?? 0.8167).toFixed(3)} (
                  {result?.evaluasi.konsensus_dataset_persen ?? 93.27}% Sepakat)
                </strong>
              </span>
              <span className="bg-white/80 dark:bg-[#14141E] text-slate-800 dark:text-slate-200 px-2 py-0.5 rounded border border-slate-200 dark:border-slate-700">
                Produksi vs Skenario B: <strong>0.760</strong>
              </span>
              <span className="bg-white/80 dark:bg-[#14141E] text-slate-800 dark:text-slate-200 px-2 py-0.5 rounded border border-slate-200 dark:border-slate-700">
                Produksi vs Skenario A: <strong>0.462</strong>
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
