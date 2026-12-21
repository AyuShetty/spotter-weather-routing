export type RiskLevel = 'Low' | 'Moderate' | 'High' | 'Severe' | 'No Travel';

export interface Checkpoint {
  index: number;
  mile: number;
  lat: number;
  lon: number;
  eta_iso: string;
  hours_from_departure: number;
  weather: {
    wind_mph: number;
    rain_in_hr: number;
    snow_in_hr: number;
    forecast_hour: number;
  };
  risk: {
    risk_level: RiskLevel;
    risk_score: number;
    dominant_factor: string;
    load_override: boolean;
    breakdown: {
      wind: RiskLevel;
      rain: RiskLevel;
      snow: RiskLevel;
    };
  };
}

export interface RouteSummary {
  total_miles: number;
  duration_minutes: number;
  checkpoint_count: number;
  interval_miles: number;
  no_travel_miles: number;
  severe_miles: number;
  high_miles: number;
  moderate_miles: number;
  low_miles: number;
  average_risk: number;
  max_risk: RiskLevel;
  has_no_travel: boolean;
}

export interface RouteOption {
  id: string;
  name: string;
  rank: number;
  is_recommended: boolean;
  recommendation_reason: string;
  distance_miles: number;
  duration_seconds: number;
  geometry_lat_lon: [number, number][];
  checkpoints: Checkpoint[];
  summary: RouteSummary;
}

export interface HeatmapPoint {
  lat: number;
  lon: number;
  score: number;
  risk_level: RiskLevel;
  wind_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
}

export interface PlanRouteResponse {
  origin: { name: string; lat: number; lon: number };
  destination: { name: string; lat: number; lon: number };
  departure_utc: string;
  load_weight_lbs: number;
  sample_interval_miles: number;
  routes: RouteOption[];
  heatmap_hours: number;
  heatmap_frames: HeatmapPoint[][];
}

export const RISK_COLORS: Record<RiskLevel, string> = {
  Low: '#10b981',
  Moderate: '#eab308',
  High: '#f97316',
  Severe: '#ef4444',
  'No Travel': '#a855f7',
};
