import unittest
from calculations import compute_solar_estimate, calculate_irr, recommend_panel_count, validate_string_design

class SolarEngineTests(unittest.TestCase):
    def params(self, topology="Hybrid", battery=True):
        return {
            "sector": "Residential", "topology": topology, "monthly_consumption_kwh": [650] * 12,
            "peak_sun_hours": 5.4, "panel_watts": 615, "panel_count": 16,
            "panel_brand": "JA Solar", "panel_model": "TEST-615", "panel_type": "Monofacial",
            "panel_unit_price_pkr": 30000, "inverter_brand": "Example", "inverter_model": "HYB-10",
            "inverter_kw": 10, "inverter_price_pkr": 450000, "battery_enabled": battery,
            "battery_usable_kwh": 8 if battery else 0, "battery_module_count": 4 if battery else 0,
            "battery_type": "Tall tubular", "battery_ah": 200, "battery_module_voltage": 12,
            "battery_unit_price_pkr": 45000, "battery_roundtrip_efficiency_pct": 80,
            "critical_load_kw": 2, "backup_hours": 4, "daytime_load_share_pct": 45,
            "soiling_loss_pct": 8, "temperature_loss_pct": 8, "other_system_loss_pct": 3,
            "shading_loss_pct": 0, "import_tariff_pkr_kwh": 45, "export_rate_pkr_kwh": 11,
            "bom_costs": {k: 10000 for k in ["structure", "dc_cable", "ac_cable", "dc_protection", "ac_protection", "earthing", "installation", "transport", "net_metering", "other"]},
            "project_life_years": 25, "annual_degradation_pct": 0.5, "import_escalation_pct": 5,
            "export_escalation_pct": 0, "annual_om_pkr": 20000, "om_escalation_pct": 3,
            "discount_rate_pct": 12, "replacement_events": [{"year": 10, "cost_pkr": 100000}],
            "roof_area_sqft": 1000, "estimated_roof_area_sqft": 960, "datasheet_complete": False,
        }

    def test_bom_and_cashflow(self):
        result = compute_solar_estimate(self.params())
        self.assertGreater(result["total_project_cost_pkr"], 0)
        self.assertEqual(len(result["annual_cashflow"]), 25)
        self.assertEqual(round(sum(x["Line total (PKR)"] for x in result["bom"])), result["total_project_cost_pkr"])

    def test_offgrid_shortfall_is_reported(self):
        result = compute_solar_estimate(self.params("Off-Grid", False))
        self.assertGreater(result["annual_unserved_kwh"], 0)
        self.assertEqual(result["annual_grid_import_kwh"], 0)

    def test_auto_panel_count_positive(self):
        self.assertGreater(recommend_panel_count(7800, 5.4, 615, 8, 8, 3, 0), 0)

    def test_irr(self):
        self.assertIsNotNone(calculate_irr([-100, 60, 60]))

    def test_string_check(self):
        result = validate_string_design(
            {"voc": 50, "vmp": 42, "isc": 15, "imp": 14, "voc_temp_coeff_pct_c": -0.28, "vmp_temp_coeff_pct_c": -0.30},
            {"max_dc_voltage": 1000, "mppt_min_voltage": 200, "mppt_max_voltage": 850, "max_input_current_per_mppt": 30, "max_short_circuit_current_per_mppt": 40},
            12, [1], 5, 70)
        self.assertIn("checks", result)

if __name__ == "__main__":
    unittest.main()
