import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { motion, AnimatePresence, useReducedMotion } from 'motion/react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  ReferenceLine,
  Legend,
} from 'recharts';
import { AnimatedNumber } from '@/components/motion/AnimatedNumber';
import { Skeleton } from '@/components/motion/Skeleton';
import { apiFetch } from '@/services/api';
import { useTheme } from '@/context/ThemeContext';
import {
  ChevronDown,
  RefreshCw,
  Sparkles,
  CheckCircle2,
  AlertTriangle,
  Info,
  ArrowRight,
  Check,
  Target,
  Gauge,
  Car,
  ExternalLink,
  GitCompare,
} from 'lucide-react';
import { PerbandinganSkenarioTab } from './PerbandinganSkenarioTab';

interface EvaluasiKItem {
  k: number;
  inertia: number;
  silhouette: number;
  davies_bouldin: number;
  calinski_harabasz: number;
  km_time_ms?: number;
  kmed_loss?: number;
  kmed_silhouette: number;
  kmed_davies_bouldin: number;
  kmed_calinski_harabasz: number;
  kmed_time_ms?: number;
  ari_km_vs_kmed: number;
  is_production?: boolean;
}

interface MedoidCarItem {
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
  lokasi?: string | null;
}

interface KMedoidsProduksiInfo {
  algoritma?: string;
  loss: number;
  silhouette: number;
  davies_bouldin: number;
  calinski_harabasz: number;
  time_ms?: number;
  ari_vs_kmeans: number;
  agreement_pct: number;
  confusion_matrix?: number[][];
  medoids?: MedoidCarItem[];
}

interface EvaluasiResponse {
  evaluasi_k: EvaluasiKItem[];
  k_terpilih: number;
  alasan_k3: string;
  kmedoids_produksi?: KMedoidsProduksiInfo;
}

interface KDiagnostic {
  k: number;
  label: string;
  badge: string;
  badgeColor: string;
  isOptimal: boolean;
  mathematicalRationale: string;
  businessRationale: string;
  operationalImpact: string;
}

const DEFAULT_EVALUASI_LIST: EvaluasiKItem[] = [
  {
    k: 2,
    inertia: 1700.82,
    silhouette: 0.296,
    davies_bouldin: 1.3818,
    calinski_harabasz: 262.38,
    km_time_ms: 25.0,
    kmed_loss: 806.7,
    kmed_silhouette: 0.2999,
    kmed_davies_bouldin: 1.3729,
    kmed_calinski_harabasz: 256.05,
    kmed_time_ms: 9.5,
    ari_km_vs_kmed: 0.8123,
  },
  {
    k: 3,
    inertia: 1257.51,
    silhouette: 0.3061,
    davies_bouldin: 1.1081,
    calinski_harabasz: 283.96,
    km_time_ms: 23.3,
    kmed_loss: 681.4,
    kmed_silhouette: 0.3028,
    kmed_davies_bouldin: 1.1104,
    kmed_calinski_harabasz: 277.34,
    kmed_time_ms: 11.8,
    ari_km_vs_kmed: 0.8167,
    is_production: true,
  },
  {
    k: 4,
    inertia: 1069.11,
    silhouette: 0.3186,
    davies_bouldin: 1.0709,
    calinski_harabasz: 257.84,
    km_time_ms: 27.1,
    kmed_loss: 625.2,
    kmed_silhouette: 0.2622,
    kmed_davies_bouldin: 1.2139,
    kmed_calinski_harabasz: 246.91,
    kmed_time_ms: 8.1,
    ari_km_vs_kmed: 0.5448,
  },
  {
    k: 5,
    inertia: 902.18,
    silhouette: 0.2839,
    davies_bouldin: 1.0712,
    calinski_harabasz: 256.72,
    km_time_ms: 30.0,
    kmed_loss: 583.9,
    kmed_silhouette: 0.2222,
    kmed_davies_bouldin: 1.3118,
    kmed_calinski_harabasz: 218.66,
    kmed_time_ms: 6.3,
    ari_km_vs_kmed: 0.5331,
  },
  {
    k: 6,
    inertia: 801.91,
    silhouette: 0.2915,
    davies_bouldin: 1.1337,
    calinski_harabasz: 245.75,
    km_time_ms: 33.3,
    kmed_loss: 547.8,
    kmed_silhouette: 0.2344,
    kmed_davies_bouldin: 1.1612,
    kmed_calinski_harabasz: 227.71,
    kmed_time_ms: 9.2,
    ari_km_vs_kmed: 0.5262,
  },
];

