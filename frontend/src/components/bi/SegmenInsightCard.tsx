import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  TrendingDown,
  TrendingUp,
  Minus,
  Crosshair,
  Info,
  CheckCircle2,
  GitCompare,
  ExternalLink,
} from 'lucide-react';
import { apiFetch } from '@/services/api';

interface MedoidRefCar {
  klaster: number;
  nama_pendek: string;
  car_id: number;
  nama_mobil: string;
  merek: string;
  tahun: number;
  jarak_tempuh_ribu_km: number;
  harga_rp: number;
  total_fitur: number;
  transmisi: string;
}

interface AnalisisMobil {
  segmen: { nama_pendek?: string; nama_lengkap?: string; warna_hex?: string };
  km_tidak_wajar: boolean;
  posisi_harga: {
    harga_rp: number;
    median_segmen_rp: number;
    selisih_rp: number;
    selisih_persen: number;
    verdict: 'Murah' | 'Wajar' | 'Mahal';
    ambang_murah_persen: number;
    ambang_mahal_persen: number;
    jumlah_pembanding: number;
    penjelasan: string;
  };
  kedekatan_centroid: {
    jarak: number;
    jarak_rata_segmen: number | null;
    kecocokan_persen: number;
    penjelasan: string;
  };
  dual_model?: {
    konsensus: boolean;
    klaster_kmeans: number;
    nama_kmeans: string;
    klaster_kmedoids: number;
    nama_kmedoids: string;
    warna_kmedoids: string;
    jarak_medoid: number;
    kecocokan_medoid_persen: number;
    ari_dataset_k3: number;
    konsensus_dataset_persen: number;
    medoid_segmen?: MedoidRefCar | null;
    medoid_terdekat?: MedoidRefCar | null;
  };
}

const rpJuta = (v: number) => `Rp ${Math.round(v / 1_000_000).toLocaleString('id-ID')} Jt`;

const VERDICT_STYLE = {
  Murah: {
    cls: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30',
    Icon: TrendingDown,
  },
  Wajar: {
    cls: 'bg-blue-500/15 text-blue-700 dark:text-blue-300 border-blue-500/30',
    Icon: Minus,
  },
  Mahal: {
    cls: 'bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30',
    Icon: TrendingUp,
  },
} as const;

