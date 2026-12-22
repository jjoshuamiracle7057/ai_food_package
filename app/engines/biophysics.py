"""Biophysical mass-transfer solvers: GAB isotherms, Labuza shelf life, Arrhenius scaling,
Michaelis-Menten Fickian MAP micro-perforation design, and series-resistance laminates."""
import math
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
from scipy.optimize import brentq

R_GAS_J = 8.314462618  # J / (mol * K)


def saturation_vapor_pressure_kpa(temp_c: float) -> float:
    """Magnus-Tetens saturation vapor pressure of water (kPa)."""
    return 0.61078 * math.exp((17.27 * temp_c) / (temp_c + 237.3))


def arrhenius_scale(
    value_at_t0: float,
    ea_kj_mol: float,
    t0_c: float,
    t_c: float,
) -> float:
    """Scale permeability or metabolic rate from reference t0_c to target t_c."""
    t0_k = t0_c + 273.15
    t_k = t_c + 273.15
    ea_j = ea_kj_mol * 1000.0
    exponent = (ea_j / R_GAS_J) * ((1.0 / t0_k) - (1.0 / t_k))
    # Guard extreme numerical overflow
    exponent = max(-10.0, min(10.0, exponent))
    return value_at_t0 * math.exp(exponent)


def gab_equilibrium_moisture(aw: float, m0: float, cg: float, kg: float) -> float:
    """Guggenheim-Anderson-de Boer (GAB) isotherm: equilibrium moisture (g/g dry solid)."""
    aw = max(1e-4, min(0.98, aw))
    denom = (1.0 - kg * aw) * (1.0 - kg * aw + cg * kg * aw)
    if denom <= 1e-9:
        denom = 1e-9
    return (m0 * cg * kg * aw) / denom


def gab_aw_from_moisture(m: float, m0: float, cg: float, kg: float) -> float:
    """Invert GAB isotherm numerically to get internal water activity aw(m)."""
    if m <= 0.0:
        return 0.01
    max_m = gab_equilibrium_moisture(0.97, m0, cg, kg)
    if m >= max_m:
        return 0.97

    def residual(aw: float) -> float:
        return gab_equilibrium_moisture(aw, m0, cg, kg) - m

    return float(brentq(residual, 1e-4, 0.97, xtol=1e-5))


def generate_gab_curve(m0: float, cg: float, kg: float) -> List[Dict[str, float]]:
    """Generate GAB moisture sorption isotherm points for visualization."""
    points = []
    for aw_pct in range(5, 95, 5):
        aw = aw_pct / 100.0
        m = gab_equilibrium_moisture(aw, m0, cg, kg)
        points.append({"aw": round(aw, 2), "moisture_db": round(m, 4)})
    return points