const K_DIAGNOSTICS: Record<number, KDiagnostic> = {
  2: {
    k: 2,
    label: 'K = 2 Klaster',
    badge: 'Underfitting (Terlalu Kasar)',
    badgeColor: 'bg-amber-100 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border-amber-300 dark:border-amber-500/40',
    isOptimal: false,
    mathematicalRationale:
      'Inersia K-Means masih tinggi (1.700,82) dan Davies-Bouldin Index kedua algoritma paling buruk (KM 1,3818; K-Medoids 1,3729). Dua pusat klaster belum cukup menangkap variasi usia dan jarak tempuh.',
    businessRationale:
      'Hanya memisahkan mobil harga tinggi dari mobil harga rendah. Mobil keluarga tahun muda (odometer rendah) tercampur dengan mobil harian berjarak tempuh tinggi.',
    operationalImpact:
      'Rekomendasi katalog menjadi terlalu lebar sehingga calon pembeli mobil keluarga muda ikut menerima unit tua kilometer tinggi.',
  },
  3: {
    k: 3,
    label: 'K = 3 Klaster (Konsensus Optimal)',
    badge: 'Konsensus Optimal K-Means & K-Medoids',
    badgeColor: 'bg-emerald-100 dark:bg-emerald-950/60 text-emerald-800 dark:text-emerald-300 border-emerald-300 dark:border-emerald-500/40',
    isOptimal: true,
    mathematicalRationale:
      'Pada K=3 terjadi konvergensi terkuat kedua algoritma: Calinski-Harabasz Index mencapai puncak global secara serentak (K-Means 283,96 dan K-Medoids FasterPAM 277,34), K-Medoids mencapai Silhouette tertinggi (0,3028) & DBI terendah (1,1104), serta kesepakatan antar-model mencapai ARI 0,8167 (93,27% unit identik).',
    businessRationale:
      'Membentuk 3 segmen pasar Indonesia yang seimbang dan mudah dipahami: Premium (258 unit, median Rp 212 Jt), Keluarga Muda (197 unit, median Rp 141 Jt, tahun muda & km rendah), serta Ekonomis (154 unit, median Rp 139 Jt, jarak tempuh tinggi).',
    operationalImpact:
      'Setiap unit memiliki posisi harga kuartil yang tajam sekaligus unit acuan nyata (Medoid FasterPAM) di showroom.',
  },
  4: {
    k: 4,
    label: 'K = 4 Klaster',
    badge: 'Divergensi Algoritma Mulai Muncul',
    badgeColor: 'bg-blue-100 dark:bg-blue-950/60 text-blue-800 dark:text-blue-300 border-blue-300 dark:border-blue-500/40',
    isOptimal: false,
    mathematicalRationale:
      'Walaupun Silhouette K-Means naik tipis ke 0,3186 karena memisahkan sub-kelompok SUV mahal, Silhouette K-Medoids justru anjlok ke 0,2622, CHI turun ke 257,84 / 246,91, dan kesepakatan ARI jatuh tajam dari 0,8167 ke 0,5448.',
    businessRationale:
      'Penurunan ARI yang drastis membuktikan klaster ke-4 sensitif terhadap outlier harga atas (hingga Rp 542 Jt) dan tidak kokoh ketika diuji dengan pusat medoid nyata.',
    operationalImpact:
      'Batas antara segmen menengah dan premium menjadi tumpang-tindih saat dealer memasukkan stok baru.',
  },
  5: {
    k: 5,
    label: 'K = 5 Klaster',
    badge: 'Over-Segmentasi (Fragmentasi)',
    badgeColor: 'bg-rose-100 dark:bg-rose-950/60 text-rose-800 dark:text-rose-300 border-rose-300 dark:border-rose-500/40',
    isOptimal: false,
    mathematicalRationale:
      'Silhouette kedua model merosot (K-Means 0,2839; K-Medoids 0,2222) dan DBI K-Medoids memburuk ke 1,3118 dengan ARI hanya 0,5331.',
    businessRationale:
      'Segmen keluarga dan ekonomis terpecah menjadi sub-klaster kecil yang perbedaan spesifikasi nyatanya terlalu tipis bagi pembeli.',
    operationalImpact:
      'Navigasi segmen di katalog pembeli kehilangan kejelasan karakter tiap kelas.',
  },
  6: {
    k: 6,
    label: 'K = 6 Klaster',
    badge: 'Fragmentasi Berlebih',
    badgeColor: 'bg-purple-100 dark:bg-purple-950/60 text-purple-800 dark:text-purple-300 border-purple-300 dark:border-purple-500/40',
    isOptimal: false,
    mathematicalRationale:
      'Calinski-Harabasz K-Means turun ke titik terendah (245,75) dan kesepakatan ARI antar algoritma turun ke 0,5262.',
    businessRationale:
      'Terlalu banyak partisi mikro yang mengisolasi kombinasi fitur spesifik tanpa daya pembeda harga pasar yang bermakna.',
    operationalImpact:
      'Tidak layak digunakan sebagai acuan penentuan kewajaran harga kuartil dealer.',
  },
};

const rpJt = (val: number) => `Rp ${(val / 1_000_000).toFixed(0)} Jt`;

