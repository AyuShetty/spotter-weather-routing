import { useEffect, useRef } from 'react';
import L from 'leaflet';
import { type HeatmapPoint, RISK_COLORS, type RouteOption } from '../types';

interface RouteMapProps {
  routes: RouteOption[];
  selectedRouteId: string | null;
  heatmapFrame: HeatmapPoint[];
  showHeatmap: boolean;
  showCheckpoints: boolean;
  onSelectRoute: (routeId: string) => void;
}

const ROUTE_PALETTE = ['#38bdf8', '#94a3b8', '#cbd5e1'];

class CorridorHeatmapLayer extends L.Layer {
  private canvas: HTMLCanvasElement;
  private points: HeatmapPoint[] = [];

  constructor(points: HeatmapPoint[] = []) {
    super();
    this.points = points;
    this.canvas = document.createElement('canvas');
    this.canvas.style.position = 'absolute';
    this.canvas.style.pointerEvents = 'none';
    this.canvas.style.zIndex = '350';
  }

  setPoints(points: HeatmapPoint[]) {
    this.points = points;
    this.redraw();
  }

  onAdd(map: L.Map): this {
    this._map = map;
    map.getPanes().overlayPane.appendChild(this.canvas);
    map.on('moveend zoomend resize', this.redraw, this);
    this.redraw();
    return this;
  }

  onRemove(map: L.Map): this {
    map.off('moveend zoomend resize', this.redraw, this);
    this.canvas.remove();
    return this;
  }

  private redraw = () => {
    const map = this._map;
    if (!map) return;

    const size = map.getSize();
    const topLeft = map.containerPointToLayerPoint([0, 0]);
    L.DomUtil.setPosition(this.canvas, topLeft);
    this.canvas.width = size.x;
    this.canvas.height = size.y;

    const ctx = this.canvas.getContext('2d');
    if (!ctx) return;
    ctx.clearRect(0, 0, size.x, size.y);
    if (!this.points.length) return;

    const zoom = map.getZoom();
    const radius = Math.max(22, Math.min(72, zoom * 6.5));

    for (const pt of this.points) {
      const p = map.latLngToContainerPoint([pt.lat, pt.lon]);
      if (p.x < -radius || p.y < -radius || p.x > size.x + radius || p.y > size.y + radius) {
        continue;
      }

      // Color & intensity scaled by risk score (1..5)
      let rgb = '16, 185, 129'; // Low (green)
      let alpha = 0.24;
      if (pt.score === 2) {
        rgb = '234, 179, 8';
        alpha = 0.34;
      } else if (pt.score === 3) {
        rgb = '249, 115, 22';
        alpha = 0.44;
      } else if (pt.score === 4) {
        rgb = '239, 68, 68';
        alpha = 0.52;
      } else if (pt.score >= 5) {
        rgb = '168, 85, 247';
        alpha = 0.6;
      }

      const grad = ctx.createRadialGradient(p.x, p.y, 2, p.x, p.y, radius);
      grad.addColorStop(0, `rgba(${rgb}, ${alpha})`);
      grad.addColorStop(0.55, `rgba(${rgb}, ${alpha * 0.45})`);
      grad.addColorStop(1, `rgba(${rgb}, 0)`);

      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(p.x, p.y, radius, 0, Math.PI * 2);
      ctx.fill();
    }
  };
}