def compute_series_laminate_properties(
    layers: List[Any],
    storage_temp_c: float,
    external_rh_pct: float,
) -> Dict[str, Any]:
    """Compute composite WVTR, OTR, CO2TR, N2TR, thickness, mass/m2, tensile & sealability
    via series-resistance model with humidity-sensitivity checks."""
    if not layers:
        raise ValueError("At least one polymer layer is required.")

    inv_wvtr = 0.0
    inv_otr = 0.0
    inv_co2 = 0.0
    inv_n2 = 0.0

    total_thickness_um = 0.0
    areal_mass_g_m2 = 0.0
    max_tensile = 0.0
    min_elongation = 1e9
    humidity_warnings: List[str] = []

    layer_codes = [l.code for l in layers]
    has_outer_hydrophobic = layers[0].code.startswith(("BOPP", "LDPE", "LLDPE", "HDPE", "MDOPE", "CPP", "BOPET"))
    has_inner_hydrophobic = layers[-1].code.startswith(("LDPE", "LLDPE", "CPP", "HDPE"))

    for idx, layer in enumerate(layers):
        wvtr_i = max(layer.wvtr_g_m2_day, 1e-3)
        otr_i = max(layer.otr_cc_m2_day, 1e-3)

        # Apply RH penalty if a humidity-sensitive layer (PA, EVOH, PLA, PBAT) is exposed to >70% RH
        if layer.humidity_sensitive_barrier and external_rh_pct > 70.0:
            is_buried = (0 < idx < len(layers) - 1) and has_outer_hydrophobic and has_inner_hydrophobic
            if is_buried:
                rh_factor = 1.35  # mild derating even when buried
            else:
                rh_factor = 1.0 + ((external_rh_pct - 70.0) / 10.0) * 1.4
                humidity_warnings.append(
                    f"{layer.name} loses gas barrier at {external_rh_pct:.0f}% RH without dual hydrophobic skins."
                )
            otr_i *= rh_factor

        co2_i = layer.co2_tr_cc_m2_day if layer.co2_tr_cc_m2_day else otr_i * 4.0
        n2_i = layer.n2_tr_cc_m2_day if layer.n2_tr_cc_m2_day else otr_i * 0.3

        inv_wvtr += 1.0 / wvtr_i
        inv_otr += 1.0 / otr_i
        inv_co2 += 1.0 / max(co2_i, 1e-3)
        inv_n2 += 1.0 / max(n2_i, 1e-3)

        total_thickness_um += layer.thickness_um
        # mass (g/m2) = thickness (um) * density (g/cm3)
        areal_mass_g_m2 += layer.thickness_um * layer.density_g_m2_equiv if hasattr(layer, "density_g_m2_equiv") else layer.thickness_um * layer.density_g_cm3
        max_tensile = max(max_tensile, layer.tensile_mpa)
        min_elongation = min(min_elongation, layer.elongation_pct)

    wvtr_23_38 = 1.0 / inv_wvtr
    otr_23 = 1.0 / inv_otr
    co2_23 = 1.0 / inv_co2
    n2_23 = 1.0 / inv_n2

    # Arrhenius scale from standard ASTM measurement T (23C for OTR, 38C for WVTR)
    otr_at_storage = arrhenius_scale(otr_23, 38.0, 23.0, storage_temp_c)
    wvtr_at_storage = arrhenius_scale(wvtr_23_38, 42.0, 38.0, storage_temp_c)

    inner_layer = layers[-1]
    outer_layer = layers[0]
    blocks_light = any(l.blocks_light for l in layers)
    transparent = all(l.transparent for l in layers)

    return {
        "layer_codes": layer_codes,
        "wvtr_std_g_m2_day": round(wvtr_23_38, 3),
        "otr_std_cc_m2_day": round(otr_23, 3),
        "co2_tr_std_cc_m2_day": round(co2_23, 2),
        "n2_tr_std_cc_m2_day": round(n2_23, 2),
        "wvtr_at_storage_g_m2_day": round(wvtr_at_storage, 3),
        "otr_at_storage_cc_m2_day": round(otr_at_storage, 3),
        "total_thickness_um": round(total_thickness_um, 1),
        "areal_mass_g_m2": round(areal_mass_g_m2, 2),
        "peak_tensile_mpa": round(max_tensile, 1),
        "min_elongation_pct": round(min_elongation, 1),
        "heat_sealable": inner_layer.heat_sealable,
        "seal_temp_c": inner_layer.seal_temp_c,
        "outer_web": outer_layer.name,
        "inner_sealant": inner_layer.name,
        "blocks_light": blocks_light,
        "transparent": transparent,
        "max_service_temp_c": min(l.max_service_temp_c for l in layers),
        "min_service_temp_c": max(l.min_service_temp_c for l in layers),
        "humidity_warnings": humidity_warnings,
    }


