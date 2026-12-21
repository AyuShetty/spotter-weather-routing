from datetime import datetime, timezone
from django.test import TestCase

from .risk import (
    WeatherSample,
    classify_rain,
    classify_snow,
    classify_wind,
    evaluate_checkpoint_risk,
    sample_route_checkpoints,
    summarize_and_rank_routes,
)


class RiskClassificationTests(TestCase):
    def test_wind_thresholds(self):
        self.assertEqual(classify_wind(24.9), "Low")
        self.assertEqual(classify_wind(25.0), "Moderate")
        self.assertEqual(classify_wind(34.9), "Moderate")
        self.assertEqual(classify_wind(35.0), "High")
        self.assertEqual(classify_wind(45.0), "Severe")
        self.assertEqual(classify_wind(55.0), "No Travel")

    def test_rain_thresholds(self):
        self.assertEqual(classify_rain(0.05), "Low")
        self.assertEqual(classify_rain(0.10), "Moderate")
        self.assertEqual(classify_rain(0.25), "High")
        self.assertEqual(classify_rain(0.50), "Severe")
        self.assertEqual(classify_rain(1.01), "No Travel")

    def test_snow_thresholds(self):
        self.assertEqual(classify_snow(0.4), "Low")
        self.assertEqual(classify_snow(0.5), "Moderate")
        self.assertEqual(classify_snow(1.0), "High")
        self.assertEqual(classify_snow(2.0), "Severe")
        self.assertEqual(classify_snow(3.1), "No Travel")

    def test_load_weight_overrides(self):
        # 45-54 mph + >30,000 lb -> No Travel
        r_heavy = evaluate_checkpoint_risk(WeatherSample(48.0, 0.0, 0.0), 32000)
        self.assertEqual(r_heavy["risk_level"], "No Travel")
        self.assertTrue(r_heavy["load_override"])

        # 45-54 mph + <=30,000 lb -> Severe
        r_light = evaluate_checkpoint_risk(WeatherSample(48.0, 0.0, 0.0), 25000)
        self.assertEqual(r_light["risk_level"], "Severe")

        # 35-44 mph + >40,000 lb -> Severe
        r_very_heavy = evaluate_checkpoint_risk(WeatherSample(38.0, 0.0, 0.0), 42000)
        self.assertEqual(r_very_heavy["risk_level"], "Severe")
        self.assertTrue(r_very_heavy["load_override"])


class CheckpointAndRankingTests(TestCase):
    def test_sample_checkpoints_interval(self):
        coords = [(-87.6298, 41.8781), (-89.0, 41.7), (-90.5, 41.5)]
        dep = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
        cps = sample_route_checkpoints(coords, 100.0, 7200.0, dep, interval_miles=25)
        self.assertEqual([c["mile"] for c in cps], [0.0, 25.0, 50.0, 75.0, 100.0])
        self.assertEqual(cps[0]["hours_from_departure"], 0.0)
        self.assertEqual(cps[-1]["hours_from_departure"], 2.0)

    def test_route_ranking_priority(self):
        def make_cp(mile, level, score):
            return {"mile": mile, "risk": {"risk_level": level, "risk_score": score}}

        route_a = {
            "id": "a",
            "distance_miles": 100,
            "duration_seconds": 5400,
            "checkpoints": [make_cp(0, "Severe", 4), make_cp(50, "Low", 1), make_cp(100, "Low", 1)],
        }
        route_b = {
            "id": "b",
            "distance_miles": 110,
            "duration_seconds": 6600,
            "checkpoints": [make_cp(0, "High", 3), make_cp(50, "Low", 1), make_cp(110, "Low", 1)],
        }
        ranked = summarize_and_rank_routes([route_a, route_b], 50)
        # Route B has 0 Severe miles vs Route A's 50 Severe miles
        self.assertEqual(ranked[0]["id"], "b")
        self.assertTrue(ranked[0]["is_recommended"])
