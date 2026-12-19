"""Transparent preliminary PV sizing, BOM and cash-flow calculations.

This module intentionally avoids invented equipment specifications or market prices.
All product specifications and prices are supplied by the user from current datasheets/quotes.
"""
from __future__ import annotations
import math
from typing import Any

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DAYS = [31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
# Approximate monthly distribution around an annual-average daily PSH. Replace with PVGIS/SolarGIS
# monthly irradiation for a bankable study. Values average to approximately 1.
SEASONAL = [0.78, 0.86, 0.98, 1.08, 1.17, 1.18, 1.08, 1.04, 1.02, 0.96, 0.85, 0.78]


def _positive(name: str, value: float, allow_zero: bool = False) -> float:
    value = float(value)
    if not math.isfinite(value) or (value < 0 if allow_zero else value <= 0):
        raise ValueError(f"{name} must be {'zero or greater' if allow_zero else 'greater than zero'}.")
    return value



def recommend_panel_count(annual_load_kwh: float, psh: float, panel_watts: int, soiling_loss_pct: float, temperature_loss_pct: float, other_loss_pct: float, shading_loss_pct: float, bifacial_gain_pct: float = 0.0) -> int:
    """Annual-energy-based preliminary module count using the same yield model as the estimator."""
    annual_load_kwh = _positive("Annual load", annual_load_kwh)
    psh = _positive("Peak sun hours", psh)
    losses = (soiling_loss_pct + temperature_loss_pct + other_loss_pct) / 100
    pr = 1 - losses
    shade = 1 - shading_loss_pct / 100
    bifacial = 1 + bifacial_gain_pct / 100
    if not 0.4 <= pr <= 1 or not 0 <= shade <= 1 or not 1 <= bifacial <= 1.30:
        raise ValueError("Invalid loss or bifacial-gain assumption.")
    annual_yield_per_kwp = sum(psh * SEASONAL[i] * DAYS[i] * pr * shade * bifacial for i in range(12))
    return max(1, math.ceil(annual_load_kwh / annual_yield_per_kwp * 1000 / int(panel_watts)))


def calculate_irr(cashflows: list[float]) -> float | None:
    """IRR by bisection. Returns None when a unique conventional IRR is not bracketed."""
    if not any(x < 0 for x in cashflows) or not any(x > 0 for x in cashflows):
        return None
    def npv(rate: float) -> float:
        return sum(cf / ((1 + rate) ** i) for i, cf in enumerate(cashflows))
    lo, hi = -0.99, 5.0
    f_lo, f_hi = npv(lo), npv(hi)
    if f_lo * f_hi > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        f_mid = npv(mid)
        if abs(f_mid) < 1e-7:
            return mid
        if f_lo * f_mid <= 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2


def compute_solar_estimate(p: dict[str, Any]) -> dict[str, Any]:
    """Calculate preliminary system, energy balance, itemized BOM and lifecycle economics."""
    topology = p["topology"]
    sector = p["sector"]
    monthly_load = [float(x) for x in p["monthly_consumption_kwh"]]
    if len(monthly_load) != 12 or any((not math.isfinite(x) or x < 0) for x in monthly_load):
        raise ValueError("Enter 12 valid monthly consumption values (kWh), each zero or greater.")
    if sum(monthly_load) <= 0:
        raise ValueError("Annual electricity consumption must be greater than zero.")

    panel_w = int(p["panel_watts"])
    panel_count = int(p["panel_count"])
    if panel_count < 1:
        raise ValueError("Panel quantity must be at least one.")
    pv_kw = panel_w * panel_count / 1000
    psh = _positive("Average daily peak sun hours", p["peak_sun_hours"])
    pr = 1 - (float(p["soiling_loss_pct"]) + float(p["temperature_loss_pct"]) + float(p["other_system_loss_pct"])) / 100
    if not 0.4 <= pr <= 1:
        raise ValueError("Combined losses must leave a performance factor between 0.40 and 1.00.")
    shade_factor = 1 - float(p["shading_loss_pct"]) / 100
    if not 0 <= shade_factor <= 1:
        raise ValueError("Shading loss must be between 0 and 100%.")
    bifacial_gain = float(p.get("bifacial_gain_pct", 0)) / 100
    if not 0 <= bifacial_gain <= 0.30:
        raise ValueError("Bifacial gain must be between 0 and 30%.")
    monthly_generation = [pv_kw * psh * SEASONAL[i] * DAYS[i] * pr * shade_factor * (1 + bifacial_gain) for i in range(12)]

    # Monthly energy balance is an approximation, not an hourly simulation.
    daytime_share = float(p["daytime_load_share_pct"]) / 100
    if not 0 <= daytime_share <= 1:
        raise ValueError("Daytime load share must be between 0 and 100%.")
    battery_enabled = topology in ("Hybrid", "Off-Grid") and bool(p.get("battery_enabled", False))
    usable_battery_kwh = float(p.get("battery_usable_kwh", 0)) if battery_enabled else 0.0
    battery_roundtrip = float(p.get("battery_roundtrip_efficiency_pct", 90)) / 100
    if not 0 < battery_roundtrip <= 1:
        raise ValueError("Battery round-trip efficiency must be greater than 0 and no more than 100%.")
    self_kwh = export_kwh = grid_import_kwh = unserved_kwh = 0.0
    monthly_self, monthly_export, monthly_import = [], [], []
    for i, gen in enumerate(monthly_generation):
        load = monthly_load[i]
        direct = min(gen, load * daytime_share)
        pv_surplus = max(0.0, gen - direct)
        night_load = max(0.0, load - direct)
        # One equivalent full battery cycle per day is an explicit modelling assumption.
        battery_charge_input = min(pv_surplus, usable_battery_kwh / max(0.01, battery_roundtrip) * DAYS[i])
        battery_to_load = min(night_load, battery_charge_input * battery_roundtrip)
        m_self = direct + battery_to_load
        m_export = max(0.0, gen - direct - battery_charge_input) if (topology != "Off-Grid" and p.get("export_enabled", True)) else 0.0
        load_shortfall = max(0.0, load - m_self)
        m_import = load_shortfall if topology != "Off-Grid" else 0.0
        monthly_self.append(m_self); monthly_export.append(m_export); monthly_import.append(m_import)
        self_kwh += m_self; export_kwh += m_export; grid_import_kwh += m_import
        if topology == "Off-Grid":
            unserved_kwh += load_shortfall
    import_rate = _positive("Avoidable import energy rate", p["import_tariff_pkr_kwh"], allow_zero=True)
    export_rate = float(p["export_rate_pkr_kwh"]) if topology != "Off-Grid" else 0.0
    if export_rate < 0:
        raise ValueError("Export rate cannot be negative.")
    demand_savings = float(p.get("annual_demand_charge_savings_pkr", 0))
    if demand_savings < 0:
        raise ValueError("Annual demand-charge savings cannot be negative.")
    year1_savings = self_kwh * import_rate + export_kwh * export_rate + demand_savings

    # User-entered prices only. Missing prices are zero but trigger an incomplete-BOM warning.
    bom_inputs = p["bom_costs"]
    bom = []
    def add(item: str, qty: float, unit: str, unit_price: float, note: str = ""):
        unit_price = float(unit_price)
        if unit_price < 0 or not math.isfinite(unit_price):
            raise ValueError(f"Invalid price for {item}.")
        bom.append({"Item": item, "Quantity": round(qty, 3), "Unit": unit, "Unit price (PKR)": round(unit_price, 2), "Line total (PKR)": round(qty * unit_price, 2), "Notes": note})
    add(f"{p['panel_brand']} {p['panel_type']} {panel_w} W PV module", panel_count, "pcs", p["panel_unit_price_pkr"], p.get("panel_model", "Model not supplied"))
    add(f"{p['inverter_brand']} {topology} inverter {p['inverter_kw']:g} kW", 1, "pcs", p["inverter_price_pkr"], p.get("inverter_model", "Model not supplied"))
    if battery_enabled and int(p.get("battery_module_count", 0)) > 0:
        add(f"{p['battery_type']} {p['battery_ah']} Ah battery", int(p["battery_module_count"]), "pcs", p["battery_unit_price_pkr"], f"Nominal module voltage {p['battery_module_voltage']} V")
    for key, label in [("structure", "Mounting structure"), ("dc_cable", "DC cables and connectors"), ("ac_cable", "AC cables"), ("dc_protection", "DC protection and DCDB"), ("ac_protection", "AC protection and ACDB"), ("earthing", "Earthing and lightning protection"), ("installation", "Installation, testing and commissioning"), ("transport", "Transportation and logistics"), ("net_metering", "Interconnection / metering / application"), ("taxes", "Taxes / duties / statutory costs"), ("other", "Other project costs")]:
        add(label, 1, "lot", bom_inputs.get(key, 0), "User-entered allowance/quotation")
    total_cost = sum(x["Line total (PKR)"] for x in bom)
    if total_cost <= 0:
        raise ValueError("Enter actual equipment and project costs to calculate financial returns.")

    years = int(p["project_life_years"])
    degradation = float(p["annual_degradation_pct"]) / 100
    import_escalation = float(p["import_escalation_pct"]) / 100
    export_escalation = float(p["export_escalation_pct"]) / 100
    om_year1 = float(p["annual_om_pkr"])
    om_escalation = float(p["om_escalation_pct"]) / 100
    discount = float(p["discount_rate_pct"]) / 100
    if years < 1 or years > 40:
        raise ValueError("Project life must be between 1 and 40 years.")
    if any(x < 0 for x in [degradation, import_escalation, export_escalation, om_year1, om_escalation, discount]):
        raise ValueError("Financial rates and O&M cannot be negative.")
    replacements = p.get("replacement_events", [])
    cashflows = [-total_cost]
    annual_rows = []
    cumulative = -total_cost
    payback = None
    npv = -total_cost
    for yr in range(1, years + 1):
        gen_factor = (1 - degradation) ** (yr - 1)
        imp_value = self_kwh * gen_factor * import_rate * (1 + import_escalation) ** (yr - 1)
        exp_value = export_kwh * gen_factor * export_rate * (1 + export_escalation) ** (yr - 1)
        demand_value = demand_savings * gen_factor * (1 + import_escalation) ** (yr - 1)
        om = om_year1 * (1 + om_escalation) ** (yr - 1)
        replacement = sum(float(e["cost_pkr"]) for e in replacements if int(e["year"]) == yr)
        net_cf = imp_value + exp_value + demand_value - om - replacement
        cashflows.append(net_cf)
        cumulative += net_cf
        npv += net_cf / ((1 + discount) ** yr)
        if payback is None and cumulative >= 0:
            prev = cumulative - net_cf
            payback = (yr - 1) + ((-prev / net_cf) if net_cf > 0 else 0)
        annual_rows.append({"Year": yr, "Energy savings (PKR)": round(imp_value + exp_value + demand_value), "O&M (PKR)": round(om), "Replacement (PKR)": round(replacement), "Net cash flow (PKR)": round(net_cf), "Cumulative cash flow (PKR)": round(cumulative)})
    total_net_benefit = sum(cashflows[1:]) - total_cost
    roi_pct = total_net_benefit / total_cost * 100
    irr = calculate_irr(cashflows)
    warnings = []
    if topology == "Off-Grid" and unserved_kwh > 0.5:
        warnings.append(f"Off-grid energy shortfall is approximately {unserved_kwh:,.0f} kWh/year. The selected PV/battery assumptions do not serve the full load; backup generator or more storage/generation may be required.")
    if not p.get("panel_model") or not p.get("inverter_model"):
        warnings.append("Exact panel/inverter model numbers were not supplied. Electrical string compatibility cannot be verified from brand and kW alone.")
    if not p.get("datasheet_complete", False):
        warnings.append("Manufacturer electrical specifications are incomplete. String voltage/current and MPPT compatibility have not been verified.")
    if battery_enabled and usable_battery_kwh + 1e-6 < float(p.get("critical_load_kw", 0)) * float(p.get("backup_hours", 0)):
        warnings.append("Selected battery bank usable energy is below the requested backup energy. Increase battery capacity or reduce the backup load/duration.")
    if p.get("roof_area_sqft", 0) and p.get("estimated_roof_area_sqft", 0) > p["roof_area_sqft"]:
        warnings.append("Estimated array footprint exceeds the entered usable roof area. Confirm dimensions, setbacks and row spacing.")
    if topology != "Off-Grid" and export_rate == 0 and export_kwh > 0:
        warnings.append("Export compensation is set to zero. Confirm the applicable interconnection/billing agreement.")
    return {
        "pv_capacity_kw": round(pv_kw, 3), "annual_generation_kwh": round(sum(monthly_generation)),
        "monthly_generation_kwh": [round(x) for x in monthly_generation], "monthly_load_kwh": [round(x) for x in monthly_load],
        "monthly_self_consumption_kwh": [round(x) for x in monthly_self], "monthly_export_kwh": [round(x) for x in monthly_export],
        "monthly_grid_import_kwh": [round(x) for x in monthly_import], "annual_self_consumed_kwh": round(self_kwh),
        "annual_export_kwh": round(export_kwh), "annual_grid_import_kwh": round(grid_import_kwh), "annual_unserved_kwh": round(unserved_kwh),
        "battery_usable_kwh": round(usable_battery_kwh, 2), "year1_savings_pkr": round(year1_savings), "year1_demand_savings_pkr": round(demand_savings),
        "total_project_cost_pkr": round(total_cost), "bom": bom, "annual_cashflow": annual_rows,
        "payback_years": round(payback, 2) if payback is not None else None, "roi_pct": round(roi_pct, 1),
        "npv_pkr": round(npv), "irr_pct": round(irr * 100, 2) if irr is not None else None,
        "cashflows": cashflows, "warnings": warnings, "project_life_years": years,
        "assumptions": {"performance_ratio": round(pr, 3), "shading_factor": round(shade_factor, 3), "bifacial_gain_pct": round(bifacial_gain * 100, 1), "battery_roundtrip_efficiency": battery_roundtrip, "one_equivalent_full_battery_cycle_per_day": True, "monthly_energy_balance_is_not_hourly_simulation": True},
    }


def validate_string_design(panel: dict[str, float], inverter: dict[str, float], module_count: int, strings_per_mppt: list[int], t_min_c: float, t_cell_max_c: float = 70.0) -> dict[str, Any]:
    """Conservative first-pass string check using supplied STC coefficients and inverter limits."""
    voc_cold = panel["voc"] * (1 + abs(panel["voc_temp_coeff_pct_c"]) / 100 * (25 - t_min_c))
    vmp_hot = panel["vmp"] * (1 + panel["vmp_temp_coeff_pct_c"] / 100 * (t_cell_max_c - 25))
    series_count = int(module_count)
    string_voc = series_count * voc_cold
    string_vmp_hot = series_count * vmp_hot
    parallel = max(strings_per_mppt or [0])
    operating_current_per_mppt = parallel * panel["imp"]
    short_circuit_current_per_mppt = parallel * panel["isc"]
    checks = {
        "cold_voc_within_max": string_voc <= inverter["max_dc_voltage"],
        "hot_vmp_above_mppt_min": string_vmp_hot >= inverter["mppt_min_voltage"],
        "hot_vmp_below_mppt_max": string_vmp_hot <= inverter["mppt_max_voltage"],
        "mppt_operating_current_within_limit": operating_current_per_mppt <= inverter["max_input_current_per_mppt"],
        "mppt_short_circuit_current_within_limit": short_circuit_current_per_mppt <= inverter["max_short_circuit_current_per_mppt"],
    }
    return {"cold_string_voc_v": round(string_voc, 1), "hot_string_vmp_v": round(string_vmp_hot, 1), "operating_current_per_mppt_a": round(operating_current_per_mppt, 2), "short_circuit_current_per_mppt_a": round(short_circuit_current_per_mppt, 2), "checks": checks, "all_pass": all(checks.values())}