export function RouteMap({
  routes,
  selectedRouteId,
  heatmapFrame,
  showHeatmap,
  showCheckpoints,
  onSelectRoute,
}: RouteMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const routesLayerRef = useRef<L.LayerGroup | null>(null);
  const checkpointsLayerRef = useRef<L.LayerGroup | null>(null);
  const heatmapLayerRef = useRef<CorridorHeatmapLayer | null>(null);

  // Initialize Leaflet map once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [39.5, -98.35],
      zoom: 4,
      zoomControl: true,
    });

    L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
      attribution: '&copy; OpenStreetMap &copy; CARTO',
      maxZoom: 19,
    }).addTo(map);

    routesLayerRef.current = L.layerGroup().addTo(map);
    checkpointsLayerRef.current = L.layerGroup().addTo(map);
    heatmapLayerRef.current = new CorridorHeatmapLayer([]).addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Update routes & checkpoints when routes or selection changes
  useEffect(() => {
    const map = mapRef.current;
    const routesGroup = routesLayerRef.current;
    const cpGroup = checkpointsLayerRef.current;
    if (!map || !routesGroup || !cpGroup) return;

    routesGroup.clearLayers();
    cpGroup.clearLayers();

    if (!routes.length) return;

    const bounds = L.latLngBounds([]);

    // Draw non-selected routes first so selected/recommended is on top
    const ordered = [...routes].sort((a, b) => {
      const aSel = a.id === selectedRouteId ? 1 : 0;
      const bSel = b.id === selectedRouteId ? 1 : 0;
      return aSel - bSel;
    });

    ordered.forEach((route) => {
      const isSelected = route.id === selectedRouteId;
      const color = route.is_recommended
        ? '#10b981'
        : ROUTE_PALETTE[(route.rank - 1) % ROUTE_PALETTE.length];

      const polyline = L.polyline(route.geometry_lat_lon, {
        color,
        weight: isSelected ? 6 : 3.5,
        opacity: isSelected ? 0.95 : 0.55,
        dashArray: isSelected ? undefined : '6 6',
      });

      polyline.on('click', () => onSelectRoute(route.id));
      polyline.bindTooltip(
        `${route.name}${route.is_recommended ? ' (Recommended)' : ''} · ${route.summary.total_miles} mi`,
        { sticky: true }
      );
      polyline.addTo(routesGroup);

      route.geometry_lat_lon.forEach(([lat, lon]) => bounds.extend([lat, lon]));

      if (showCheckpoints && (isSelected || !selectedRouteId)) {
        route.checkpoints.forEach((cp) => {
          const riskColor = RISK_COLORS[cp.risk.risk_level] || '#10b981';
          const marker = L.circleMarker([cp.lat, cp.lon], {
            radius: cp.index === 0 || cp.index === route.checkpoints.length - 1 ? 7 : 5,
            color: '#0f172a',
            weight: 1.5,
            fillColor: riskColor,
            fillOpacity: 0.95,
          });

          const etaLocal = new Date(cp.eta_iso).toLocaleString(undefined, {
            month: 'short',
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit',
          });

          marker.bindPopup(`
            <div style="min-width:190px;font-size:12px;line-height:1.45;">
              <div style="font-weight:700;margin-bottom:4px;">
                ${route.name} · Mile ${cp.mile}
              </div>
              <div><b>Risk:</b> <span style="color:${riskColor};font-weight:700;">${cp.risk.risk_level}</span> (${cp.risk.dominant_factor})</div>
              <div><b>ETA:</b> ${etaLocal} (+${cp.hours_from_departure}h)</div>
              <hr style="margin:5px 0;border-color:#e2e8f0;" />
              <div>Wind: <b>${cp.weather.wind_mph} mph</b></div>
              <div>Rain: <b>${cp.weather.rain_in_hr} in/hr</b></div>
              <div>Snow: <b>${cp.weather.snow_in_hr} in/hr</b></div>
            </div>
          `);

          marker.addTo(cpGroup);
        });
      }
    });

    if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [36, 36] });
    }
  }, [routes, selectedRouteId, showCheckpoints, onSelectRoute]);

  // Fast 60fps canvas heatmap update on 0-48h slider drag
  useEffect(() => {
    const layer = heatmapLayerRef.current;
    if (!layer) return;
    layer.setPoints(showHeatmap ? heatmapFrame : []);
  }, [heatmapFrame, showHeatmap]);

  return <div ref={containerRef} className="w-full h-full" />;
}
