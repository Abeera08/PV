from __future__ import annotations
import math
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from calculations import MONTHS, compute_solar_estimate, validate_string_design, recommend_panel_count
from prompts import CITIES

st.set_page_config(page_title="Pakistan Solar PV Estimator", page_icon="☀️", layout="wide")
PANEL_BRANDS = ["JA Solar", "Jinko", "Yingli", "LONGi", "Canadian Solar", "Other"]
PANEL_WATTS = [580, 585, 610, 615, 620, 625, 700]
INVERTER_SIZES = {"Hybrid": [4, 6, 8, 10], "On-Grid": [10, 20, 100, 200, 300], "Off-Grid": [1, 2, 3, 4]}


def parse_replacements(raw: str) -> list[dict]:
    """Parse comma-separated year:cost entries, e.g. 10:250000, 15:180000."""
    events = []
    if not raw.strip():
        return events
    for part in raw.split(","):
        year, cost = part.strip().split(":", 1)
        y, c = int(year.strip()), float(cost.strip())
        if y < 1 or c < 0:
            raise ValueError("Replacement entries must use positive years and non-negative costs.")
        events.append({"year": y, "cost_pkr": c})
    return events


def money(x: float) -> str:
    return f"PKR {x:,.0f}"


def main() -> None:
    st.title("☀️ Pakistan Solar PV Estimator")
    st.caption("Preliminary engineering estimate • User-entered equipment specifications and prices • Itemized BOM and lifecycle cash flow")
    with st.sidebar:
        st.header("1. Project and load")
        sector = st.selectbox("Project sector", ["Residential", "Commercial", "Industrial"])
        topology = st.selectbox("System configuration", ["Hybrid", "On-Grid", "Off-Grid"])
        hybrid_mode = st.selectbox("Hybrid operating mode", ["Self-consumption / backup (no export)", "Grid export enabled (subject to approval)"], disabled=topology != "Hybrid") if topology == "Hybrid" else "Not applicable"
        export_enabled = topology == "On-Grid" or (topology == "Hybrid" and hybrid_mode.startswith("Grid export"))
        city = st.selectbox("Project city (irradiation default)", list(CITIES))
        psh = st.number_input("Average daily peak-sun-hours (verify for site)", 2.0, 8.0, float(CITIES[city]["psh"]), 0.1)
        phase = st.selectbox("Supply phase", ["Single-phase", "Three-phase"])
        sanctioned_kw = st.number_input("Sanctioned / approved load (kW)", 0.0, 10000.0, 10.0, 1.0)
        roof_area = st.number_input("Usable roof area (sq ft; 0 = not provided)", 0.0, 2_000_000.0, 0.0, 100.0)
        st.markdown("**Monthly electricity consumption (kWh)**")
        monthly_load = []
        default_monthly = 650.0
        for month in MONTHS:
            monthly_load.append(st.number_input(month, min_value=0.0, max_value=10_000_000.0, value=default_monthly, step=50.0, key=f"load_{month}"))
        daytime_share = st.slider("Share of load consumed during solar hours (%)", 0, 100, 45)

        st.header("2. PV module selection")
        panel_brand = st.selectbox("Panel brand", PANEL_BRANDS)
        panel_model = st.text_input("Exact panel model number", placeholder="Enter from datasheet")
        panel_watts = st.selectbox("Panel rated power (W)", PANEL_WATTS, index=3)
        panel_type = st.selectbox("Panel technology", ["Monofacial", "Bifacial"])
        bifacial_gain = st.slider("Verified bifacial rear-side gain (%)", 0, 30, 0, help="Leave at 0 unless you have a defensible site-specific rear-side gain estimate and suitable mounting/albedo conditions.") if panel_type == "Bifacial" else 0
        count_mode = st.radio("Panel quantity", ["Calculate from annual consumption", "Enter quantity"])
        annual_load = sum(monthly_load)
        base_pr = 1 - (8 + 8 + 3) / 100
        auto_count = max(1, math.ceil((annual_load / 365 / max(0.1, psh * base_pr)) * 1000 / panel_watts))
        panel_count = st.number_input("Number of panels", min_value=1, max_value=100000, value=auto_count if count_mode.startswith("Calculate") else 16, step=1, disabled=count_mode.startswith("Calculate"))
        panel_price = st.number_input("Panel unit price (PKR; current supplier quote)", min_value=0.0, value=0.0, step=1000.0)
        with st.expander("Panel electrical data (from exact datasheet)"):
            panel_voc = st.number_input("Voc (V)", 0.0, 200.0, 0.0, 0.1)
            panel_vmp = st.number_input("Vmp (V)", 0.0, 200.0, 0.0, 0.1)
            panel_isc = st.number_input("Isc (A)", 0.0, 50.0, 0.0, 0.01)
            panel_imp = st.number_input("Imp (A)", 0.0, 50.0, 0.0, 0.01)
            voc_coeff = st.number_input("Voc temperature coefficient (%/°C; negative value from datasheet)", -1.0, 0.0, 0.0, 0.01)
            vmp_coeff = st.number_input("Vmp temperature coefficient (%/°C; negative value from datasheet)", -1.0, 0.0, 0.0, 0.01)

        st.header("3. Inverter")
        inv_brand = st.text_input("Inverter brand", placeholder="Enter manufacturer")
        inverter_phase = st.selectbox("Inverter AC output phase", ["Single-phase", "Three-phase"])
        inv_model = st.text_input("Exact inverter model", placeholder="Enter exact model")
        allowed_sizes = INVERTER_SIZES[topology]
        inv_size_options = [str(x) for x in allowed_sizes] + ["Custom capacity"]
        inv_size_choice = st.selectbox(f"{topology} inverter capacity (kW)", inv_size_options)
        inverter_kw = st.number_input("Custom inverter capacity (kW)", 0.5, 10000.0, float(allowed_sizes[0]), 0.5) if inv_size_choice == "Custom capacity" else float(inv_size_choice)
        inverter_price = st.number_input("Inverter price (PKR; supplier quote)", min_value=0.0, value=0.0, step=5000.0)
        with st.expander("Inverter electrical data (from exact datasheet)"):
            inv_mppt_min = st.number_input("MPPT minimum voltage (V)", 0.0, 2000.0, 0.0, 1.0)
            inv_mppt_max = st.number_input("MPPT maximum voltage (V)", 0.0, 2000.0, 0.0, 1.0)
            inv_max_dc = st.number_input("Maximum DC input voltage (V)", 0.0, 2500.0, 0.0, 1.0)
            inv_mppt_count = st.number_input("Number of MPPTs", 0, 100, 0, 1)
            inv_max_current = st.number_input("Maximum operating input current per MPPT (A)", 0.0, 1000.0, 0.0, 0.1)
            inv_max_isc = st.number_input("Maximum short-circuit input current per MPPT (A)", 0.0, 2000.0, 0.0, 0.1)
            inv_battery_discharge_a = st.number_input("Maximum battery discharge current (A; hybrid/off-grid only)", 0.0, 5000.0, 0.0, 1.0)
            inv_max_pv_kw = st.number_input("Maximum recommended PV input power (kW)", 0.0, 10000.0, 0.0, 0.5)
            modules_per_string = st.number_input("Modules in series per string (your proposed layout)", 0, 100, 0, 1)
            parallel_strings_per_mppt = st.number_input("Parallel strings connected to the most-loaded MPPT", 0, 100, 0, 1)
            min_ambient = st.number_input("Minimum design ambient temperature (°C)", -30.0, 30.0, 5.0, 1.0)
            max_cell_temp = st.number_input("Maximum design cell temperature (°C)", 40.0, 90.0, 70.0, 1.0)

        st.header("4. Battery and backup")
        battery_enabled = topology in ("Hybrid", "Off-Grid") and st.checkbox("Include battery storage", value=(topology in ("Hybrid", "Off-Grid")))
        battery_module_count = 0
        battery_usable_kwh = 0.0
        battery_type = "None"; battery_ah = 0; battery_voltage = 0; battery_price = 0.0
        backup_hours = critical_kw = 0.0
        if battery_enabled:
            battery_type = st.selectbox("Battery type", ["Tall tubular", "Lithium"])
            battery_ah_options = [150, 200, 240] if battery_type == "Tall tubular" else [100, 200]
            battery_ah = st.selectbox("Battery capacity (Ah)", battery_ah_options)
            battery_voltage = 12 if battery_type == "Tall tubular" else 51.2
            st.caption(f"Nominal battery module voltage assumed: {battery_voltage:g} V. Confirm exact model datasheet.")
            bank_voltage = st.selectbox("Battery bank DC voltage (V)", [24, 48] if battery_type == "Tall tubular" else [51.2])
            dod_pct = st.slider("Design depth of discharge (%)", 20, 95, 50 if battery_type == "Tall tubular" else 80)
            battery_eff = st.slider("Battery discharge-path efficiency (%)", 70, 100, 85 if battery_type == "Tall tubular" else 95)
            battery_roundtrip = st.slider("Battery round-trip efficiency (%)", 70, 100, 80 if battery_type == "Tall tubular" else 92)
            backup_hours = st.number_input("Required backup duration (hours)", 0.5, 48.0, 4.0, 0.5)
            critical_kw = st.number_input("Critical load during backup (kW)", 0.1, 10000.0, 2.0, 0.1)
            parallel_mode = st.radio("Battery quantity", ["Auto-size from backup requirement", "Enter number of modules"])
            series_modules = max(1, round(bank_voltage / battery_voltage))
            if abs(series_modules * battery_voltage - bank_voltage) > 0.2:
                st.warning("Selected module voltage does not form the selected bank voltage exactly. Review battery architecture.")
            per_string_usable = bank_voltage * battery_ah / 1000 * dod_pct / 100 * battery_eff / 100
            required_usable = critical_kw * backup_hours
            auto_parallel = max(1, math.ceil(required_usable / max(0.01, per_string_usable)))
            if parallel_mode.startswith("Auto"):
                parallel_strings = auto_parallel
                battery_module_count = series_modules * parallel_strings
                st.caption(f"Suggested bank: {parallel_strings} parallel string(s), {battery_module_count} modules total.")
            else:
                battery_module_count = st.number_input("Total battery modules", min_value=series_modules, max_value=10000, value=series_modules, step=series_modules)
                parallel_strings = int(battery_module_count) // series_modules
            battery_usable_kwh = parallel_strings * per_string_usable
            battery_price = st.number_input("Battery unit price (PKR per module)", min_value=0.0, value=0.0, step=1000.0)
            battery_bms_current = st.number_input("Battery continuous discharge current per parallel string (A; datasheet)", 0.0, 2000.0, 0.0, 1.0)
            battery_unit_price = battery_price
            st.caption(f"Estimated nominal bank energy: {parallel_strings * bank_voltage * battery_ah / 1000:.2f} kWh | usable energy: {battery_usable_kwh:.2f} kWh")
        else:
            dod_pct = battery_eff = 0
            battery_roundtrip = 90
            bank_voltage = 0
            battery_unit_price = 0.0
            battery_bms_current = 0.0

        st.header("5. Site performance assumptions")
        soiling_loss = st.slider("Soiling loss (%)", 0, 30, 8)
        temperature_loss = st.slider("Temperature loss (%)", 0, 30, 8)
        other_loss = st.slider("Other system losses (%)", 0, 30, 3)
        shading_loss = st.slider("Additional shading loss (%)", 0, 80, 0)

        st.header("6. Electricity tariff")
        import_label = "Avoided alternative energy cost (PKR/kWh)" if topology == "Off-Grid" else "Avoidable grid energy rate (PKR/kWh)"
        import_tariff = st.number_input(import_label, 0.0, 500.0, 45.0, 0.5, help="Use the marginal variable energy cost avoided. Do not include fixed charges that remain payable. For off-grid, use the displaced generator/alternative supply cost.")
        export_rate = st.number_input("Export compensation rate (PKR/kWh)", 0.0, 500.0, 0.0, 0.5, disabled=not export_enabled)
        st.caption("Enter the rate applicable to this connection/agreement. Do not assume a universal national export tariff.")

        st.header("7. Detailed BOM prices")
        bom_costs = {}
        for key, label in [("structure", "Mounting structure total"), ("dc_cable", "DC cables/connectors total"), ("ac_cable", "AC cables total"), ("dc_protection", "DC protection/DCDB total"), ("ac_protection", "AC protection/ACDB total"), ("earthing", "Earthing/lightning protection total"), ("installation", "Labour/testing/commissioning total"), ("transport", "Transportation total"), ("net_metering", "Interconnection/metering/approval total"), ("taxes", "Taxes/duties/other statutory costs"), ("other", "Other costs total")]:
            bom_costs[key] = st.number_input(label + " (PKR)", min_value=0.0, value=0.0, step=5000.0, key=f"bom_{key}")

        st.header("8. Financial assumptions")
        project_years = st.slider("Project evaluation period (years)", 5, 30, 25)
        degradation = st.number_input("Annual PV degradation (%)", 0.0, 2.0, 0.5, 0.1)
        import_esc = st.number_input("Import tariff escalation (%/year)", 0.0, 25.0, 5.0, 0.5)
        export_esc = st.number_input("Export rate escalation (%/year)", 0.0, 25.0, 0.0, 0.5)
        annual_om = st.number_input("Year-1 annual O&M cost (PKR)", 0.0, 100_000_000.0, 0.0, 5000.0)
        annual_demand_savings = st.number_input("Verified annual demand-charge savings (PKR; enter 0 if not proven)", 0.0, 100_000_000.0, 0.0, 5000.0, help="Only enter savings demonstrated by interval-load analysis and the applicable tariff. Do not estimate this from PV capacity alone.")
        om_esc = st.number_input("O&M escalation (%/year)", 0.0, 25.0, 3.0, 0.5)
        discount_rate = st.number_input("Discount rate for NPV (%)", 0.0, 40.0, 12.0, 0.5)
        replacement_text = st.text_input("Replacement events (year:total PKR; comma-separated)", placeholder="e.g. 10:350000, 15:180000")
        generate = st.button("Calculate system, BOM and financials", type="primary", use_container_width=True)

    if not generate and "result" not in st.session_state:
        st.info("Complete the project inputs in the sidebar, then calculate the estimate.")
        return
    if generate:
        try:
            replacements = parse_replacements(replacement_text)
            if count_mode.startswith("Calculate"):
                panel_count = recommend_panel_count(annual_load, psh, panel_watts, soiling_loss, temperature_loss, other_loss, shading_loss, bifacial_gain)
            if battery_enabled and int(battery_module_count) % int(series_modules) != 0:
                raise ValueError(f"Battery module quantity must be a multiple of {series_modules} modules per series string for the selected bank voltage.")
            params = {
                "sector": sector, "topology": topology, "export_enabled": export_enabled, "monthly_consumption_kwh": monthly_load,
                "peak_sun_hours": psh, "panel_watts": panel_watts, "panel_count": int(panel_count),
                "panel_brand": panel_brand, "panel_model": panel_model, "panel_type": panel_type,
                "panel_unit_price_pkr": panel_price, "bifacial_gain_pct": bifacial_gain, "inverter_brand": inv_brand or "Unspecified", "inverter_model": inv_model,
                "inverter_kw": inverter_kw, "inverter_price_pkr": inverter_price,
                "battery_enabled": battery_enabled, "battery_usable_kwh": battery_usable_kwh,
                "battery_module_count": int(battery_module_count), "battery_type": battery_type,
                "battery_ah": battery_ah, "battery_module_voltage": battery_voltage,
                "battery_unit_price_pkr": battery_unit_price, "battery_roundtrip_efficiency_pct": battery_roundtrip,
                "battery_bms_discharge_current_a": battery_bms_current, "critical_load_kw": critical_kw, "backup_hours": backup_hours,
                "daytime_load_share_pct": daytime_share, "soiling_loss_pct": soiling_loss,
                "temperature_loss_pct": temperature_loss, "other_system_loss_pct": other_loss,
                "shading_loss_pct": shading_loss, "import_tariff_pkr_kwh": import_tariff,
                "export_rate_pkr_kwh": export_rate, "bom_costs": bom_costs,
                "project_life_years": project_years, "annual_degradation_pct": degradation,
                "import_escalation_pct": import_esc, "export_escalation_pct": export_esc,
                "annual_om_pkr": annual_om, "annual_demand_charge_savings_pkr": annual_demand_savings, "om_escalation_pct": om_esc,
                "discount_rate_pct": discount_rate, "replacement_events": replacements,
                "roof_area_sqft": roof_area, "estimated_roof_area_sqft": int(panel_count) * 30 * 2.0,
                "sanctioned_load_kw": sanctioned_kw, "phase": phase,
                "datasheet_complete": all(x > 0 for x in [panel_voc, panel_vmp, panel_isc, panel_imp, inv_mppt_min, inv_mppt_max, inv_max_dc, inv_mppt_count, inv_max_current, inv_max_isc, inv_max_pv_kw, modules_per_string, parallel_strings_per_mppt]) and voc_coeff < 0 and vmp_coeff < 0,
            }
            result = compute_solar_estimate(params)
            if battery_enabled and battery_bms_current > 0 and parallel_strings * battery_bms_current < critical_kw * 1000 / max(1.0, bank_voltage * 0.95):
                result["warnings"].append("Battery BMS continuous discharge-current capability is below the estimated DC current required by the critical load.")
            if topology != "Off-Grid" and inverter_phase != phase:
                result["warnings"].append("Inverter AC output phase does not match the entered site supply phase. Confirm a compliant connection arrangement before proceeding.")
            if int(panel_count) % max(1, int(modules_per_string)) != 0 and modules_per_string > 0:
                result["warnings"].append("Panel quantity is not an exact multiple of modules per string. Review the string layout and module allocation.")
            if battery_enabled and inv_battery_discharge_a > 0 and inv_battery_discharge_a < critical_kw * 1000 / max(1.0, bank_voltage * 0.95):
                result["warnings"].append("Inverter battery discharge-current limit is below the estimated DC current required by the critical load.")
            result["input_summary"] = {"city": city, "sector": sector, "topology": topology, "phase": phase, "sanctioned_kw": sanctioned_kw, "panel_brand": panel_brand, "panel_model": panel_model, "panel_watts": panel_watts, "panel_type": panel_type, "inverter_brand": inv_brand, "inverter_model": inv_model, "inverter_kw": inverter_kw, "inverter_phase": inverter_phase, "hybrid_mode": hybrid_mode}
            string_result = None
            if params["datasheet_complete"] and int(panel_count) > 0:
                # Initial conservative single-string check only. Full MPPT allocation requires exact wiring topology.
                series = int(modules_per_string)
                if series <= 1000:
                    string_result = validate_string_design(
                        {"voc": panel_voc, "vmp": panel_vmp, "isc": panel_isc, "imp": panel_imp, "voc_temp_coeff_pct_c": voc_coeff, "vmp_temp_coeff_pct_c": vmp_coeff},
                        {"max_dc_voltage": inv_max_dc, "mppt_min_voltage": inv_mppt_min, "mppt_max_voltage": inv_mppt_max, "max_input_current_per_mppt": inv_max_current, "max_short_circuit_current_per_mppt": inv_max_isc},
                        series, [int(parallel_strings_per_mppt)], min_ambient, max_cell_temp)
            st.session_state["result"] = result
            st.session_state["string_result"] = string_result
        except Exception as exc:
            st.error(f"Could not calculate estimate: {exc}")
            return

    data = st.session_state["result"]
    summary = data["input_summary"]
    topology = summary["topology"]
    st.caption(f"{summary['city']} • {summary['sector']} • {topology} • {data['pv_capacity_kw']:.2f} kWp DC")
    warnings = data["warnings"][:]
    if data["total_project_cost_pkr"] and any(row["Unit price (PKR)"] == 0 for row in data["bom"]):
        warnings.append("One or more BOM prices are zero. The total project cost is incomplete and financial results are not decision-grade.")
    if sanctioned_kw > 0 and data["pv_capacity_kw"] > sanctioned_kw:
        warnings.append("Selected PV DC capacity exceeds the entered sanctioned/approved load. Confirm current utility and regulatory limits; no automatic legal cap has been applied.")
    if data["pv_capacity_kw"] / max(0.1, summary.get("inverter_kw", 1)) > 1.5:
        warnings.append("PV DC-to-inverter AC ratio exceeds 1.50. Confirm the inverter manufacturer's permitted PV oversizing and clipping behavior.")
    if data["pv_capacity_kw"] / max(0.1, summary.get("inverter_kw", 1)) < 0.8:
        warnings.append("PV DC-to-inverter AC ratio is below 0.80. Confirm inverter loading and economics.")
    if data["pv_capacity_kw"] > inv_max_pv_kw > 0:
        warnings.append("Selected PV array exceeds the inverter's entered maximum recommended PV input power.")
    for warning in warnings:
        st.warning(warning)
    st.info("Generation and self-consumption use monthly energy buckets and an assumed daytime-load share. This is not an hourly simulation or bankable PVSyst/PV*SOL yield study. Results depend on the accuracy of user-entered data.")

    a, b, c, d, e = st.columns(5)
    a.metric("PV array", f"{data['pv_capacity_kw']:.2f} kWp")
    b.metric("Annual generation", f"{data['annual_generation_kwh']:,.0f} kWh")
    c.metric("Project cost", money(data["total_project_cost_pkr"]))
    d.metric("Simple payback", f"{data['payback_years']:.1f} years" if data["payback_years"] is not None else "Not reached")
    e.metric(f"ROI ({data['project_life_years']} years)", f"{data['roi_pct']:.1f}%")
    st.metric("NPV", money(data["npv_pkr"]))
    if data["irr_pct"] is not None:
        st.metric("Project IRR", f"{data['irr_pct']:.2f}%")
    tabs = st.tabs(["Energy & financials", "Itemized BOM", "Technical checks", "Cash flow"])
    with tabs[0]:
        months = MONTHS
        fig = go.Figure()
        fig.add_bar(x=months, y=data["monthly_generation_kwh"], name="PV generation")
        fig.add_scatter(x=months, y=data["monthly_load_kwh"], name="Consumption", mode="lines+markers")
        fig.update_layout(title="Estimated monthly generation vs. consumption", yaxis_title="kWh", barmode="group")
        st.plotly_chart(fig, use_container_width=True)
        x, y, z = st.columns(3)
        x.metric("Self-consumed PV", f"{data['annual_self_consumed_kwh']:,.0f} kWh/yr")
        y.metric("Grid export", f"{data['annual_export_kwh']:,.0f} kWh/yr")
        z.metric("Grid import / off-grid shortfall", f"{data['annual_grid_import_kwh']:,.0f} kWh/yr")
        if topology == "Off-Grid":
            st.metric("Unserved energy estimate", f"{data['annual_unserved_kwh']:,.0f} kWh/yr")
    with tabs[1]:
        bom_df = pd.DataFrame(data["bom"])
        st.dataframe(bom_df, use_container_width=True, hide_index=True)
        st.metric("Total itemized BOM", money(data["total_project_cost_pkr"]))
        st.download_button("Download BOM CSV", bom_df.to_csv(index=False).encode("utf-8-sig"), "solar_bom.csv", "text/csv")
    with tabs[2]:
        st.write(f"**Selected panel:** {summary['panel_brand']} {summary['panel_model'] or '(model not entered)'} • {summary['panel_watts']} W • {summary['panel_type']}")
        st.write(f"**Selected inverter:** {summary['inverter_brand'] or '(brand not entered)'} {summary['inverter_model'] or '(model not entered)'} • {summary['inverter_kw']:g} kW • {topology} • {summary['inverter_phase']}")
        st.write(f"**Battery usable energy:** {data['battery_usable_kwh']:.2f} kWh")
        st.write(f"**PV DC / inverter AC ratio:** {data['pv_capacity_kw'] / inverter_kw:.2f}")
        st.write("Enter exact datasheet values in the sidebar to enable preliminary electrical checks. The current string check is deliberately conservative and does not replace complete multi-string/MPPT allocation, protection coordination, cable sizing or utility approval.")
        if st.session_state.get("string_result"):
            sr = st.session_state["string_result"]
            st.write(f"Cold string Voc: {sr['cold_string_voc_v']} V | Hot string Vmp: {sr['hot_string_vmp_v']} V | Operating current: {sr['operating_current_per_mppt_a']} A | Short-circuit current: {sr['short_circuit_current_per_mppt_a']} A")
            for key, passed in sr["checks"].items():
                (st.success if passed else st.error)(f"{key.replace('_', ' ').title()}: {'PASS' if passed else 'FAIL'}")
        else:
            st.warning("Electrical string compatibility not verified: complete datasheet fields are missing.")
    with tabs[3]:
        cf = pd.DataFrame(data["annual_cashflow"])
        st.dataframe(cf, use_container_width=True, hide_index=True)
        fig_cf = go.Figure(go.Scatter(x=[0] + list(range(1, len(cf) + 1)), y=[-data['total_project_cost_pkr']] + cf["Cumulative cash flow (PKR)"].tolist(), mode="lines+markers"))
        fig_cf.add_hline(y=0, line_dash="dash")
        fig_cf.update_layout(title="Cumulative project cash flow", xaxis_title="Year", yaxis_title="PKR")
        st.plotly_chart(fig_cf, use_container_width=True)
        st.download_button("Download cash flow CSV", cf.to_csv(index=False).encode("utf-8-sig"), "solar_cashflow.csv", "text/csv")

if __name__ == "__main__":
    main()