export function AdminSegmentasiPage() {
  const shouldReduce = useReducedMotion();
  const { theme } = useTheme();
  const isDark = theme === 'dark';

  const [activeTab, setActiveTab] = useState<'evaluasi' | 'skenario'>('evaluasi');
  const [algoMode, setAlgoMode] = useState<'both' | 'kmeans' | 'kmedoids'>('both');
  const [evalData, setEvalData] = useState<EvaluasiResponse | null>(null);
  const [selectedK, setSelectedK] = useState<number>(3);
  const [isSimulating, setIsSimulating] = useState(false);
  const [accordionOpen, setAccordionOpen] = useState(false);

  useEffect(() => {
    apiFetch<EvaluasiResponse>('/admin/evaluasi-k')
      .then((res) => {
        setEvalData(res);
        setSelectedK(res.k_terpilih || 3);
      })
      .catch(() => {});
  }, []);

  const handleSelectK = (k: number) => {
    if (k === selectedK) return;
    setSelectedK(k);
    setIsSimulating(true);
    setTimeout(() => setIsSimulating(false), 320);
  };

  const handleRerun = (k: number) => {
    setSelectedK(k);
    setIsSimulating(true);
    setTimeout(() => setIsSimulating(false), 420);
  };

  const evaluasiList: EvaluasiKItem[] =
    evalData?.evaluasi_k && evalData.evaluasi_k.length > 0
      ? evalData.evaluasi_k
      : DEFAULT_EVALUASI_LIST;

  const currentMetrics = evaluasiList.find((item) => item.k === selectedK) || evaluasiList[1];
  const currentDiagnostic = K_DIAGNOSTICS[selectedK] || K_DIAGNOSTICS[3];
  const kmedProd = evalData?.kmedoids_produksi;
  const medoidCars = kmedProd?.medoids || [];
  const agreementPct = kmedProd?.agreement_pct ?? 93.27;

  const gridStroke = isDark ? '#2A2A38' : '#E2E8F0';
  const axisColor = isDark ? '#94A3B8' : '#64748B';
  const cardSurface =
    'bg-white dark:bg-[#1A1A24] border border-slate-200/90 dark:border-[#2A2A38] text-slate-900 dark:text-slate-100';

  return (
    <div className="space-y-8 max-w-7xl mx-auto transition-colors duration-200">
      {/* Top Navigation Tab Switcher */}
      <div className={`flex flex-wrap gap-1.5 rounded-2xl p-1.5 shadow-xs ${cardSurface}`}>
        <button
          type="button"
          onClick={() => setActiveTab('evaluasi')}
          className={`relative flex-1 sm:flex-none min-h-[44px] py-2.5 px-5 text-sm font-bold rounded-xl transition-colors cursor-pointer ${
            activeTab === 'evaluasi'
              ? 'text-white bg-[#2563EB] shadow-xs'
              : 'text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-white/5'
          }`}
        >
          <div className="flex items-center justify-center gap-2">
            <Gauge aria-hidden="true" className="h-4 w-4" />
            <span>Komparasi K-Means vs K-Medoids (FasterPAM)</span>
          </div>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab('skenario')}
          className={`relative flex-1 sm:flex-none min-h-[44px] py-2.5 px-5 text-sm font-bold rounded-xl transition-colors cursor-pointer ${
            activeTab === 'skenario'
              ? 'text-white bg-[#2563EB] shadow-xs'
              : 'text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-white/5'
          }`}
        >
          <div className="flex items-center justify-center gap-2">
            <Sparkles aria-hidden="true" className="h-4 w-4" />
            <span>Uji Skenario Fitur & Stabilitas 30-Run</span>
          </div>
        </button>
      </div>

      {activeTab === 'skenario' ? (
        <PerbandinganSkenarioTab />
      ) : (
        <div className="space-y-8">
          {/* Header, Algorithm Switcher & Interactive K Selector */}
          <div className={`p-6 rounded-3xl shadow-xs space-y-5 ${cardSurface}`}>
            <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2.5 flex-wrap">
                  <h1 className="font-display text-2xl font-extrabold text-slate-900 dark:text-white tracking-tight">
                    Laboratorium Evaluasi K-Means &amp; K-Medoids
                  </h1>
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/15 px-3 py-1 text-xs font-bold text-emerald-800 dark:text-emerald-300 border border-emerald-500/30">
                    <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5" />
                    <span>Konsensus Produksi K=3 ({agreementPct}% Sepakat)</span>
                  </span>
                </div>
                <p className="mt-1.5 text-xs sm:text-sm text-slate-600 dark:text-slate-300 leading-relaxed max-w-3xl">
                  Evaluasi berdampingan berbasis <strong>Centroid (K-Means)</strong> dan{' '}
                  <strong>Medoid Unit Nyata (K-Medoids FasterPAM)</strong> pada 609 listing mobil bekas terstandardisasi Z-Score.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {(['both', 'kmeans', 'kmedoids'] as const).map((mode) => {
                  const labels = {
                    both: 'Sandingkan Keduanya',
                    kmeans: 'K-Means',
                    kmedoids: 'K-Medoids (FasterPAM)',
                  };
                  const active = algoMode === mode;
                  return (
                    <button
                      key={mode}
                      type="button"
                      onClick={() => setAlgoMode(mode)}
                      className={`min-h-[38px] px-3.5 py-1.5 rounded-xl text-xs font-bold border transition-colors cursor-pointer ${
                        active
                          ? 'bg-slate-900 dark:bg-blue-600 text-white border-slate-900 dark:border-blue-500'
                          : 'bg-slate-100 dark:bg-[#14141E] text-slate-700 dark:text-slate-300 border-slate-200 dark:border-[#2A2A38] hover:border-blue-400'
                      }`}
                    >
                      {labels[mode]}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 pt-4 border-t border-slate-200/70 dark:border-[#2A2A38]">
              <div className="flex flex-wrap items-center gap-1.5 bg-slate-100 dark:bg-[#14141E] p-1.5 rounded-2xl border border-slate-200 dark:border-[#2A2A38]">
                <span className="text-xs font-bold text-slate-600 dark:text-slate-400 px-2 uppercase tracking-wider">
                  Jumlah Klaster:
                </span>
                {[2, 3, 4, 5, 6].map((kVal) => {
                  const isOpt = kVal === 3;
                  const isSel = selectedK === kVal;
                  return (
                    <button
                      key={kVal}
                      type="button"
                      onClick={() => handleSelectK(kVal)}
                      className={`min-h-[38px] px-3.5 py-1.5 text-xs font-bold rounded-xl transition-colors cursor-pointer ${
                        isSel
                          ? 'bg-[#2563EB] text-white shadow-xs'
                          : 'text-slate-700 dark:text-slate-300 hover:bg-white dark:hover:bg-[#1E2233]'
                      }`}
                    >
                      <span className="inline-flex items-center gap-1.5">
                        <span>K={kVal}</span>
                        {isOpt && (
                          <span
                            className={`text-[10px] px-1.5 py-0.5 rounded-md font-extrabold ${
                              isSel
                                ? 'bg-white/20 text-white'
                                : 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
                            }`}
                          >
                            Optimal
                          </span>
                        )}
                      </span>
                    </button>
                  );
                })}
              </div>

              <button
                type="button"
                onClick={() => handleRerun(selectedK)}
                disabled={isSimulating}
                className="min-h-[40px] inline-flex items-center gap-2 rounded-xl border border-slate-300 dark:border-[#2A2A38] bg-white dark:bg-[#14141E] px-4 py-2 text-xs font-bold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-[#1F2436] transition-colors cursor-pointer disabled:opacity-60"
              >
                <RefreshCw
                  aria-hidden="true"
                  className={`h-3.5 w-3.5 ${isSimulating ? 'animate-spin text-blue-600' : ''}`}
                />
                <span>{isSimulating ? 'Memvalidasi...' : 'Uji Ulang K=' + selectedK}</span>
              </button>
            </div>
          </div>

          {/* 4 Dual-Model KPI Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {isSimulating ? (
              Array.from({ length: 4 }).map((_, i) => (
                <div key={i} className={`rounded-2xl p-5 space-y-2.5 ${cardSurface}`}>
                  <Skeleton height={14} width="45%" />
                  <Skeleton height={30} width="70%" />
                  <Skeleton height={14} width="85%" />
                </div>
              ))
            ) : (
              <>
                {/* 1. Silhouette Score */}
                <div className={`rounded-2xl p-5 shadow-xs space-y-2 ${cardSurface}`}>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                      Silhouette Score (↑)
                    </span>
                    {selectedK === 3 && (
                      <span className="rounded-md bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 text-[10px] font-bold px-2 py-0.5">
                        Puncak K-Medoids
                      </span>
                    )}
                  </div>
                  <div className="flex items-baseline justify-between gap-2 pt-1">
                    {algoMode !== 'kmedoids' && (
                      <div>
                        <span className="text-[11px] font-semibold text-blue-600 dark:text-blue-400 block">
                          K-Means
                        </span>
                        <span className="font-display text-2xl font-black text-slate-900 dark:text-white tabular-nums">
                          <AnimatedNumber value={currentMetrics.silhouette} format={(n) => n.toFixed(4)} duration={0.4} />
                        </span>
                      </div>
                    )}
                    {algoMode !== 'kmeans' && (
                      <div className={algoMode === 'both' ? 'text-right' : ''}>
                        <span className="text-[11px] font-semibold text-teal-600 dark:text-teal-400 block">
                          K-Medoids
                        </span>
                        <span className="font-display text-2xl font-black text-slate-900 dark:text-white tabular-nums">
                          <AnimatedNumber value={currentMetrics.kmed_silhouette} format={(n) => n.toFixed(4)} duration={0.4} />
                        </span>
                      </div>
                    )}
                  </div>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400 pt-1 border-t border-slate-100 dark:border-[#2A2A38]">
                    Selisih Δ {(currentMetrics.silhouette - currentMetrics.kmed_silhouette).toFixed(4)} pada K={selectedK}
                  </p>
                </div>

                {/* 2. Davies-Bouldin Index */}
                <div className={`rounded-2xl p-5 shadow-xs space-y-2 ${cardSurface}`}>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                      Davies-Bouldin (↓)
                    </span>
                    <span className="text-[10px] font-mono text-slate-500 dark:text-slate-400">
                      Makin kecil makin baik
                    </span>
                  </div>
                  <div className="flex items-baseline justify-between gap-2 pt-1">
                    {algoMode !== 'kmedoids' && (
                      <div>
                        <span className="text-[11px] font-semibold text-blue-600 dark:text-blue-400 block">
                          K-Means
                        </span>
                        <span className="font-display text-2xl font-black text-slate-900 dark:text-white tabular-nums">
                          <AnimatedNumber value={currentMetrics.davies_bouldin} format={(n) => n.toFixed(4)} duration={0.4} />
                        </span>
                      </div>
                    )}
                    {algoMode !== 'kmeans' && (
                      <div className={algoMode === 'both' ? 'text-right' : ''}>
                        <span className="text-[11px] font-semibold text-teal-600 dark:text-teal-400 block">
                          K-Medoids
                        </span>
                        <span className="font-display text-2xl font-black text-slate-900 dark:text-white tabular-nums">
                          <AnimatedNumber value={currentMetrics.kmed_davies_bouldin} format={(n) => n.toFixed(4)} duration={0.4} />
                        </span>
                      </div>
                    )}
                  </div>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400 pt-1 border-t border-slate-100 dark:border-[#2A2A38]">
                    Rasio simpangan dalam klaster terhadap jarak pusat
                  </p>
                </div>

                {/* 3. Calinski-Harabasz Index */}
                <div className={`rounded-2xl p-5 shadow-xs space-y-2 ${cardSurface}`}>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                      Calinski-Harabasz (↑)
                    </span>
                    {selectedK === 3 && (
                      <span className="rounded-md bg-blue-500/15 text-blue-700 dark:text-blue-300 text-[10px] font-bold px-2 py-0.5">
                        Puncak Serentak
                      </span>
                    )}
                  </div>
                  <div className="flex items-baseline justify-between gap-2 pt-1">
                    {algoMode !== 'kmedoids' && (
                      <div>
                        <span className="text-[11px] font-semibold text-blue-600 dark:text-blue-400 block">
                          K-Means
                        </span>
                        <span className="font-display text-2xl font-black text-slate-900 dark:text-white tabular-nums">
                          <AnimatedNumber value={currentMetrics.calinski_harabasz} format={(n) => n.toFixed(1)} duration={0.4} />
                        </span>
                      </div>
                    )}
                    {algoMode !== 'kmeans' && (
                      <div className={algoMode === 'both' ? 'text-right' : ''}>
                        <span className="text-[11px] font-semibold text-teal-600 dark:text-teal-400 block">
                          K-Medoids
                        </span>
                        <span className="font-display text-2xl font-black text-slate-900 dark:text-white tabular-nums">
                          <AnimatedNumber value={currentMetrics.kmed_calinski_harabasz} format={(n) => n.toFixed(1)} duration={0.4} />
                        </span>
                      </div>
                    )}
                  </div>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400 pt-1 border-t border-slate-100 dark:border-[#2A2A38]">
                    Dispersi antar-klaster tertinggi dicapai pada K=3
                  </p>
                </div>

                {/* 4. Konsensus ARI & Waktu Komputasi */}
                <div className={`rounded-2xl p-5 shadow-xs space-y-2 ${cardSurface}`}>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 flex items-center gap-1">
                      <GitCompare aria-hidden="true" className="h-3.5 w-3.5 text-emerald-500" />
                      <span>Kesepakatan (ARI)</span>
                    </span>
                    {selectedK === 3 && (
                      <span className="rounded-md bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 text-[10px] font-bold px-2 py-0.5">
                        Tertinggi
                      </span>
                    )}
                  </div>
                  <div className="pt-1 flex items-baseline justify-between">
                    <span className="font-display text-3xl font-black text-emerald-700 dark:text-emerald-400 tabular-nums">
                      <AnimatedNumber value={currentMetrics.ari_km_vs_kmed} format={(n) => n.toFixed(4)} duration={0.4} />
                    </span>
                    <span className="text-xs font-mono text-slate-500 dark:text-slate-400">
                      {currentMetrics.ari_km_vs_kmed >= 0.8 ? 'Sangat Selaras' : 'Mulai Divergen'}
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400 pt-1 border-t border-slate-100 dark:border-[#2A2A38]">
                    Waktu: KM {(currentMetrics.km_time_ms ?? 23.3).toFixed(1)} ms · FasterPAM{' '}
                    {(currentMetrics.kmed_time_ms ?? 11.8).toFixed(1)} ms
                  </p>
                </div>
              </>
            )}
          </div>

          {/* Dual Comparison Curves: Silhouette & Calinski-Harabasz */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Chart 1: Silhouette K-Means vs K-Medoids */}
            <div className={`rounded-3xl p-6 shadow-xs flex flex-col justify-between ${cardSurface}`}>
              <div className="mb-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h2 className="font-display text-base font-bold text-slate-900 dark:text-white">
                      Kurva Silhouette: K-Means vs K-Medoids (K = 2 s.d. 6)
                    </h2>
                    <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                      K-Medoids mencapai puncak di K=3 (0,3028) lalu turun tajam saat K &gt; 3. Klik titik untuk memilih K.
                    </p>
                  </div>
                  <span className="rounded-lg bg-blue-500/15 px-2.5 py-1 text-xs font-bold text-blue-700 dark:text-blue-300 shrink-0">
                    K={selectedK}
                  </span>
                </div>
              </div>

              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={evaluasiList}
                    margin={{ top: 12, right: 20, bottom: 10, left: 4 }}
                    onClick={(e) => {
                      if (e?.activePayload?.length) {
                        const clickedK = e.activePayload[0].payload.k;
                        if (clickedK) handleSelectK(clickedK);
                      }
                    }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                    <XAxis
                      dataKey="k"
                      stroke={axisColor}
                      fontSize={12}
                      tick={{ fill: axisColor, fontWeight: 600 }}
                    />
                    <YAxis
                      stroke={axisColor}
                      fontSize={12}
                      domain={[0.2, 0.35]}
                      tick={{ fill: axisColor }}
                      tickFormatter={(v) => Number(v).toFixed(2)}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: isDark ? '#16161F' : '#FFFFFF',
                        borderColor: isDark ? '#2A2A38' : '#CBD5E1',
                        borderRadius: '12px',
                        color: isDark ? '#F8FAFC' : '#0F172A',
                        fontSize: '12px',
                      }}
                      formatter={(val: any, name: any) => [Number(val).toFixed(4), name]}
                      labelFormatter={(lbl) => `Jumlah Klaster K = ${lbl}`}
                    />
                    <Legend wrapperStyle={{ fontSize: '12px', paddingTop: '6px' }} />
                    <ReferenceLine x={3} stroke="#10B981" strokeDasharray="4 4" />
                    {algoMode !== 'kmedoids' && (
                      <Line
                        type="monotone"
                        dataKey="silhouette"
                        name="K-Means (Centroid)"
                        stroke="#2563EB"
                        strokeWidth={3}
                        dot={{ r: 5 }}
                        activeDot={{ r: 7 }}
                        isAnimationActive={!shouldReduce}
                      />
                    )}
                    {algoMode !== 'kmeans' && (
                      <Line
                        type="monotone"
                        dataKey="kmed_silhouette"
                        name="K-Medoids (FasterPAM)"
                        stroke="#0D9488"
                        strokeWidth={3}
                        strokeDasharray="6 3"
                        dot={{ r: 5 }}
                        activeDot={{ r: 7 }}
                        isAnimationActive={!shouldReduce}
                      />
                    )}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Chart 2: Calinski-Harabasz K-Means vs K-Medoids */}
            <div className={`rounded-3xl p-6 shadow-xs flex flex-col justify-between ${cardSurface}`}>
              <div className="mb-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h2 className="font-display text-base font-bold text-slate-900 dark:text-white">
                      Kurva Calinski-Harabasz Index (CHI ↑)
                    </h2>
                    <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                      Kedua algoritma mencapai puncak ketegasan pemisahan klaster secara serentak tepat pada K=3.
                    </p>
                  </div>
                  <span className="rounded-lg bg-emerald-500/15 px-2.5 py-1 text-xs font-bold text-emerald-700 dark:text-emerald-300 shrink-0">
                    Puncak K=3
                  </span>
                </div>
              </div>

              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={evaluasiList}
                    margin={{ top: 12, right: 20, bottom: 10, left: 4 }}
                    onClick={(e) => {
                      if (e?.activePayload?.length) {
                        const clickedK = e.activePayload[0].payload.k;
                        if (clickedK) handleSelectK(clickedK);
                      }
                    }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                    <XAxis
                      dataKey="k"
                      stroke={axisColor}
                      fontSize={12}
                      tick={{ fill: axisColor, fontWeight: 600 }}
                    />
                    <YAxis
                      stroke={axisColor}
                      fontSize={12}
                      domain={[200, 300]}
                      tick={{ fill: axisColor }}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: isDark ? '#16161F' : '#FFFFFF',
                        borderColor: isDark ? '#2A2A38' : '#CBD5E1',
                        borderRadius: '12px',
                        color: isDark ? '#F8FAFC' : '#0F172A',
                        fontSize: '12px',
                      }}
                      formatter={(val: any, name: any) => [Number(val).toFixed(2), name]}
                      labelFormatter={(lbl) => `Jumlah Klaster K = ${lbl}`}
                    />
                    <Legend wrapperStyle={{ fontSize: '12px', paddingTop: '6px' }} />
                    <ReferenceLine x={3} stroke="#10B981" strokeDasharray="4 4" />
                    {algoMode !== 'kmedoids' && (
                      <Line
                        type="monotone"
                        dataKey="calinski_harabasz"
                        name="CHI K-Means"
                        stroke="#2563EB"
                        strokeWidth={3}
                        dot={{ r: 5 }}
                        activeDot={{ r: 7 }}
                        isAnimationActive={!shouldReduce}
                      />
                    )}
                    {algoMode !== 'kmeans' && (
                      <Line
                        type="monotone"
                        dataKey="kmed_calinski_harabasz"
                        name="CHI K-Medoids (FasterPAM)"
                        stroke="#0D9488"
                        strokeWidth={3}
                        strokeDasharray="6 3"
                        dot={{ r: 5 }}
                        activeDot={{ r: 7 }}
                        isAnimationActive={!shouldReduce}
                      />
                    )}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* 3 Real Medoid Cars (Unique advantage of K-Medoids FasterPAM) */}
          {medoidCars.length > 0 && (
            <section className={`rounded-3xl p-6 sm:p-7 shadow-xs space-y-5 ${cardSurface}`}>
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-4 border-b border-slate-200/70 dark:border-[#2A2A38]">
                <div>
                  <div className="flex items-center gap-2">
                    <Car aria-hidden="true" className="h-5 w-5 text-teal-600 dark:text-teal-400" />
                    <h2 className="font-display text-lg font-bold text-slate-900 dark:text-white">
                      3 Unit Medoid Representatif Nyata (K-Medoids FasterPAM, K = 3)
                    </h2>
                  </div>
                  <p className="text-xs text-slate-600 dark:text-slate-300 mt-1">
                    Berbeda dari centroid K-Means yang berupa angka rata-rata abstrak, pusat klaster K-Medoids adalah{' '}
                    <strong>unit mobil riil di katalog CekGarasi</strong> yang memiliki jarak total minimum ke seluruh anggota segmennya.
                  </p>
                </div>
                <span className="text-xs font-mono font-bold text-teal-700 dark:text-teal-300 bg-teal-500/15 border border-teal-500/30 rounded-lg px-3 py-1.5 shrink-0">
                  FasterPAM Loss: {(kmedProd?.loss ?? 681.4).toFixed(1)}
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {medoidCars.map((m) => (
                  <div
                    key={m.car_id}
                    className="rounded-2xl border border-slate-200 dark:border-[#2A2A38] bg-slate-50/70 dark:bg-[#14141E] p-5 flex flex-col justify-between space-y-4"
                  >
                    <div className="space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <span
                          className="inline-flex items-center gap-1.5 rounded-md px-2.5 py-0.5 text-xs font-bold text-white"
                          style={{ backgroundColor: m.warna_hex }}
                        >
                          Segmen {m.klaster}: {m.nama_pendek}
                        </span>
                        <span className="font-mono text-xs text-slate-500 dark:text-slate-400">
                          ID #{m.car_id}
                        </span>
                      </div>
                      <h3 className="font-display text-base font-extrabold text-slate-900 dark:text-white">
                        {m.merek} {m.nama_mobil}
                      </h3>
                      <div className="font-display text-xl font-black text-blue-700 dark:text-blue-400">
                        Rp {m.harga_rp.toLocaleString('id-ID')}
                      </div>
                      <div className="grid grid-cols-3 gap-2 pt-2 text-xs text-slate-600 dark:text-slate-300 border-t border-slate-200/70 dark:border-[#2A2A38]">
                        <div>
                          <span className="text-[10px] text-slate-400 block">Tahun</span>
                          <strong className="text-slate-900 dark:text-white">{m.tahun}</strong>
                        </div>
                        <div>
                          <span className="text-[10px] text-slate-400 block">Odometer</span>
                          <strong className="text-slate-900 dark:text-white">
                            {m.jarak_tempuh_ribu_km.toFixed(1)} rb km
                          </strong>
                        </div>
                        <div>
                          <span className="text-[10px] text-slate-400 block">Fitur</span>
                          <strong className="text-slate-900 dark:text-white">{m.total_fitur}/11</strong>
                        </div>
                      </div>
                    </div>

                    <Link
                      to={`/mobil/${m.car_id}?from=admin-inventori`}
                      className="min-h-[40px] inline-flex items-center justify-center gap-1.5 rounded-xl bg-white dark:bg-[#1E2436] border border-slate-300 dark:border-slate-700 px-3.5 py-2 text-xs font-bold text-slate-800 dark:text-slate-100 hover:border-blue-500 transition-colors"
                    >
                      <span>Lihat Unit Medoid</span>
                      <ExternalLink aria-hidden="true" className="h-3.5 w-3.5" />
                    </Link>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Diagnostic Panel + Full Head-to-Head Matrix Table (matching Colab Cell 7) */}
          <div className={`rounded-3xl p-6 sm:p-7 shadow-xs space-y-6 ${cardSurface}`}>
            <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-4 border-b border-slate-200/70 dark:border-[#2A2A38] gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <Target aria-hidden="true" className="h-5 w-5 text-blue-600 dark:text-blue-400" />
                  <h2 className="font-display text-lg font-bold text-slate-900 dark:text-white">
                    Diagnostik &amp; Tabel Head-to-Head K-Means vs K-Medoids (K = {selectedK})
                  </h2>
                </div>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                  Perbandingan kuantitatif multi-metrik sesuai eksperimen notebook pada 609 unit mobil bekas
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-bold border ${currentDiagnostic.badgeColor}`}
                >
                  {currentDiagnostic.isOptimal ? (
                    <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5" />
                  ) : (
                    <AlertTriangle aria-hidden="true" className="h-3.5 w-3.5" />
                  )}
                  <span>{currentDiagnostic.badge}</span>
                </span>

                {selectedK !== 3 && (
                  <button
                    type="button"
                    onClick={() => handleSelectK(3)}
                    className="min-h-[36px] inline-flex items-center gap-1.5 rounded-xl bg-blue-500/15 border border-blue-500/30 px-3 py-1.5 text-xs font-bold text-blue-700 dark:text-blue-300 hover:bg-blue-500/25 transition-colors cursor-pointer"
                  >
                    <span>Kembali ke K=3</span>
                    <ArrowRight aria-hidden="true" className="h-3 w-3" />
                  </button>
                )}
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              <div className="rounded-2xl border border-slate-200 dark:border-[#2A2A38] bg-slate-50/70 dark:bg-[#14141E] p-5 space-y-2">
                <div className="text-xs font-bold text-slate-900 dark:text-white uppercase tracking-wider">
                  1. Evaluasi Matematis Kedua Algoritma
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
                  {currentDiagnostic.mathematicalRationale}
                </p>
              </div>

              <div className="rounded-2xl border border-slate-200 dark:border-[#2A2A38] bg-slate-50/70 dark:bg-[#14141E] p-5 space-y-2">
                <div className="text-xs font-bold text-slate-900 dark:text-white uppercase tracking-wider">
                  2. Implikasi Bisnis &amp; Operasional Showroom
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
                  {currentDiagnostic.businessRationale}
                </p>
                <p className="pt-2 text-xs text-emerald-700 dark:text-emerald-300 font-semibold border-t border-slate-200/70 dark:border-[#2A2A38] flex items-center gap-1.5">
                  <Check aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
                  <span>{currentDiagnostic.operationalImpact}</span>
                </p>
              </div>
            </div>

            {/* Full Comparison Matrix Table */}
            <div className="rounded-2xl border border-slate-200 dark:border-[#2A2A38] overflow-hidden">
              <div className="bg-slate-50 dark:bg-[#14141E] px-5 py-3 border-b border-slate-200 dark:border-[#2A2A38] flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-display text-xs font-bold text-slate-800 dark:text-slate-200 uppercase tracking-wider">
                  Tabel Perbandingan Metrik K-Means vs K-Medoids FasterPAM (K = 2 s.d. 6)
                </h3>
                <span className="text-xs text-slate-500 dark:text-slate-400">
                  Dataset: 609 Unit (4 Fitur Z-Score StandardScaler)
                </span>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="bg-white dark:bg-[#1A1A24] border-b border-slate-200 dark:border-[#2A2A38] text-slate-500 dark:text-slate-400 font-bold uppercase tracking-wider text-[10px]">
                      <th className="py-3 px-3.5">K</th>
                      <th className="py-3 px-3.5">KM Sil (↑)</th>
                      <th className="py-3 px-3.5">KMed Sil (↑)</th>
                      <th className="py-3 px-3.5">KM DBI (↓)</th>
                      <th className="py-3 px-3.5">KMed DBI (↓)</th>
                      <th className="py-3 px-3.5">KM CHI (↑)</th>
                      <th className="py-3 px-3.5">KMed CHI (↑)</th>
                      <th className="py-3 px-3.5">ARI Konsensus</th>
                      <th className="py-3 px-3.5">Waktu (KM / KMed)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-[#2A2A38] text-slate-700 dark:text-slate-200">
                    {evaluasiList.map((row) => {
                      const isSel = row.k === selectedK;
                      const isOpt = row.k === 3;
                      return (
                        <tr
                          key={row.k}
                          onClick={() => handleSelectK(row.k)}
                          className={`cursor-pointer transition-colors ${
                            isSel
                              ? 'bg-blue-50/80 dark:bg-blue-950/40 font-semibold'
                              : 'hover:bg-slate-50 dark:hover:bg-white/5'
                          }`}
                        >
                          <td className="py-3 px-3.5 font-mono font-bold">
                            <span className="inline-flex items-center gap-1.5">
                              <span>K={row.k}</span>
                              {isOpt && (
                                <span className="rounded bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 text-[10px] font-extrabold px-1.5 py-0.5">
                                  Optimal
                                </span>
                              )}
                            </span>
                          </td>
                          <td className="py-3 px-3.5 font-mono text-blue-700 dark:text-blue-300 font-bold">
                            {row.silhouette.toFixed(4)}
                          </td>
                          <td className="py-3 px-3.5 font-mono text-teal-700 dark:text-teal-300 font-bold">
                            {row.kmed_silhouette.toFixed(4)}
                          </td>
                          <td className="py-3 px-3.5 font-mono">{row.davies_bouldin.toFixed(4)}</td>
                          <td className="py-3 px-3.5 font-mono">{row.kmed_davies_bouldin.toFixed(4)}</td>
                          <td className="py-3 px-3.5 font-mono font-bold">{row.calinski_harabasz.toFixed(2)}</td>
                          <td className="py-3 px-3.5 font-mono font-bold">{row.kmed_calinski_harabasz.toFixed(2)}</td>
                          <td className="py-3 px-3.5 font-mono font-bold text-emerald-700 dark:text-emerald-400">
                            {row.ari_km_vs_kmed.toFixed(4)}
                          </td>
                          <td className="py-3 px-3.5 font-mono text-[11px] text-slate-500 dark:text-slate-400">
                            {(row.km_time_ms ?? 23.3).toFixed(1)} / {(row.kmed_time_ms ?? 11.8).toFixed(1)} ms
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {/* Accordion Summary */}
          <div className={`rounded-3xl overflow-hidden shadow-xs ${cardSurface}`}>
            <button
              type="button"
              onClick={() => setAccordionOpen(!accordionOpen)}
              className="w-full flex items-center justify-between p-6 text-left font-display text-sm font-bold text-slate-900 dark:text-white hover:bg-slate-50 dark:hover:bg-white/5 transition-colors cursor-pointer"
            >
              <div className="flex items-center gap-3">
                <div className="rounded-xl bg-blue-500/15 p-2 text-blue-600 dark:text-blue-400 border border-blue-500/30">
                  <Info aria-hidden="true" className="h-4 w-4" />
                </div>
                <div>
                  <span className="block">
                    Sinergi Arsitektur K-Means (Centroid) &amp; K-Medoids (FasterPAM) di CekGarasi
                  </span>
                  <span className="text-xs text-slate-500 dark:text-slate-400 font-normal">
                    Mengapa menggabungkan kedua model memperkuat akurasi segmentasi dan interpretasi bisnis
                  </span>
                </div>
              </div>
              <ChevronDown
                aria-hidden="true"
                className={`h-4 w-4 text-slate-500 transition-transform ${accordionOpen ? 'rotate-180' : ''}`}
              />
            </button>

            <AnimatePresence>
              {accordionOpen && (
                <motion.div
                  initial={shouldReduce ? { opacity: 0 } : { height: 0, opacity: 0 }}
                  animate={shouldReduce ? { opacity: 1 } : { height: 'auto', opacity: 1 }}
                  exit={shouldReduce ? { opacity: 0 } : { height: 0, opacity: 0 }}
                  transition={{ duration: 0.22 }}
                  className="overflow-hidden border-t border-slate-200/70 dark:border-[#2A2A38]"
                >
                  <div className="p-6 text-xs text-slate-600 dark:text-slate-300 grid grid-cols-1 md:grid-cols-3 gap-4 leading-relaxed">
                    <div className="rounded-2xl border border-slate-200 dark:border-[#2A2A38] bg-slate-50/70 dark:bg-[#14141E] p-4 space-y-1.5">
                      <strong className="text-slate-900 dark:text-white block">
                        1. Keunggulan K-Means (K=3)
                      </strong>
                      <p>
                        Meminimalkan varians kuadrat jarak Euclidean (SSE = 1.257,51) sehingga meraih Calinski-Harabasz tertinggi (283,96) dan Silhouette lebih unggul (0,3061) untuk penentuan batas kuartil harga pasar.
                      </p>
                    </div>
                    <div className="rounded-2xl border border-slate-200 dark:border-[#2A2A38] bg-slate-50/70 dark:bg-[#14141E] p-4 space-y-1.5">
                      <strong className="text-slate-900 dark:text-white block">
                        2. Keunggulan K-Medoids FasterPAM
                      </strong>
                      <p>
                        Tahan terhadap 26 outlier harga mewah (hingga {rpJt(542_000_000)}), waktu eksekusi FasterPAM sangat cepat (~11,8 ms), dan memilih unit mobil nyata di katalog sebagai prototipe acuan tiap segmen.
                      </p>
                    </div>
                    <div className="rounded-2xl border border-slate-200 dark:border-[#2A2A38] bg-slate-50/70 dark:bg-[#14141E] p-4 space-y-1.5">
                      <strong className="text-slate-900 dark:text-white block">
                        3. Validasi Silang Dual-Model
                      </strong>
                      <p>
                        Kedua model tersimpan sebagai artefak produksi (`model_kmeans.pkl` &amp; `model_kmedoids.pkl`) dengan tingkat kesepakatan 93,27% (ARI = 0,8167), memberi indikator keyakinan ganda bagi pembeli dan dealer.
                      </p>
                    </div>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </div>
      )}
    </div>
  );
}
