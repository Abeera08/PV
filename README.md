# Pakistan Solar PV Estimator

A Streamlit application for preliminary residential, commercial and industrial PV estimates in Pakistan. Users enter their actual equipment choices, datasheet values, supplier prices, project costs, load data and financial assumptions.

## What it calculates
- PV DC capacity from the selected module rating and quantity.
- Monthly generation using user-entered average daily peak-sun-hours, an indicative seasonal distribution and explicit loss assumptions.
- Monthly energy balance using monthly consumption and the user's daytime-load share. Optional battery storage is represented by a monthly energy-bucket approximation.
- Itemized BOM using user-entered prices; no invented live market prices are embedded.
- Simple payback, project-life ROI, NPV, IRR and year-by-year cash flow, including user-entered O&M and replacement events.
- First-pass string voltage/current checks when exact panel and inverter datasheet fields are entered.

## Local setup
```bash
pip install -r requirements.txt
streamlit run app.py
```

## GitHub / Streamlit Community Cloud
1. Upload `app.py`, `calculations.py`, `prompts.py`, `requirements.txt`, and `README.md` to the repository root.
2. In Streamlit Community Cloud, set the app entry point to `app.py`.
3. No API key, database or secrets are required for the estimator.

## Important engineering and financial limitations
This is a preliminary estimator, not a construction-ready design, PVSyst simulation, utility interconnection study, or guaranteed quotation. Monthly generation is based on a generic seasonal profile around the user-entered annual-average PSH. Replace it with verified monthly irradiation data for the actual coordinates, tilt and azimuth for a serious proposal.

The energy allocation is monthly, not hourly or 15-minute interval simulation. The daytime-load share is a user approximation. Battery dispatch is simplified and assumes at most one equivalent full usable-energy cycle per day; it does not model detailed inverter/BMS power limits, SOC windows, degradation, temperature, round-trip charge/discharge behavior by time step, generator dispatch, or outage chronology. Off-grid unmet energy is shown as a warning, not silently counted as served.

Electrical string checking is only a first-pass single-string check and must not be treated as a final string design. A proper design must allocate strings across each MPPT and verify exact manufacturer limits, cold Voc, hot Vmp, operating/input current, short-circuit current, DC/AC ratio, phase, grid code, cable ampacity/voltage drop, protection coordination, earthing, structural loads and local utility requirements. Do not use the generated estimate as approval or installation documentation.

Financial outputs are only as reliable as the inputs. Enter the marginal variable import rate actually avoided by solar; do not include fixed charges that remain payable. Enter the export compensation rate applicable to the customer's actual agreement and connection date; do not assume one universal tariff. Add taxes, financing costs, demand charges, tariff slabs, O&M, replacement and other costs where relevant. ROI is defined as (sum of undiscounted operating cash flows over project life minus initial project cost) / initial project cost. NPV discounts operating cash flows at the entered discount rate. IRR is calculated from initial investment and annual net cash flows.

No product price, tariff, panel electrical specification, inverter specification, warranty or regulation is asserted as current by this app. Obtain current supplier quotations, manufacturer datasheets and applicable utility/regulatory rules before issuing a customer quotation.

## Basic calculation tests
```bash
python -m unittest -v
```
The test suite checks calculation outputs, off-grid unmet-energy reporting, IRR calculation, auto module count and a sample string-voltage/current check. It does not validate the Streamlit browser UI or certify an engineering design.
