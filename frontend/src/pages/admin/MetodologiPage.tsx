import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'motion/react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  ReferenceLine,
  ScatterChart,
  Scatter,
  Legend,
} from 'recharts';
import {
  Layers,
  GitBranch,
  Database,
  ShieldCheck,
  ArrowRight,
  BarChart3,
  Binary,
  AlertCircle,
  Car,
  ExternalLink,
  GitCompare,
} from 'lucide-react';
import { apiFetch } from '@/services/api';
import { useTheme } from '@/context/ThemeContext';

interface KurvaK {
  k: number;
  inertia: number;
  silhouette: number;
  davies_bouldin?: number;
  calinski_harabasz?: number;
  kmed_loss?: number;
  kmed_silhouette?: number;
  kmed_davies_bouldin?: number;
  kmed_calinski_harabasz?: number;
  ari_km_vs_kmed?: number;
}

interface ProfilItem {
  klaster: number;
  nama_pendek: string;
  nama_lengkap: string;
  warna_hex: string;
  jumlah: number;
  persen: number;
  rata_harga: number;
  median_harga: number;
  rata_tahun: number;
  median_tahun: number;
  rata_km: number;
  median_km: number;
  rata_fitur: number;
  alasan_nama: string;
}

interface PcaPoint {
  id: number;
  nama_mobil?: string;
  x: number;
  y: number;
  klaster: number;
  klaster_kmedoids?: number;
  is_medoid?: boolean;
}

interface MedoidItem {
  klaster: number;
  nama_pendek: string;
  nama_lengkap: string;
  warna_hex: string;
  car_id: number;
  nama_mobil: string;
  merek: string;
  tahun: number;
  jarak_tempuh_ribu_km: number;
  harga_rp: number;
  total_fitur: number;
  transmisi: string;
  pca_x?: number;
  pca_y?: number;
}

interface OutlierIqrItem {
  fitur: string;
  label: string;
  skewness: number;
  q1: number;
  median: number;
  q3: number;
  batas_atas_iqr: number;
  jumlah_outlier: number;
  persen_outlier: number;
}

interface MetodologiData {
  dibuat_pada: string;
  jumlah_data: number;
  sumber_dataset?: string;
  fitur: string[];
  eda?: {
    total_baris: number;
    missing_values: number;
    lokasi_unknown: number;
    perbaikan_format_mileage: number;
    korelasi_harga_vs_cicilan: number;
    outlier_iqr: OutlierIqrItem[];
  };
  kurva_k: KurvaK[];
  k_produksi: number;
  produksi: {
    inertia: number;
    silhouette: number;
    davies_bouldin: number;
    calinski_harabasz?: number;
  };
  kmedoids_produksi?: {
    loss: number;
    silhouette: number;
    davies_bouldin: number;
    calinski_harabasz: number;
    ari_vs_kmeans: number;
    agreement_pct: number;
    confusion_matrix: number[][];
    medoids: MedoidItem[];
    profil: ProfilItem[];
  };
  pca: {
    varian_dijelaskan: number[];
    titik: PcaPoint[];
    centroid: { klaster: number; x: number; y: number }[];
  };
  profil: ProfilItem[];
}