def solve_dry_food_shelf_life(
    commodity: Any,
    laminate_props: Dict[str, Any],
    storage_temp_c: float,
    external_rh_pct: float,
    pack_mass_kg: float,
    surface_area_m2: float,
    desired_shelf_life_days: int,
    override_mi: Optional[float] = None,
    override_mc: Optional[float] = None,
    override_aw_i: Optional[float] = None,
    override_aw_c: Optional[float] = None,
) -> Dict[str, Any]:
    """Solve Labuza moisture permeation ODE + oxygen kinetics to determine predicted shelf life
    and back-calculate WVTR_max and OTR_max for the desired shelf life."""
    m0 = commodity.gab_m0 or 0.05
    cg = commodity.gab_cg or 15.0
    kg = commodity.gab_kg or 0.78

    aw_i = override_aw_i if override_aw_i is not None else commodity.initial_aw
    aw_c = override_aw_c if override_aw_c is not None else commodity.critical_aw
    m_i = override_mi if override_mi is not None else gab_equilibrium_moisture(aw_i, m0, cg, kg)
    m_c = override_mc if override_mc is not None else gab_equilibrium_moisture(aw_c, m0, cg, kg)
    if m_c <= m_i:
        m_c = m_i + 0.02

    dry_solid_g = pack_mass_kg * 1000.0 / (1.0 + m_i)
    aw_ext = max(0.10, min(0.98, external_rh_pct / 100.0))

    # Vapor pressure driving force scaling relative to standard WVTR test (38C, 90% RH)
    p0_storage = saturation_vapor_pressure_kpa(storage_temp_c)
    p0_std = saturation_vapor_pressure_kpa(38.0)
    vp_ratio = p0_storage / (0.90 * p0_std)

    # Piecewise numerical integration of Labuza equation:
    # dm/dt = (WVTR_std * arrhenius_factor * A / Ws) * (p0(T) / (0.90 * p0(38C))) * (aw_ext - aw_int(m))
    wvtr_eff = arrhenius_scale(laminate_props["wvtr_std_g_m2_day"], commodity.ea_permeation_kj_mol, 38.0, storage_temp_c)
    # Note: p0(T) temperature effect is already captured cleanly via Clausius-Clapeyron + polymer Ea;
    # keep polymer Ea ~22 kJ/mol when combined with explicit p0(T) so total Q10 stays realistic (2.0-2.8x per 10C)
    wvtr_poly = arrhenius_scale(laminate_props["wvtr_std_g_m2_day"], 24.0, 38.0, storage_temp_c)

    if aw_ext <= aw_i:
        # External air is drier than initial product -> moisture won't exceed critical aw via ingress
        moisture_shelf_life_days = 1500.0
        wvtr_max_req = 50.0
    else:
        n_steps = 120
        dm = (m_c - m_i) / n_steps
        integral_time_unit_wvtr = 0.0
        for step in range(n_steps):
            m_mid = m_i + (step + 0.5) * dm
            aw_mid = gab_aw_from_moisture(m_mid, m0, cg, kg)
            driving = aw_ext - aw_mid
            if driving <= 0.005:
                # Equilibrium reached below critical moisture
                integral_time_unit_wvtr += 1e6
                break
            rate_per_unit_wvtr = (surface_area_m2 / dry_solid_g) * vp_ratio * driving
            integral_time_unit_wvtr += dm / max(rate_per_unit_wvtr, 1e-12)

        # Convert unit-WVTR integral into days for this laminate and invert for WVTR_max
        moisture_shelf_life_days = min(2000.0, integral_time_unit_wvtr / max(wvtr_poly, 1e-4))
        # Back-calculate max allowable WVTR at 38C/90%RH to meet desired_shelf_life_days
        arrhenius_ratio = wvtr_poly / max(laminate_props["wvtr_std_g_m2_day"], 1e-6)
        wvtr_max_req = integral_time_unit_wvtr / max(desired_shelf_life_days * arrhenius_ratio, 1e-6)

    # Oxygen / Oxidation shelf-life model
    target_otr_std = commodity.max_otr_target or 20.0
    # Scale commodity oxidation rate by Arrhenius Q10 (~2.2x per 10C from 25C)
    ox_accel = arrhenius_scale(1.0, 42.0, 25.0, storage_temp_c)
    otr_max_req = target_otr_std / max(ox_accel * (desired_shelf_life_days / max(commodity.default_shelf_life_days, 1)), 0.25)
    # Predicted O2-limited shelf life
    otr_ratio = target_otr_std / max(laminate_props["otr_std_cc_m2_day"] * ox_accel, 1e-4)
    ox_shelf_life_days = min(2000.0, commodity.default_shelf_life_days * otr_ratio)

    # Light penalty if fat-rich or light-sensitive and film is transparent
    if commodity.light_sensitive and not laminate_props["blocks_light"]:
        ox_shelf_life_days *= 0.65

    predicted_days = round(min(moisture_shelf_life_days, ox_shelf_life_days), 1)
    limiting_mode = "moisture_ingress" if moisture_shelf_life_days <= ox_shelf_life_days else "lipid_oxidation_or_aroma"

    # Arrhenius decay curve (15C to 45C) for researcher workbench
    arrhenius_curve = []
    for t_c in [15, 20, 25, 30, 35, 40, 45]:
        p0_t = saturation_vapor_pressure_kpa(t_c) / (0.90 * p0_std)
        w_t = arrhenius_scale(laminate_props["wvtr_std_g_m2_day"], 24.0, 38.0, t_c)
        ox_t = arrhenius_scale(1.0, 42.0, 25.0, t_c)
        if aw_ext > aw_i and 'integral_time_unit_wvtr' in locals() and integral_time_unit_wvtr < 1e5:
            m_days = min(2000.0, (integral_time_unit_wvtr * vp_ratio / max(p0_t, 1e-4)) / max(w_t, 1e-4))
        else:
            m_days = 1500.0
        o_days = min(2000.0, commodity.default_shelf_life_days * (target_otr_std / max(laminate_props["otr_std_cc_m2_day"] * ox_t, 1e-4)))
        if commodity.light_sensitive and not laminate_props["blocks_light"]:
            o_days *= 0.65
        arrhenius_curve.append({"temp_c": t_c, "predicted_days": round(min(m_days, o_days), 1)})

    return {
        "predicted_shelf_life_days": predicted_days,
        "moisture_limited_days": round(moisture_shelf_life_days, 1),
        "oxidation_limited_days": round(ox_shelf_life_days, 1),
        "limiting_degradation_mode": limiting_mode,
        "wvtr_max_allowed_g_m2_day": round(min(500.0, wvtr_max_req), 2),
        "otr_max_allowed_cc_m2_day": round(min(5000.0, otr_max_req), 2),
        "initial_moisture_db": round(m_i, 4),
        "critical_moisture_db": round(m_c, 4),
        "gab_isotherm": generate_gab_curve(m0, cg, kg),
        "arrhenius_decay_curve": arrhenius_curve,
    }


