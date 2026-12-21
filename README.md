# Spotter Weather-Aware Truck Routing

A **React + Django** web application that helps truck drivers and dispatchers choose the safest route based on **weather forecasts, load weight, and travel time**.

## Features
- **3 Route Options:** Fetches 3 distinct driving routes via OSRM (with automatic perpendicular waypoint fallback when fewer than 3 alternatives are returned).
- **ETA-Based Weather Sampling:** Samples weather every **10 / 25 / 50 miles** along each route using the truck's estimated arrival time (ETA) at each checkpoint via Open-Meteo's batched 48-hour forecast API.
- **Risk & Load Rules Engine:**
  - **Wind:** `<25` Low, `25–34` Moderate, `35–44` High, `45–54` Severe, `≥55 mph` No Travel
  - **Rain:** `<0.10` Low, `0.10–0.25` Moderate, `0.25–0.50` High, `0.50–1.00` Severe, `>1.00 in/hr` No Travel
  - **Snow:** `<0.5` Low, `0.5–1.0` Moderate, `1.0–2.0` High, `2.0–3.0` Severe, `>3.0 in/hr` No Travel
  - **Load Overrides:** `≥55 mph` → No Travel (any load); `45–54 mph` + `>30,000 lb` → No Travel; `35–44 mph` + `>40,000 lb` → Severe.
- **Route Recommendation:** Ranks routes by (1) fewest No Travel miles, (2) fewest Severe miles, (3) fewest High miles, (4) lowest average risk, and (5) shortest travel time.
- **Interactive Map & 0–48h Corridor Heatmap:** Leaflet map with color-coded routes, checkpoint risk popups, and a 60fps HTML5 Canvas weather heatmap controlled by a 0–48h forecast slider with Play/Pause animation.

## Local Setup

### 1. Backend (Django)
```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install django djangorestframework django-cors-headers requests
.venv/bin/python manage.py test routing
.venv/bin/python manage.py runserver 8005
```

### 2. Frontend (React + Vite + TypeScript + Tailwind)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` (the Vite dev server proxies `/api/*` to `http://127.0.0.1:8005`).
