import { type FormEvent, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Layers,
  MapPin,
  Navigation,
  Pause,
  Play,
  Route as RouteIcon,
  ShieldAlert,
  Truck,
  Wind,
} from 'lucide-react';
import { RouteMap } from './components/RouteMap';
import { type PlanRouteResponse, RISK_COLORS, type RiskLevel } from './types';

const PRESET_CORRIDORS = [
  { label: 'Chicago → Denver', origin: 'Chicago, IL', destination: 'Denver, CO', weight: 34000 },
  { label: 'Seattle → Salt Lake City', origin: 'Seattle, WA', destination: 'Salt Lake City, UT', weight: 42000 },
  { label: 'Dallas → Atlanta', origin: 'Dallas, TX', destination: 'Atlanta, GA', weight: 24000 },
];

function defaultDepartureLocal(): string {
  const d = new Date(Date.now() + 30 * 60 * 1000);
  d.setMinutes(0, 0, 0);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function App() {
  const [origin, setOrigin] = useState('Chicago, IL');
  const [destination, setDestination] = useState('Denver, CO');
  const [departureTime, setDepartureTime] = useState(defaultDepartureLocal);
  const [loadWeight, setLoadWeight] = useState<number>(34000);
  const [sampleInterval, setSampleInterval] = useState<10 | 25 | 50>(25);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<PlanRouteResponse | null>(null);
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null);

  const [forecastHour, setForecastHour] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [showCheckpoints, setShowCheckpoints] = useState(true);

  const runPlan = async (
    o = origin,
    d = destination,
    dep = departureTime,
    wt = loadWeight,
    interval = sampleInterval
  ) => {
    setLoading(true);
    setError(null);
    setIsPlaying(false);
    try {
      const apiBase = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');
      const isoDep = dep ? new Date(dep).toISOString() : new Date().toISOString();
      const resp = await fetch(`${apiBase}/api/plan-route/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          origin: o,
          destination: d,
          departure_time: isoDep,
          load_weight_lbs: wt,
          sample_interval_miles: interval,
        }),
      });
      const json = await resp.json();
      if (!resp.ok) {
        throw new Error(json.error || `HTTP ${resp.status}`);
      }
      setData(json);
      setSelectedRouteId(json.routes?.[0]?.id ?? null);
      setForecastHour(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to plan routes');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runPlan();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!isPlaying) return;
    const id = window.setInterval(() => {
      setForecastHour((h) => (h >= 48 ? 0 : h + 1));
    }, 280);
    return () => window.clearInterval(id);
  }, [isPlaying]);

  const heatmapFrame = useMemo(() => {
    if (!data?.heatmap_frames?.length) return [];
    const idx = Math.max(0, Math.min(data.heatmap_frames.length - 1, forecastHour));
    return data.heatmap_frames[idx] || [];
  }, [data, forecastHour]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    runPlan();
  };

  return (
    <div className="flex flex-col lg:flex-row h-screen w-screen bg-slate-950 text-slate-100 overflow-hidden">
      {/* Left Sidebar: Dispatch Controls & Route Comparison */}
      <aside className="w-full lg:w-[420px] xl:w-[450px] shrink-0 bg-slate-900 border-b lg:border-b-0 lg:border-r border-slate-800 flex flex-col overflow-y-auto">
        <div className="p-4 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-lg bg-emerald-500/15 text-emerald-400">
              <Truck className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-base font-semibold tracking-tight">Spotter Weather Routing</h1>
              <p className="text-xs text-slate-400">Load-aware corridor risk &amp; 48h forecast</p>
            </div>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="p-4 space-y-3 border-b border-slate-800">
          <div className="flex flex-wrap gap-1.5">
            {PRESET_CORRIDORS.map((p) => (
              <button
                key={p.label}
                type="button"
                onClick={() => {
                  setOrigin(p.origin);
                  setDestination(p.destination);
                  setLoadWeight(p.weight);
                  runPlan(p.origin, p.destination, departureTime, p.weight, sampleInterval);
                }}
                className="text-[11px] px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 transition"
              >
                {p.label}
              </button>
            ))}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <label className="block">
              <span className="text-xs text-slate-400 flex items-center gap-1 mb-1">
                <MapPin className="w-3.5 h-3.5" /> Origin
              </span>
              <input
                type="text"
                value={origin}
                onChange={(e) => setOrigin(e.target.value)}
                required
                className="w-full rounded-md bg-slate-950 border border-slate-700 px-2.5 py-1.5 text-sm focus:outline-none focus:border-emerald-500"
                placeholder="Chicago, IL"
              />
            </label>
            <label className="block">
              <span className="text-xs text-slate-400 flex items-center gap-1 mb-1">
                <Navigation className="w-3.5 h-3.5" /> Destination
              </span>
              <input
                type="text"
                value={destination}
                onChange={(e) => setDestination(e.target.value)}
                required
                className="w-full rounded-md bg-slate-950 border border-slate-700 px-2.5 py-1.5 text-sm focus:outline-none focus:border-emerald-500"
                placeholder="Denver, CO"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <label className="block">
              <span className="text-xs text-slate-400 flex items-center gap-1 mb-1">
                <Clock className="w-3.5 h-3.5" /> Departure
              </span>
              <input
                type="datetime-local"
                value={departureTime}
                onChange={(e) => setDepartureTime(e.target.value)}
                className="w-full rounded-md bg-slate-950 border border-slate-700 px-2.5 py-1.5 text-sm focus:outline-none focus:border-emerald-500"
              />
            </label>
            <label className="block">
              <span className="text-xs text-slate-400 flex items-center gap-1 mb-1">
                <Wind className="w-3.5 h-3.5" /> Load Weight (lbs)
              </span>
              <input
                type="number"
                min={0}
                max={80000}
                step={500}
                value={loadWeight}
                onChange={(e) => setLoadWeight(Number(e.target.value))}
                className="w-full rounded-md bg-slate-950 border border-slate-700 px-2.5 py-1.5 text-sm focus:outline-none focus:border-emerald-500"
              />
            </label>
          </div>

          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              <span className="text-xs text-slate-400">Sample every:</span>
              {([10, 25, 50] as const).map((mi) => (
                <button
                  key={mi}
                  type="button"
                  onClick={() => setSampleInterval(mi)}
                  className={`px-2 py-1 rounded text-xs font-medium transition ${
                    sampleInterval === mi
                      ? 'bg-emerald-600 text-white'
                      : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                  }`}
                >
                  {mi} mi
                </button>
              ))}
            </div>
            <button
              type="submit"
              disabled={loading}
              className="px-4 py-1.5 rounded-md bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-sm font-medium text-white transition cursor-pointer"
            >
              {loading ? 'Evaluating...' : 'Analyze Routes'}
            </button>
          </div>

          {loadWeight > 30000 && (
            <div className="text-[11px] text-amber-300/90 bg-amber-500/10 border border-amber-500/25 rounded px-2.5 py-1.5">
              Load rule active: {loadWeight > 40000 ? '35–44 mph → Severe & ' : ''}45–54 mph → No Travel
            </div>
          )}

          {error && (
            <div className="text-xs text-red-300 bg-red-500/15 border border-red-500/30 rounded px-2.5 py-2 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}
        </form>

        {/* Route Comparison Cards */}
        <div className="p-4 space-y-3 flex-1">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
              <RouteIcon className="w-3.5 h-3.5" /> Route Options ({data?.routes.length ?? 0})
            </h2>
            {data && (
              <span className="text-[11px] text-slate-400">
                {data.origin.name} → {data.destination.name}
              </span>
            )}
          </div>

          {data?.routes.map((route) => {
            const isSelected = route.id === selectedRouteId;
            const s = route.summary;
            return (
              <button
                key={route.id}
                type="button"
                onClick={() => setSelectedRouteId(route.id)}
                className={`w-full text-left rounded-lg p-3 border transition cursor-pointer ${
                  isSelected
                    ? 'bg-slate-800/90 border-emerald-500/70 shadow-sm'
                    : 'bg-slate-950/60 border-slate-800 hover:border-slate-700'
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-sm">{route.name}</span>
                    {route.is_recommended && (
                      <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                        <CheckCircle2 className="w-3 h-3" /> Recommended
                      </span>
                    )}
                    {s.has_no_travel && (
                      <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-purple-500/20 text-purple-300 border border-purple-500/30">
                        <ShieldAlert className="w-3 h-3" /> No Travel
                      </span>
                    )}
                  </div>
                  <span className="text-xs text-slate-300 font-medium">
                    {s.total_miles} mi · {(s.duration_minutes / 60).toFixed(1)}h
                  </span>
                </div>

                <p className="text-xs text-slate-400 mb-2">{route.recommendation_reason}</p>

                <div className="grid grid-cols-4 gap-1.5 text-center text-[11px]">
                  <div className="bg-slate-900 rounded py-1 px-1">
                    <div className="text-slate-400">Severe</div>
                    <div className="font-semibold text-red-400">{s.severe_miles} mi</div>
                  </div>
                  <div className="bg-slate-900 rounded py-1 px-1">
                    <div className="text-slate-400">High</div>
                    <div className="font-semibold text-orange-400">{s.high_miles} mi</div>
                  </div>
                  <div className="bg-slate-900 rounded py-1 px-1">
                    <div className="text-slate-400">Avg Risk</div>
                    <div className="font-semibold text-slate-200">{s.average_risk}/5</div>
                  </div>
                  <div className="bg-slate-900 rounded py-1 px-1">
                    <div className="text-slate-400">Points</div>
                    <div className="font-semibold text-slate-200">{s.checkpoint_count}</div>
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      </aside>

      {/* Main Map + 0-48h Forecast Slider HUD */}
      <main className="relative flex-1 min-h-[380px]">
        <RouteMap
          routes={data?.routes ?? []}
          selectedRouteId={selectedRouteId}
          heatmapFrame={heatmapFrame}
          showHeatmap={showHeatmap}
          showCheckpoints={showCheckpoints}
          onSelectRoute={setSelectedRouteId}
        />

        {/* Top-Right Legend & Layer Toggles */}
        <div className="absolute top-3 right-3 z-[400] bg-slate-900/90 backdrop-blur border border-slate-700/80 rounded-lg p-2.5 text-xs space-y-2 shadow-lg">
          <div className="flex items-center gap-2 font-medium text-slate-200">
            <Layers className="w-3.5 h-3.5 text-emerald-400" />
            <span>Map Layers</span>
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setShowHeatmap((v) => !v)}
              className={`px-2 py-1 rounded text-[11px] border transition ${
                showHeatmap
                  ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-300'
                  : 'bg-slate-800 border-slate-700 text-slate-400'
              }`}
            >
              Heatmap
            </button>
            <button
              type="button"
              onClick={() => setShowCheckpoints((v) => !v)}
              className={`px-2 py-1 rounded text-[11px] border transition ${
                showCheckpoints
                  ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-300'
                  : 'bg-slate-800 border-slate-700 text-slate-400'
              }`}
            >
              Checkpoints
            </button>
          </div>
          <div className="grid grid-cols-2 gap-x-3 gap-y-1 pt-1 border-t border-slate-800">
            {(['Low', 'Moderate', 'High', 'Severe', 'No Travel'] as RiskLevel[]).map((lvl) => (
              <div key={lvl} className="flex items-center gap-1.5 text-[11px] text-slate-300">
                <span
                  className="w-2.5 h-2.5 rounded-full inline-block"
                  style={{ backgroundColor: RISK_COLORS[lvl] }}
                />
                <span>{lvl}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Bottom 0-48h Weather Forecast Slider */}
        <div className="absolute bottom-4 left-1/2 -translate-x-1/2 z-[400] w-[92%] max-w-2xl bg-slate-900/92 backdrop-blur border border-slate-700/80 rounded-xl px-4 py-3 shadow-xl">
          <div className="flex items-center justify-between gap-3 mb-2">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setIsPlaying((p) => !p)}
                className="p-1.5 rounded-md bg-emerald-600 hover:bg-emerald-500 text-white transition cursor-pointer"
                aria-label={isPlaying ? 'Pause forecast' : 'Play forecast'}
              >
                {isPlaying ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
              </button>
              <div>
                <div className="text-xs font-semibold text-slate-100">
                  Corridor Weather Forecast Heatmap
                </div>
                <div className="text-[11px] text-slate-400">
                  Drag slider to inspect 0–48h conditions along the trip corridor
                </div>
              </div>
            </div>
            <div className="text-right">
              <span className="inline-block px-2.5 py-1 rounded-md bg-slate-800 border border-slate-700 text-xs font-mono font-semibold text-emerald-300">
                +{forecastHour}h
              </span>
            </div>
          </div>

          <input
            type="range"
            min={0}
            max={48}
            step={1}
            value={forecastHour}
            onChange={(e) => {
              setIsPlaying(false);
              setForecastHour(Number(e.target.value));
            }}
            className="w-full accent-emerald-500 cursor-pointer"
          />
          <div className="flex justify-between text-[10px] text-slate-500 font-mono mt-0.5">
            <span>Now (0h)</span>
            <span>+12h</span>
            <span>+24h</span>
            <span>+36h</span>
            <span>+48h</span>
          </div>
        </div>
      </main>
    </div>
  );
}

export default App;