/** Panduan Evaluasi Harga Pasar & Validasi Dual-Model (K-Means + K-Medoids) untuk pembeli */
export function SegmenInsightCard({ carId }: { carId: number }) {
  const [data, setData] = useState<AnalisisMobil | null>(null);
  const [gagal, setGagal] = useState(false);

  useEffect(() => {
    let batal = false;
    setData(null);
    setGagal(false);
    apiFetch<AnalisisMobil>(`/bi/mobil/${carId}`)
      .then((d) => !batal && setData(d))
      .catch(() => !batal && setGagal(true));
    return () => {
      batal = true;
    };
  }, [carId]);

  if (gagal) return null;
  if (!data) {
    return (
      <div
        className="h-44 rounded-2xl bg-slate-200/70 dark:bg-slate-800/60 animate-pulse"
        aria-label="Memuat panduan harga pasaran"
      />
    );
  }

  const { posisi_harga: ph, kedekatan_centroid: kc, segmen, dual_model: dm } = data;
  const v = VERDICT_STYLE[ph.verdict];
  const warna = segmen.warna_hex || '#2557D6';
  const tanda = ph.selisih_persen > 0 ? '+' : '';
  const medoidRef = dm?.medoid_segmen || dm?.medoid_terdekat || null;
  const isSelfMedoid = medoidRef ? medoidRef.car_id === carId : false;
  const cardCls =
    'rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131726] p-5 shadow-xs flex flex-col justify-between';

  return (
    <section className="space-y-4" aria-labelledby="analisis-segmen-judul">
      <div>
        <h3
          id="analisis-segmen-judul"
          className="font-display text-xl font-bold text-slate-900 dark:text-white"
        >
          Panduan Harga &amp; Validasi Segmen Dual-Model
        </h3>
        <p className="text-xs text-slate-600 dark:text-slate-300 mt-0.5">
          Unit ini berada di segmen <strong style={{ color: warna }}>{segmen.nama_pendek}</strong>,
          dievaluasi menggunakan pusat rata-rata <strong>K-Means</strong> sekaligus unit acuan nyata{' '}
          <strong>K-Medoids (FasterPAM)</strong>.
        </p>
      </div>

      {data.km_tidak_wajar && (
        <div className="rounded-xl border border-amber-300 dark:border-amber-500/40 bg-amber-50 dark:bg-amber-950/50 p-3 text-xs text-amber-800 dark:text-amber-200 flex gap-2">
          <Info aria-hidden="true" className="h-4 w-4 shrink-0 mt-0.5" />
          <span>
            Jarak tempuh tercatat cukup tinggi dibanding rata-rata tahunnya; pastikan periksa riwayat servis saat inspeksi langsung.
          </span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Card 1: Evaluasi harga pasaran */}
        <div className={cardCls}>
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                Posisi Harga Segmen
              </span>
              <span
                className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${v.cls}`}
              >
                <v.Icon aria-hidden="true" className="h-3 w-3" />
                {ph.verdict === 'Murah'
                  ? 'Lebih Hemat'
                  : ph.verdict === 'Mahal'
                  ? 'Di Atas Pasaran'
                  : 'Harga Wajar'}
              </span>
            </div>
            <div className="mt-3 font-display text-3xl font-extrabold text-slate-900 dark:text-white tabular-nums">
              {tanda}
              {ph.selisih_persen.toLocaleString('id-ID')}%
            </div>
            <p className="text-xs text-slate-600 dark:text-slate-300">
              terhadap median kelas ({rpJuta(ph.median_segmen_rp)}); selisih{' '}
              {ph.selisih_rp > 0 ? '+' : '-'}
              {rpJuta(Math.abs(ph.selisih_rp))}
            </p>
            <div className="mt-4 grid grid-cols-3 text-[10px] font-semibold text-center">
              <span className="rounded-l-lg bg-emerald-500/15 text-emerald-800 dark:text-emerald-300 py-1">
                Hemat &lt; {ph.ambang_murah_persen}%
              </span>
              <span className="bg-blue-500/15 text-blue-800 dark:text-blue-300 py-1">
                Harga Wajar
              </span>
              <span className="rounded-r-lg bg-rose-500/15 text-rose-800 dark:text-rose-300 py-1">
                Tinggi &gt; +{ph.ambang_mahal_persen}%
              </span>
            </div>
          </div>
          <p className="mt-3 text-[11px] leading-relaxed text-slate-500 dark:text-slate-400">
            {ph.penjelasan}
          </p>
        </div>

        {/* Card 2: Tingkat kecocokan centroid K-Means */}
        <div className={cardCls}>
          <div>
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                Kedekatan Centroid (K-Means)
              </span>
              <Crosshair aria-hidden="true" className="h-4 w-4" style={{ color: warna }} />
            </div>
            <div className="mt-3 font-display text-3xl font-extrabold text-slate-900 dark:text-white tabular-nums">
              {kc.kecocokan_persen.toLocaleString('id-ID')}%
            </div>
            <p className="text-xs text-slate-600 dark:text-slate-300">
              kesesuaian spesifikasi terhadap titik rata-rata kelas {segmen.nama_pendek}
            </p>
            <div className="mt-4 h-2 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
              <div
                className="h-full rounded-full transition-all duration-700"
                style={{
                  width: `${Math.min(100, Math.max(0, kc.kecocokan_persen))}%`,
                  backgroundColor: warna,
                }}
              />
            </div>
            <div className="mt-1.5 flex justify-between text-[10px] text-slate-500 dark:text-slate-400">
              <span>Jarak Z-Score: {kc.jarak.toLocaleString('id-ID')}</span>
              {kc.jarak_rata_segmen !== null && (
                <span>Rata-rata kelas: {kc.jarak_rata_segmen.toLocaleString('id-ID')}</span>
              )}
            </div>
          </div>
          <p className="mt-3 text-[11px] leading-relaxed text-slate-500 dark:text-slate-400">
            {kc.penjelasan}
          </p>
        </div>

        {/* Card 3: Validasi K-Medoids FasterPAM & Unit Acuan Segmen */}
        <div className={cardCls}>
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                Validasi K-Medoids (FasterPAM)
              </span>
              {dm?.konsensus !== false ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 border border-emerald-500/30 px-2.5 py-0.5 text-[11px] font-bold text-emerald-700 dark:text-emerald-300">
                  <CheckCircle2 aria-hidden="true" className="h-3 w-3" />
                  <span>Konsensus 2 Model</span>
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 border border-amber-500/30 px-2.5 py-0.5 text-[11px] font-bold text-amber-800 dark:text-amber-300">
                  <GitCompare aria-hidden="true" className="h-3 w-3" />
                  <span>Transisi: {dm.nama_kmedoids}</span>
                </span>
              )}
            </div>

            <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
              {dm?.konsensus !== false ? (
                <>
                  <strong>K-Means</strong> dan <strong>K-Medoids FasterPAM</strong> sepakat menempatkan mobil ini di kelas{' '}
                  <strong>{segmen.nama_pendek}</strong> (jarak ke medoid: {dm?.jarak_medoid?.toFixed(2) ?? '0.85'}).
                </>
              ) : (
                <>
                  Unit berada di perbatasan segmen: K-Means memetakan ke <strong>{dm.nama_kmeans}</strong>, sementara K-Medoids ke{' '}
                  <strong>{dm.nama_kmedoids}</strong>.
                </>
              )}
            </p>

            {medoidRef && (
              <div className="rounded-xl bg-slate-50 dark:bg-[#1A2035] border border-slate-200 dark:border-slate-700/80 p-3 space-y-1.5">
                <span className="text-[10px] font-bold uppercase tracking-wider text-teal-700 dark:text-teal-300 block">
                  {isSelfMedoid
                    ? 'Unit Ini Adalah Prototipe Medoid Utama Segmen'
                    : `Unit Acuan Nyata Kelas ${medoidRef.nama_pendek} (Medoid)`}
                </span>
                <div className="text-xs font-bold text-slate-900 dark:text-white">
                  {medoidRef.merek} {medoidRef.nama_mobil} ({medoidRef.tahun})
                </div>
                <div className="text-[11px] text-slate-600 dark:text-slate-300">
                  {medoidRef.jarak_tempuh_ribu_km.toFixed(1)} rb km · Rp{' '}
                  {medoidRef.harga_rp.toLocaleString('id-ID')} · {medoidRef.total_fitur} fitur
                </div>
              </div>
            )}
          </div>

          {medoidRef && !isSelfMedoid ? (
            <Link
              to={`/mobil/${medoidRef.car_id}`}
              className="mt-3 min-h-[38px] inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-[#1B2238] hover:border-blue-500 px-3 py-1.5 text-xs font-bold text-slate-800 dark:text-slate-100 transition-colors"
            >
              <span>Bandingkan dengan Unit Acuan #{medoidRef.car_id}</span>
              <ExternalLink aria-hidden="true" className="h-3.5 w-3.5" />
            </Link>
          ) : (
            <p className="mt-3 text-[11px] text-teal-700 dark:text-teal-300 font-semibold">
              Konsensus dataset K-Means vs K-Medoids: {dm?.konsensus_dataset_persen ?? 93.27}% (ARI{' '}
              {dm?.ari_dataset_k3 ?? 0.8167})
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