def solve_map_fresh_produce(
    commodity: Any,
    laminate_props: Dict[str, Any],
    storage_temp_c: float,
    pack_mass_kg: float,
    surface_area_m2: float,
    perforation_diameter_um: float,
    desired_shelf_life_days: int,
    override_resp_rate: Optional[float] = None,
) -> Dict[str, Any]:
    """Michaelis-Menten + Fickian micro-perforation MAP solver for fresh produce."""
    # Reference respiration rate (mg CO2 / kg / h)
    if override_resp_rate is not None:
        r_co2_ref = override_resp_rate
        t_ref = storage_temp_c
    else:
        if storage_temp_c <= 14.0 and commodity.resp_rate_10c_mg_kg_h:
            r_co2_ref = commodity.resp_rate_10c_mg_kg_h
            t_ref = 10.0
        else:
            r_co2_ref = commodity.resp_rate_20c_mg_kg_h or 50.0
            t_ref = 20.0

    # Arrhenius temperature scaling for respiration (Ea ~ 52 kJ/mol typical produce Q10 ~ 2.1)
    r_co2_mg_kg_h = arrhenius_scale(r_co2_ref, 52.0, t_ref, storage_temp_c)
    rq = commodity.rq_ratio or 1.0
    vital_heat_kcal_mt_day = 61.2 * r_co2_mg_kg_h

    # Convert mg CO2 / kg / h -> mol O2 / kg / s
    # M_CO2 = 44.01 g/mol -> mg to mol = 1e-3 / 44.01
    r_co2_mol_kg_s = (r_co2_mg_kg_h * 1e-3 / 44.01) / 3600.0
    r_o2_mol_kg_s_air = r_co2_mol_kg_s / max(rq, 0.5)

    target_o2_frac = (commodity.target_o2_pct or 5.0) / 100.0
    target_co2_frac = (commodity.target_co2_pct or 5.0) / 100.0
    max_safe_co2 = commodity.max_safe_co2_pct or 8.0
    min_safe_o2 = commodity.min_safe_o2_pct or 2.0

    # Michaelis-Menten suppression factor at target MAP vs air (21 kPa O2)
    km = commodity.mm_km or 3.5
    ki = commodity.mm_ki or 15.0
    p_o2_target_kpa = target_o2_frac * 101.325
    p_co2_target_kpa = target_co2_frac * 101.325
    p_o2_air_kpa = 21.28

    mm_air = p_o2_air_kpa / (km + p_o2_air_kpa)
    mm_map = p_o2_target_kpa / (km + (1.0 + p_co2_target_kpa / ki) * p_o2_target_kpa)
    r_o2_mol_kg_s = r_o2_mol_kg_s_air * (mm_map / max(mm_air, 1e-4))
    r_co2_mol_kg_s_map = r_o2_mol_kg_s * rq

    # Binary gas diffusivities in air (m2/s) scaled with temperature
    t_k = storage_temp_c + 273.15
    d_o2_air = 1.78e-5 * ((t_k / 273.15) ** 1.75)
    d_co2_air = 1.39e-5 * ((t_k / 273.15) ** 1.75)

    pa = 1.013e5  # Pa
    d_m = perforation_diameter_um * 1e-6
    l_m = laminate_props["total_thickness_um"] * 1e-6
    delta_l = l_m + 1.1 * d_m  # end-effect correction delta = 1.1 * d
    pore_area = math.pi * (d_m ** 2) / 4.0

    # Polymer OTR / CO2TR contribution (convert cc/m2/day -> mol/s across package surface_area_m2)
    # 1 mol ideal gas at STP (273K) ~ 22,414 cc -> mol/m2/s/atm = (OTR / 22414) / 86400
    otr_storage = laminate_props["otr_at_storage_cc_m2_day"]
    co2_tr_storage = otr_storage * (laminate_props["co2_tr_std_cc_m2_day"] / max(laminate_props["otr_std_cc_m2_day"], 1e-3))

    film_o2_flux_mol_s = (otr_storage / 22414.0 / 86400.0) * surface_area_m2 * ((0.21 - target_o2_frac) / 0.21)
    total_o2_demand_mol_s = pack_mass_kg * r_o2_mol_kg_s
    deficit_o2_mol_s = max(0.0, total_o2_demand_mol_s - film_o2_flux_mol_s)

    # Single pore O2 conductance (mol/s) for delta_p = (0.21 - [O2]_o) * Pa
    pore_o2_flux_mol_s = (d_o2_air * pore_area * (0.21 - target_o2_frac) * pa) / (R_GAS_J * t_k * delta_l)
    n_perforations = int(math.ceil(deficit_o2_mol_s / max(pore_o2_flux_mol_s, 1e-15))) if deficit_o2_mol_s > 0 else 0

    # Compute actual steady-state [O2]_eq and [CO2]_eq with integer N perforations
    k_film_o2 = (otr_storage / 22414.0 / 86400.0) * surface_area_m2 / 0.21
    k_pore_o2 = n_perforations * (d_o2_air * pore_area * pa) / (R_GAS_J * t_k * delta_l)
    k_total_o2 = max(k_film_o2 + k_pore_o2, 1e-12)
    eq_o2_pct = max(0.2, min(20.9, (0.21 - total_o2_demand_mol_s / k_total_o2) * 100.0))

    k_film_co2 = (co2_tr_storage / 22414.0 / 86400.0) * surface_area_m2 / 1.0
    k_pore_co2 = n_perforations * (d_co2_air * pore_area * pa) / (R_GAS_J * t_k * delta_l)
    k_total_co2 = max(k_film_co2 + k_pore_co2, 1e-12)
    eq_co2_pct = min(40.0, ((pack_mass_kg * r_co2_mol_kg_s_map) / k_total_co2) * 100.0)

    # Check CO2 excess & calculate CO2 scavenger sachet mass (Ca(OH)2 theoretical capacity ~0.59 g CO2/g, practical ~0.30 g CO2/g)
    scavenger_grams = 0.0
    if eq_co2_pct > max_safe_co2:
        excess_ratio = (eq_co2_pct - max_safe_co2) / max(eq_co2_pct, 1.0)
        excess_co2_g_total = (pack_mass_kg * r_co2_mol_kg_s_map * 44.01) * 86400.0 * desired_shelf_life_days * excess_ratio
        scavenger_grams = round(excess_co2_g_total / 0.30, 1)

    # Shelf life gain under valid MAP vs unsealed ambient
    in_safe_window = (eq_o2_pct >= min_safe_o2) and (eq_co2_pct <= max_safe_co2 or scavenger_grams > 0)
    if eq_o2_pct < min_safe_o2:
        anaerobic_risk = "HIGH (Anaerobic fermentation risk)"
        predicted_days = max(2.0, commodity.default_shelf_life_days * 0.25)
    elif eq_co2_pct > max_safe_co2 and scavenger_grams == 0:
        anaerobic_risk = "MODERATE (CO2 injury risk)"
        predicted_days = max(3.0, commodity.default_shelf_life_days * 0.55)
    else:
        anaerobic_risk = "LOW (Within physiological MAP window)"
        # Cold storage boosts produce life significantly
        temp_bonus = 1.35 if storage_temp_c <= 12.0 else (1.0 if storage_temp_c <= 22.0 else 0.65)
        predicted_days = round(commodity.default_shelf_life_days * temp_bonus, 1)

    # 48-hour headspace equilibration simulation
    headspace_l = max(0.25, pack_mass_kg * 0.45)  # ~0.45 L free headspace per kg produce
    headspace_mol = (pa * (headspace_l * 1e-3)) / (R_GAS_J * t_k)
    o2_f = 0.21
    co2_f = 0.0004
    dt_s = 1800.0  # 30-min steps
    equilibration_curve = []
    for step in range(97):  # 0 to 48h
        if step % 4 == 0:
            equilibration_curve.append({
                "hour": step * 0.5,
                "o2_pct": round(o2_f * 100.0, 2),
                "co2_pct": round(co2_f * 100.0, 2),
            })
        p_o2_kpa = o2_f * 101.325
        p_co2_kpa = co2_f * 101.325
        mm_curr = p_o2_kpa / (km + (1.0 + p_co2_kpa / ki) * max(p_o2_kpa, 0.01))
        r_o2_curr = r_o2_mol_kg_s_air * (mm_curr / max(mm_air, 1e-4))
        inflow_o2 = k_total_o2 * (0.21 - o2_f)
        outflow_co2 = k_total_co2 * co2_f
        o2_f = max(0.005, min(0.21, o2_f + ((inflow_o2 - pack_mass_kg * r_o2_curr) / headspace_mol) * dt_s))
        co2_f = max(0.0004, min(0.40, co2_f + ((pack_mass_kg * r_o2_curr * rq - outflow_co2) / headspace_mol) * dt_s))

    pore_spacing_cm = round(math.sqrt((surface_area_m2 * 10000.0) / n_perforations), 2) if n_perforations > 0 else None

    return {
        "predicted_shelf_life_days": round(predicted_days, 1),
        "respiration_rate_at_storage_mg_co2_kg_h": round(r_co2_mg_kg_h, 2),
        "vital_heat_kcal_mt_day": round(vital_heat_kcal_mt_day, 1),
        "perforation_diameter_um": perforation_diameter_um,
        "recommended_perforations_n": n_perforations,
        "recommended_pore_spacing_cm": pore_spacing_cm,
        "steady_state_o2_pct": round(eq_o2_pct, 2),
        "steady_state_co2_pct": round(eq_co2_pct, 2),
        "target_window_o2_pct": commodity.target_o2_pct,
        "target_window_co2_pct": commodity.target_co2_pct,
        "co2_scavenger_sachet_g": scavenger_grams,
        "anaerobic_risk": anaerobic_risk,
        "in_safe_window": in_safe_window,
        "equilibration_48h_curve": equilibration_curve,
    }