export function MetodologiPage() {
  const { theme } = useTheme();
  const isDark = theme === 'dark';

  const [data, setData] = useState<MetodologiData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pcaAlgo, setPcaAlgo] = useState<'kmeans' | 'kmedoids'>('kmeans');
  const [profileAlgo, setProfileAlgo] = useState<'kmeans' | 'kmedoids'>('kmeans');

  useEffect(() => {
    setLoading(true);
    apiFetch<MetodologiData>('/bi/metodologi')
      .then((res) => {
        setData(res);
        setError(null);
      })
      .catch(() => {
        setError('Gagal memuat evaluasi K-Means & K-Medoids. Pastikan layanan backend aktif.');
      })
      .finally(() => setLoading(false));
  }, []);

  const clusterColors = isDark
    ? ['#60A5FA', '#34D399', '#E879F9']
    : ['#1D4ED8', '#059669', '#7C3AED'];
  const gridStroke = isDark ? '#2A2A38' : '#E2E8F0';
  const axisColor = isDark ? '#94A3B8' : '#64748B';
  const cardSurface =
    'bg-white dark:bg-[#1A1A24] border border-slate-200 dark:border-[#2A2A38] text-slate-900 dark:text-slate-100';

  const kmed = data?.kmedoids_produksi;
  const activeProfiles =
    profileAlgo === 'kmedoids' && kmed?.profil?.length ? kmed.profil : data?.profil || [];
  const pcaPoints = data?.pca?.titik || [];
  const getPointCluster = (pt: PcaPoint) =>
    pcaAlgo === 'kmedoids' ? (pt.klaster_kmedoids ?? pt.klaster) : pt.klaster;

  return (
    <div className="min-h-screen bg-transparent py-6 sm:py-8 px-4 sm:px-6 lg:px-8 transition-colors duration-200">
      <div className="max-w-7xl mx-auto space-y-8">
        {error && (
          <div
            role="alert"
            className="bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-500/40 text-rose-800 dark:text-rose-200 p-4 rounded-2xl flex items-center gap-3 text-xs"
          >
            <AlertCircle aria-hidden="true" className="w-5 h-5 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {loading && (
          <div className={`rounded-3xl p-12 text-center animate-pulse ${cardSurface}`}>
            <Binary aria-hidden="true" className="w-10 h-10 text-blue-600 mx-auto mb-3 animate-spin" />
            <h2 className="font-bold text-sm">Menyiapkan Evaluasi K-Means &amp; K-Medoids (FasterPAM)...</h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
              Memuat statistik EDA, kurva K=2..10, koordinat PCA 2D, centroid, dan unit medoid nyata
            </p>
          </div>
        )}

        {/* Header */}
        <div className={`rounded-3xl p-7 sm:p-8 shadow-xs ${cardSurface}`}>
          <div className="flex flex-wrap items-center gap-2 mb-4">
            <span className="px-3 py-1 rounded-full bg-blue-500/15 text-blue-700 dark:text-blue-300 text-xs font-bold inline-flex items-center gap-1.5">
              <Binary aria-hidden="true" className="w-3.5 h-3.5" />
              <span>Dual-Algorithm Clustering Architecture</span>
            </span>
            <span className="px-3 py-1 rounded-full bg-teal-500/15 text-teal-700 dark:text-teal-300 text-xs font-bold">
              K-Means + K-Medoids (FasterPAM)
            </span>
          </div>

          <h1 className="font-display text-2xl sm:text-3xl font-extrabold text-slate-900 dark:text-white tracking-tight">
            Metodologi &amp; Komparasi Algoritma K-Means vs K-Medoids
          </h1>

          <p className="mt-2.5 text-sm text-slate-600 dark:text-slate-300 max-w-4xl leading-relaxed">
            Dokumentasi empiris pemodelan segmentasi pasar mobil bekas CekGarasi pada{' '}
            <strong>{data?.jumlah_data || 609} unit mobil bekas</strong> dengan menyandingkan pendekatan berbasis rata-rata{' '}
            <strong>K-Means (Centroid)</strong> dan pendekatan tahan-outlier berbasis objek nyata{' '}
            <strong>K-Medoids (FasterPAM)</strong>.
          </p>

          <div className="mt-6 pt-6 border-t border-slate-200/70 dark:border-[#2A2A38] grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div>
              <span className="text-xs text-slate-500 dark:text-slate-400 font-medium block">
                Dataset Bersih
              </span>
              <span className="text-xl font-extrabold text-slate-900 dark:text-white">
                {data?.jumlah_data || 609} Unit
              </span>
              <span className="text-[11px] text-slate-500 dark:text-slate-400 block">
                0 missing · 2 mileage diperbaiki
              </span>
            </div>
            <div>
              <span className="text-xs text-slate-500 dark:text-slate-400 font-medium block">
                K-Means (K = 3)
              </span>
              <span className="text-xl font-extrabold text-blue-600 dark:text-blue-400 tabular-nums">
                Sil {data?.produksi?.silhouette?.toFixed(4) || '0.3061'}
              </span>
              <span className="text-[11px] text-slate-500 dark:text-slate-400 block">
                CHI {data?.produksi?.calinski_harabasz?.toFixed(2) || '283.96'} · DBI{' '}
                {data?.produksi?.davies_bouldin?.toFixed(4) || '1.1081'}
              </span>
            </div>
            <div>
              <span className="text-xs text-slate-500 dark:text-slate-400 font-medium block">
                K-Medoids FasterPAM (K = 3)
              </span>
              <span className="text-xl font-extrabold text-teal-600 dark:text-teal-400 tabular-nums">
                Sil {kmed?.silhouette?.toFixed(4) || '0.3028'}
              </span>
              <span className="text-[11px] text-slate-500 dark:text-slate-400 block">
                CHI {kmed?.calinski_harabasz?.toFixed(2) || '277.34'} · DBI{' '}
                {kmed?.davies_bouldin?.toFixed(4) || '1.1104'}
              </span>
            </div>
            <div>
              <span className="text-xs text-slate-500 dark:text-slate-400 font-medium block">
                Konsensus Partisi (ARI)
              </span>
              <span className="text-xl font-extrabold text-emerald-600 dark:text-emerald-400 tabular-nums">
                {kmed?.agreement_pct ?? 93.27}%
              </span>
              <span className="text-[11px] text-slate-500 dark:text-slate-400 block">
                ARI = {kmed?.ari_vs_kmeans?.toFixed(4) || '0.8167'} (568/609 unit sama)
              </span>
            </div>
          </div>
        </div>

        {/* Section 1: EDA, Skewness/IQR Outliers & Feature Selection */}
        <motion.section
          initial={{ opacity: 0, y: 18 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: '-40px' }}
          transition={{ duration: 0.35 }}
          className={`rounded-3xl p-7 sm:p-8 shadow-xs space-y-6 ${cardSurface}`}
        >
          <div>
            <div className="flex items-center gap-2 mb-1.5">
              <Database aria-hidden="true" className="w-5 h-5 text-blue-600 dark:text-blue-400" />
              <h2 className="font-display text-xl font-bold text-slate-900 dark:text-white">
                1. Exploratory Data Analysis (EDA), Pembersihan &amp; Seleksi 4 Variabel
              </h2>
            </div>
            <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-300 leading-relaxed">
              Tahap pra-pemrosesan menormalisasi satuan jarak tempuh, mengeliminasi multikolinearitas antara harga tunai dan cicilan bulanan (korelasi r ={' '}
              <strong>{data?.eda?.korelasi_harga_vs_cicilan?.toFixed(3) || '1.000'}</strong>), serta memetakan kemencengan distribusi (outlier IQR) yang memotivasi pengujian K-Medoids.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            {[
              {
                code: 'harga_rp',
                title: 'Harga Mobil (Rp)',
                desc: 'Rentang Rp 77 Jt s.d. Rp 542 Jt (Median Rp 177 Jt). Skewness positif dengan 26 unit SUV/sedan mewah sebagai outlier atas IQR.',
                tone: 'text-blue-700 dark:text-blue-300',
              },
              {
                code: 'tahun',
                title: 'Tahun Pembuatan',
                desc: 'Rentang 2010 s.d. 2023 (Median 2018). Merepresentasikan depresiasi usia pakai dan generasi teknologi kendaraan.',
                tone: 'text-emerald-700 dark:text-emerald-300',
              },
              {
                code: 'jarak_tempuh_ribu_km',
                title: 'Jarak Tempuh (Ribu km)',
                desc: 'Dua baris tanpa titik ribuan (ERTIGA GL 1.5: 178 -> 0,178 rb km & S-PRESSO 1.0: 245 -> 0,245 rb km) telah diseragamkan.',
                tone: 'text-teal-700 dark:text-teal-300',
              },
              {
                code: 'total_fitur',
                title: 'Skor 11 Fitur Biner',
                desc: 'Akumulasi 11 atribut fitur kenyamanan & keselamatan (kamera mundur, spion lipat otomatis, VSC, keyless, sunroof, dll).',
                tone: 'text-amber-700 dark:text-amber-300',
              },
            ].map((f) => (
              <div
                key={f.code}
                className="p-4 rounded-2xl bg-slate-50 dark:bg-[#14141E] border border-slate-200/80 dark:border-[#2A2A38]"
              >
                <span className={`font-mono text-xs font-bold block mb-1 ${f.tone}`}>{f.code}</span>
                <h3 className="font-bold text-sm text-slate-900 dark:text-white mb-1">{f.title}</h3>
                <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">{f.desc}</p>
              </div>
            ))}
          </div>

          {data?.eda?.outlier_iqr && data.eda.outlier_iqr.length > 0 && (
            <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-[#2A2A38]">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="bg-slate-50 dark:bg-[#14141E] border-b border-slate-200 dark:border-[#2A2A38] text-slate-600 dark:text-slate-300 font-bold">
                    <th className="py-2.5 px-4">Variabel Numerik</th>
                    <th className="py-2.5 px-4">Skewness</th>
                    <th className="py-2.5 px-4">Q1</th>
                    <th className="py-2.5 px-4">Median</th>
                    <th className="py-2.5 px-4">Q3</th>
                    <th className="py-2.5 px-4">Batas Atas IQR</th>
                    <th className="py-2.5 px-4">Jumlah Outlier IQR</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-[#2A2A38] text-slate-700 dark:text-slate-200">
                  {data.eda.outlier_iqr.map((o) => (
                    <tr key={o.fitur}>
                      <td className="py-2.5 px-4 font-semibold">{o.label}</td>
                      <td className="py-2.5 px-4 font-mono">{o.skewness}</td>
                      <td className="py-2.5 px-4 font-mono">{o.q1}</td>
                      <td className="py-2.5 px-4 font-mono font-bold">{o.median}</td>
                      <td className="py-2.5 px-4 font-mono">{o.q3}</td>
                      <td className="py-2.5 px-4 font-mono">{o.batas_atas_iqr}</td>
                      <td className="py-2.5 px-4 font-mono font-bold text-amber-700 dark:text-amber-300">
                        {o.jumlah_outlier} unit ({o.persen_outlier}%)
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </motion.section>

        {/* Section 2: Kurva K = 2..10 K-Means vs K-Medoids */}
        <motion.section
          initial={{ opacity: 0, y: 18 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: '-40px' }}
          transition={{ duration: 0.35 }}
          className={`rounded-3xl p-7 sm:p-8 shadow-xs space-y-6 ${cardSurface}`}
        >
          <div>
            <div className="flex items-center gap-2 mb-1.5">
              <BarChart3 aria-hidden="true" className="w-5 h-5 text-blue-600 dark:text-blue-400" />
              <h2 className="font-display text-xl font-bold text-slate-900 dark:text-white">
                2. Evaluasi Rentang Klaster K = 2 hingga K = 10 (Dual-Algorithm)
              </h2>
            </div>
            <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-300 leading-relaxed">
              Perbandingan kurva fungsi objektif (Inersia SSE vs FasterPAM Total Loss) serta Silhouette Coefficient menunjukkan bahwa struktur 3 klaster memberikan titik keseimbangan matematis dan konsensus tertinggi.
            </p>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Objective Loss Curve */}
            <div className="border border-slate-200 dark:border-[#2A2A38] rounded-2xl p-5 bg-slate-50/50 dark:bg-[#14141E]">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h3 className="font-bold text-sm text-slate-900 dark:text-white">
                    Fungsi Objektif: Inersia K-Means vs Loss FasterPAM
                  </h3>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    Titik patah siku (elbow) terbentuk tegas pada K=3
                  </p>
                </div>
                <span className="px-2.5 py-1 rounded-md bg-blue-500/15 text-blue-700 dark:text-blue-300 text-xs font-bold">
                  Elbow K=3
                </span>
              </div>

              <div className="h-64 w-full">
                {data?.kurva_k ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={data.kurva_k} margin={{ top: 10, right: 16, left: 0, bottom: 5 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                      <XAxis dataKey="k" stroke={axisColor} fontSize={11} />
                      <YAxis stroke={axisColor} fontSize={11} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: isDark ? '#16161F' : '#FFFFFF',
                          borderColor: isDark ? '#2A2A38' : '#CBD5E1',
                          borderRadius: '12px',
                          fontSize: '12px',
                        }}
                      />
                      <Legend wrapperStyle={{ fontSize: '12px' }} />
                      <ReferenceLine x={3} stroke="#10B981" strokeDasharray="4 4" />
                      <Line
                        type="monotone"
                        dataKey="inertia"
                        name="Inersia K-Means (SSE)"
                        stroke="#2563EB"
                        strokeWidth={2.5}
                        dot={{ r: 4 }}
                      />
                      <Line
                        type="monotone"
                        dataKey="kmed_loss"
                        name="Loss K-Medoids (FasterPAM)"
                        stroke="#0D9488"
                        strokeWidth={2.5}
                        strokeDasharray="5 3"
                        dot={{ r: 4 }}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                ) : null}
              </div>
            </div>

            {/* Dual Silhouette Curve K=2..10 */}
            <div className="border border-slate-200 dark:border-[#2A2A38] rounded-2xl p-5 bg-slate-50/50 dark:bg-[#14141E]">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h3 className="font-bold text-sm text-slate-900 dark:text-white">
                    Silhouette Score: K-Means vs K-Medoids (K = 2 s.d. 10)
                  </h3>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    K=3 menyatukan skor puncak K-Medoids (0,3028) &amp; K-Means (0,3061)
                  </p>
                </div>
                <span className="px-2.5 py-1 rounded-md bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 text-xs font-bold">
                  ARI K=3: 0,8167
                </span>
              </div>

              <div className="h-64 w-full">
                {data?.kurva_k ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={data.kurva_k} margin={{ top: 10, right: 16, left: 0, bottom: 5 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                      <XAxis dataKey="k" stroke={axisColor} fontSize={11} />
                      <YAxis domain={[0.18, 0.35]} stroke={axisColor} fontSize={11} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: isDark ? '#16161F' : '#FFFFFF',
                          borderColor: isDark ? '#2A2A38' : '#CBD5E1',
                          borderRadius: '12px',
                          fontSize: '12px',
                        }}
                      />
                      <Legend wrapperStyle={{ fontSize: '12px' }} />
                      <ReferenceLine x={3} stroke="#10B981" strokeDasharray="4 4" />
                      <Line
                        type="monotone"
                        dataKey="silhouette"
                        name="Silhouette K-Means"
                        stroke="#2563EB"
                        strokeWidth={2.5}
                        dot={{ r: 4 }}
                      />
                      <Line
                        type="monotone"
                        dataKey="kmed_silhouette"
                        name="Silhouette K-Medoids"
                        stroke="#0D9488"
                        strokeWidth={2.5}
                        strokeDasharray="5 3"
                        dot={{ r: 4 }}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                ) : null}
              </div>
            </div>
          </div>
        </motion.section>

        {/* Section 3: Interactive PCA 2D Projection with K-Means / K-Medoids Toggle */}
        <motion.section
          initial={{ opacity: 0, y: 18 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: '-40px' }}
          transition={{ duration: 0.35 }}
          className={`rounded-3xl p-7 sm:p-8 shadow-xs space-y-6 ${cardSurface}`}
        >
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2 mb-1">
                <GitBranch aria-hidden="true" className="w-5 h-5 text-blue-600 dark:text-blue-400" />
                <h2 className="font-display text-xl font-bold text-slate-900 dark:text-white">
                  3. Proyeksi PCA 2D: Partisi K-Means vs K-Medoids (FasterPAM)
                </h2>
              </div>
              <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-300">
                Dua komponen utama pertama menjelaskan{' '}
                <strong>
                  {data ? Math.round((data.pca.varian_dijelaskan[0] + data.pca.varian_dijelaskan[1]) * 100) : 78}%
                </strong>{' '}
                total variansi data. Gunakan tombol di kanan untuk membandingkan batas partisi kedua algoritma.
              </p>
            </div>

            <div className="flex items-center gap-1.5 bg-slate-100 dark:bg-[#14141E] p-1.5 rounded-xl border border-slate-200 dark:border-[#2A2A38] shrink-0">
              <button
                type="button"
                onClick={() => setPcaAlgo('kmeans')}
                className={`min-h-[36px] px-3.5 py-1.5 rounded-lg text-xs font-bold transition-colors cursor-pointer ${
                  pcaAlgo === 'kmeans'
                    ? 'bg-[#2563EB] text-white'
                    : 'text-slate-700 dark:text-slate-300 hover:bg-white dark:hover:bg-white/5'
                }`}
              >
                Label K-Means
              </button>
              <button
                type="button"
                onClick={() => setPcaAlgo('kmedoids')}
                className={`min-h-[36px] px-3.5 py-1.5 rounded-lg text-xs font-bold transition-colors cursor-pointer ${
                  pcaAlgo === 'kmedoids'
                    ? 'bg-teal-600 text-white'
                    : 'text-slate-700 dark:text-slate-300 hover:bg-white dark:hover:bg-white/5'
                }`}
              >
                Label K-Medoids
              </button>
            </div>
          </div>

          <div className="border border-slate-200 dark:border-[#2A2A38] rounded-2xl p-5 bg-slate-50/50 dark:bg-[#14141E]">
            <div className="flex flex-wrap items-center justify-between gap-3 mb-4 text-xs font-semibold">
              <div className="flex flex-wrap items-center gap-4">
                {[0, 1, 2].map((segIdx) => {
                  const cnt = pcaPoints.filter((t) => getPointCluster(t) === segIdx).length;
                  const names = ['Segmen 0: Premium', 'Segmen 1: Keluarga Muda', 'Segmen 2: Ekonomis'];
                  return (
                    <span key={segIdx} className="inline-flex items-center gap-1.5 text-slate-800 dark:text-slate-200">
                      <span
                        className="w-3 h-3 rounded-full"
                        style={{ backgroundColor: clusterColors[segIdx] }}
                      />
                      <span>
                        {names[segIdx]} ({cnt} unit)
                      </span>
                    </span>
                  );
                })}
              </div>
              <span className="text-slate-500 dark:text-slate-400">
                Mode aktif: {pcaAlgo === 'kmeans' ? 'K-Means (Centroid)' : 'K-Medoids (FasterPAM)'}
              </span>
            </div>

            <div className="h-80 w-full">
              {pcaPoints.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart margin={{ top: 16, right: 20, bottom: 20, left: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                    <XAxis
                      type="number"
                      dataKey="x"
                      name="PC1"
                      stroke={axisColor}
                      fontSize={11}
                      label={{ value: 'PC1 (Variansi Utama Harga & Fitur)', position: 'insideBottom', offset: -10, fontSize: 11, fill: axisColor }}
                    />
                    <YAxis
                      type="number"
                      dataKey="y"
                      name="PC2"
                      stroke={axisColor}
                      fontSize={11}
                      label={{ value: 'PC2 (Usia & Odometer)', angle: -90, position: 'insideLeft', fontSize: 11, fill: axisColor }}
                    />
                    <Tooltip
                      cursor={{ strokeDasharray: '3 3' }}
                      contentStyle={{
                        backgroundColor: isDark ? '#16161F' : '#FFFFFF',
                        borderColor: isDark ? '#2A2A38' : '#CBD5E1',
                        borderRadius: '12px',
                        fontSize: '12px',
                      }}
                    />
                    <Scatter
                      name="Premium"
                      data={pcaPoints.filter((t) => getPointCluster(t) === 0)}
                      fill={clusterColors[0]}
                      opacity={0.72}
                    />
                    <Scatter
                      name="Keluarga Muda"
                      data={pcaPoints.filter((t) => getPointCluster(t) === 1)}
                      fill={clusterColors[1]}
                      opacity={0.72}
                    />
                    <Scatter
                      name="Ekonomis"
                      data={pcaPoints.filter((t) => getPointCluster(t) === 2)}
                      fill={clusterColors[2]}
                      opacity={0.72}
                    />
                  </ScatterChart>
                </ResponsiveContainer>
              ) : null}
            </div>
          </div>
        </motion.section>

        {/* Section 4: Centroid (K-Means) vs Real Medoid Cars (K-Medoids FasterPAM) + Confusion Matrix */}
        <motion.section
          initial={{ opacity: 0, y: 18 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: '-40px' }}
          transition={{ duration: 0.35 }}
          className={`rounded-3xl p-7 sm:p-8 shadow-xs space-y-6 ${cardSurface}`}
        >
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2 mb-1">
                <Layers aria-hidden="true" className="w-5 h-5 text-blue-600 dark:text-blue-400" />
                <h2 className="font-display text-xl font-bold text-slate-900 dark:text-white">
                  4. Profil Segmen &amp; Pusat Klaster: Centroid vs Unit Medoid Nyata
                </h2>
              </div>
              <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-300">
                Bandingkan distribusi statistik ke-3 segmen ketika dipartisi oleh K-Means maupun K-Medoids FasterPAM.
              </p>
            </div>

            <div className="flex items-center gap-1.5 bg-slate-100 dark:bg-[#14141E] p-1.5 rounded-xl border border-slate-200 dark:border-[#2A2A38] shrink-0">
              <button
                type="button"
                onClick={() => setProfileAlgo('kmeans')}
                className={`min-h-[36px] px-3.5 py-1.5 rounded-lg text-xs font-bold transition-colors cursor-pointer ${
                  profileAlgo === 'kmeans'
                    ? 'bg-[#2563EB] text-white'
                    : 'text-slate-700 dark:text-slate-300 hover:bg-white dark:hover:bg-white/5'
                }`}
              >
                Profil K-Means
              </button>
              <button
                type="button"
                onClick={() => setProfileAlgo('kmedoids')}
                className={`min-h-[36px] px-3.5 py-1.5 rounded-lg text-xs font-bold transition-colors cursor-pointer ${
                  profileAlgo === 'kmedoids'
                    ? 'bg-teal-600 text-white'
                    : 'text-slate-700 dark:text-slate-300 hover:bg-white dark:hover:bg-white/5'
                }`}
              >
                Profil K-Medoids
              </button>
            </div>
          </div>

          <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-[#2A2A38]">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-[#2A2A38] bg-slate-50 dark:bg-[#14141E] text-slate-700 dark:text-slate-200 font-bold">
                  <th className="py-3 px-4">Segmen Pasar</th>
                  <th className="py-3 px-4">Pangsa ({profileAlgo === 'kmeans' ? 'K-Means' : 'K-Medoids'})</th>
                  <th className="py-3 px-4">Median Harga</th>
                  <th className="py-3 px-4">Rata-rata Harga</th>
                  <th className="py-3 px-4">Tahun (Rata / Median)</th>
                  <th className="py-3 px-4">Odometer Rata-rata</th>
                  <th className="py-3 px-4">Rata-rata Fitur</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-[#2A2A38] text-slate-700 dark:text-slate-200">
                {activeProfiles.map((prof) => (
                  <tr key={prof.klaster} className="hover:bg-slate-50 dark:hover:bg-white/5">
                    <td className="py-3 px-4 font-bold flex items-center gap-2">
                      <span
                        className="w-2.5 h-2.5 rounded-full shrink-0"
                        style={{ backgroundColor: clusterColors[prof.klaster] }}
                      />
                      <span>{prof.nama_lengkap}</span>
                    </td>
                    <td className="py-3 px-4 font-semibold">
                      {prof.jumlah} unit ({prof.persen}%)
                    </td>
                    <td className="py-3 px-4 font-bold text-blue-700 dark:text-blue-400">
                      Rp {Math.round(prof.median_harga).toLocaleString('id-ID')}
                    </td>
                    <td className="py-3 px-4">
                      Rp {Math.round(prof.rata_harga).toLocaleString('id-ID')}
                    </td>
                    <td className="py-3 px-4">
                      {prof.rata_tahun.toFixed(1)} (median {prof.median_tahun})
                    </td>
                    <td className="py-3 px-4">{prof.rata_km.toFixed(1)} rb km</td>
                    <td className="py-3 px-4">{prof.rata_fitur.toFixed(2)} / 11</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* 3 Real Medoids + 3x3 Cross-Agreement Matrix */}
          {kmed?.medoids && kmed.medoids.length > 0 && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 pt-2">
              <div className="lg:col-span-7 space-y-3">
                <h3 className="font-display text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
                  <Car aria-hidden="true" className="w-4 h-4 text-teal-600 dark:text-teal-400" />
                  <span>Unit Mobil Medoid Riil Terpilih (K-Medoids FasterPAM)</span>
                </h3>
                <div className="space-y-2.5">
                  {kmed.medoids.map((m) => (
                    <div
                      key={m.car_id}
                      className="rounded-xl border border-slate-200 dark:border-[#2A2A38] bg-slate-50/70 dark:bg-[#14141E] p-3.5 flex flex-wrap items-center justify-between gap-3"
                    >
                      <div>
                        <div className="flex items-center gap-2">
                          <span
                            className="rounded px-2 py-0.5 text-[10px] font-bold text-white"
                            style={{ backgroundColor: m.warna_hex }}
                          >
                            {m.nama_pendek}
                          </span>
                          <span className="font-bold text-xs text-slate-900 dark:text-white">
                            #{m.car_id} {m.merek} {m.nama_mobil}
                          </span>
                        </div>
                        <p className="text-xs text-slate-600 dark:text-slate-300 mt-1">
                          Tahun {m.tahun} · {m.jarak_tempuh_ribu_km.toFixed(1)} rb km · Rp{' '}
                          {m.harga_rp.toLocaleString('id-ID')} · {m.total_fitur} fitur
                        </p>
                      </div>
                      <Link
                        to={`/mobil/${m.car_id}?from=admin-bi`}
                        className="inline-flex items-center gap-1 text-xs font-bold text-blue-600 dark:text-blue-400 hover:underline"
                      >
                        <span>Detail Unit</span>
                        <ExternalLink aria-hidden="true" className="w-3.5 h-3.5" />
                      </Link>
                    </div>
                  ))}
                </div>
              </div>

              {kmed.confusion_matrix && (
                <div className="lg:col-span-5 space-y-3">
                  <h3 className="font-display text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
                    <GitCompare aria-hidden="true" className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
                    <span>Matriks Silang K-Means vs K-Medoids (K = 3)</span>
                  </h3>
                  <div className="rounded-xl border border-slate-200 dark:border-[#2A2A38] overflow-hidden">
                    <table className="w-full text-center text-xs">
                      <thead>
                        <tr className="bg-slate-50 dark:bg-[#14141E] border-b border-slate-200 dark:border-[#2A2A38] text-slate-600 dark:text-slate-300 font-bold">
                          <th className="py-2.5 px-2 text-left">KM \ KMed</th>
                          <th className="py-2.5 px-2">Premium</th>
                          <th className="py-2.5 px-2">Keluarga</th>
                          <th className="py-2.5 px-2">Ekonomis</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-[#2A2A38]">
                        {['Premium', 'Keluarga', 'Ekonomis'].map((rowLabel, rIdx) => (
                          <tr key={rowLabel}>
                            <td className="py-2.5 px-2 text-left font-bold text-slate-800 dark:text-slate-200 bg-slate-50/50 dark:bg-[#14141E]">
                              {rowLabel}
                            </td>
                            {kmed.confusion_matrix[rIdx].map((val, cIdx) => (
                              <td
                                key={cIdx}
                                className={`py-2.5 px-2 font-mono ${
                                  rIdx === cIdx
                                    ? 'font-extrabold text-emerald-700 dark:text-emerald-400 bg-emerald-500/10'
                                    : 'text-slate-500 dark:text-slate-400'
                                }`}
                              >
                                {val}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                    Diagonal hijau menunjukkan <strong>568 dari 609 mobil (93,27%)</strong> diklasifikasikan ke segmen yang persis sama oleh kedua algoritma, dengan hanya 41 unit berada di zona transisi antar-segmen.
                  </p>
                </div>
              )}
            </div>
          )}
        </motion.section>

        {/* Section 5: Dual-Model Business Intelligence Implementation */}
        <motion.section
          initial={{ opacity: 0, y: 18 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: '-40px' }}
          transition={{ duration: 0.35 }}
          className="bg-[#0B192C] rounded-3xl p-7 sm:p-8 text-white shadow-lg border border-white/10"
        >
          <div className="flex items-center gap-2 mb-3">
            <ShieldCheck aria-hidden="true" className="w-5 h-5 text-blue-400" />
            <h2 className="font-display text-xl font-bold text-white">
              5. Integrasi Nyata K-Means + K-Medoids di Seluruh Platform CekGarasi
            </h2>
          </div>
          <p className="text-xs sm:text-sm text-slate-300 mb-6 leading-relaxed">
            Kedua model bekerja saling melengkapi di seluruh halaman pembeli dan portal dealer:
          </p>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            <div className="bg-slate-800/70 rounded-2xl p-5 border border-slate-700/70">
              <span className="text-xs font-bold text-blue-400 block mb-1">Detail Unit Pembeli</span>
              <h3 className="font-bold text-sm text-white mb-2">Validasi Konsensus &amp; Unit Acuan</h3>
              <p className="text-xs text-slate-300 leading-relaxed">
                Setiap halaman detail mobil menampilkan posisi harga kuartil K-Means sekaligus status konsensus K-Medoids dan tautan langsung ke mobil Medoid acuan segmennya.
              </p>
            </div>

            <div className="bg-slate-800/70 rounded-2xl p-5 border border-slate-700/70">
              <span className="text-xs font-bold text-teal-400 block mb-1">Panduan Harga Pasar</span>
              <h3 className="font-bold text-sm text-white mb-2">Prototipe Mobil Nyata Tiap Kelas</h3>
              <p className="text-xs text-slate-300 leading-relaxed">
                Pembeli tidak hanya melihat angka rata-rata abstrak, tetapi dapat memeriksa contoh mobil nyata (Medoid) yang paling mewakili standar kelas Premium, Keluarga Muda, dan Ekonomis.
              </p>
            </div>

            <div className="bg-slate-800/70 rounded-2xl p-5 border border-slate-700/70">
              <span className="text-xs font-bold text-emerald-400 block mb-1">Simulator &amp; Inventori Dealer</span>
              <h3 className="font-bold text-sm text-white mb-2">Prediksi Segmen Ganda Real-Time</h3>
              <p className="text-xs text-slate-300 leading-relaxed">
                Saat admin menguji atau menginput unit baru, sistem mengevaluasi jarak ke centroid K-Means sekaligus jarak ke medoid FasterPAM untuk mendeteksi unit di batas segmen.
              </p>
            </div>
          </div>

          <div className="mt-7 pt-5 border-t border-slate-800 flex flex-wrap items-center justify-between gap-4">
            <span className="text-xs text-slate-300">
              Jelajahi penerapan kedua model langsung pada katalog pembeli:
            </span>
            <div className="flex flex-wrap items-center gap-3">
              <Link
                to="/cari"
                className="min-h-[40px] px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold text-xs inline-flex items-center gap-1.5 transition-colors"
              >
                <span>Buka Katalog 609 Mobil</span>
                <ArrowRight aria-hidden="true" className="w-3.5 h-3.5" />
              </Link>
              <Link
                to="/bandingkan"
                className="min-h-[40px] px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 font-bold text-xs border border-slate-700 inline-flex items-center transition-colors"
              >
                <span>Panduan Segmen &amp; Medoid</span>
              </Link>
            </div>
          </div>
        </motion.section>
      </div>
    </div>
  );
}
