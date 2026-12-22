"""SQLAlchemy ORM models for commodities, polymers, laminates, regulations, LCA, and suppliers."""
from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, Text, JSON
from app.db.database import Base


class Commodity(Base):
    __tablename__ = "commodities"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(80), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False)
    category = Column(String(60), nullable=False)  # Dry/Grains, Fried/Fatty, Spices, Fresh Produce, Dairy/Retort, Frozen
    fssai_schedule_iv_group = Column(String(120), nullable=False)
    is_respiring = Column(Boolean, default=False, nullable=False)
    respiration_class = Column(String(30), nullable=True)  # Very Low, Low, Moderate, High, Very High

    # Moisture & Sorption (GAB parameters at reference 25C)
    initial_moisture_db = Column(Float, nullable=False)   # g water / g dry solid
    critical_moisture_db = Column(Float, nullable=False)  # g water / g dry solid
    initial_aw = Column(Float, nullable=False)
    critical_aw = Column(Float, nullable=False)
    gab_m0 = Column(Float, nullable=True)   # monolayer moisture g/g dry solid
    gab_cg = Column(Float, nullable=True)
    gab_kg = Column(Float, nullable=True)

    # Chemical & Degradation attributes
    fat_percent = Column(Float, default=0.0, nullable=False)
    ph = Column(Float, default=6.5, nullable=False)
    alcohol_percent = Column(Float, default=0.0, nullable=False)
    light_sensitive = Column(Boolean, default=False, nullable=False)
    thermal_process = Column(String(40), default="none", nullable=False)  # none, hot_fill, retort_121c, frozen
    max_otr_target = Column(Float, nullable=True)   # cc/m2/day heuristic/kinetic ceiling
    max_wvtr_target = Column(Float, nullable=True)  # g/m2/day heuristic ceiling
    ea_permeation_kj_mol = Column(Float, default=42.0, nullable=False)  # Arrhenius Ea

    # Fresh Produce MAP parameters (when is_respiring=True)
    resp_rate_10c_mg_kg_h = Column(Float, nullable=True)
    resp_rate_20c_mg_kg_h = Column(Float, nullable=True)
    rq_ratio = Column(Float, default=1.0, nullable=True)
    mm_vm = Column(Float, nullable=True)   # Michaelis-Menten Vm (mg CO2 or ml O2/kg/h)
    mm_km = Column(Float, nullable=True)   # kPa
    mm_ki = Column(Float, nullable=True)   # kPa CO2 uncompetitive inhibition
    target_o2_pct = Column(Float, nullable=True)
    target_co2_pct = Column(Float, nullable=True)
    max_safe_co2_pct = Column(Float, nullable=True)
    min_safe_o2_pct = Column(Float, nullable=True)

    # Postharvest & LCA context
    default_shelf_life_days = Column(Integer, nullable=False)
    postharvest_loss_pct_india = Column(Float, default=8.0, nullable=False)
    food_carbon_intensity_kg_co2e_per_kg = Column(Float, default=2.2, nullable=False)
    default_pack_mass_kg = Column(Float, default=0.5, nullable=False)
    calibration_source = Column(String(200), nullable=False)
    notes = Column(Text, default="", nullable=False)


class PolymerLayer(Base):
    __tablename__ = "polymer_layers"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(40), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False)
    role = Column(String(40), nullable=False)  # outer_print, barrier, sealant, rigid, biodegradable, monolayer_hbf
    is_14534_code = Column(String(30), nullable=False)
    is_food_grade_standard = Column(String(60), nullable=False)
    cpcb_epr_category = Column(String(30), nullable=False)  # Category I, II, III, IV

    thickness_um = Column(Float, nullable=False)
    density_g_cm3 = Column(Float, nullable=False)
    otr_cc_m2_day = Column(Float, nullable=False)   # at 23C, 0/50% RH
    wvtr_g_m2_day = Column(Float, nullable=False)   # at 38C, 90% RH
    co2_tr_cc_m2_day = Column(Float, nullable=True) # null -> 4.0 * OTR fallback
    n2_tr_cc_m2_day = Column(Float, nullable=True)  # null -> 0.3 * OTR fallback

    tensile_mpa = Column(Float, nullable=False)
    elongation_pct = Column(Float, nullable=False)
    heat_sealable = Column(Boolean, default=False, nullable=False)
    seal_temp_c = Column(String(30), nullable=True)
    max_service_temp_c = Column(Float, default=90.0, nullable=False)
    min_service_temp_c = Column(Float, default=0.0, nullable=False)
    humidity_sensitive_barrier = Column(Boolean, default=False, nullable=False)
    blocks_light = Column(Boolean, default=False, nullable=False)
    transparent = Column(Boolean, default=True, nullable=False)
    acid_contact_safe = Column(Boolean, default=True, nullable=False)
    is_biodegradable = Column(Boolean, default=False, nullable=False)
    is_recyclable_mono = Column(Boolean, default=False, nullable=False)
    contains_non_plastic_layer = Column(Boolean, default=False, nullable=False)
    recycled_fg_rpet = Column(Boolean, default=False, nullable=False)

    # LCA & Economics
    lca_virgin_kg_co2e_kg = Column(Float, nullable=False)
    lca_recycled_kg_co2e_kg = Column(Float, nullable=True)
    lca_source = Column(String(120), nullable=False)
    cost_inr_per_kg = Column(Float, nullable=False)
    notes = Column(Text, default="", nullable=False)


class LaminateStructure(Base):
    __tablename__ = "laminate_structures"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(60), unique=True, nullable=False, index=True)
    name = Column(String(160), nullable=False)
    layer_codes = Column(JSON, nullable=False)  # ordered outer -> inner
    structure_label = Column(String(160), nullable=False)
    cpcb_epr_category = Column(String(30), nullable=False)
    format_type = Column(String(40), nullable=False)  # flexible_pouch, breathable_bag, rigid_tub, retort_pouch, stock_pouch
    converter_moq_kg = Column(Integer, default=150, nullable=False)
    is_stock_available = Column(Boolean, default=False, nullable=False)
    stock_price_inr_per_piece = Column(Float, nullable=True)
    conversion_cost_inr_per_kg = Column(Float, default=45.0, nullable=False)
    recyclability_tier = Column(String(40), nullable=False)
    substitution_note = Column(Text, default="", nullable=False)


class RegulatoryRule(Base):
    __tablename__ = "regulatory_rules"

    id = Column(Integer, primary_key=True, index=True)
    rule_code = Column(String(50), unique=True, nullable=False)
    authority = Column(String(60), nullable=False)  # FSSAI, BIS, CPCB
    title = Column(String(160), nullable=False)
    threshold_summary = Column(Text, nullable=False)
    citation = Column(String(160), nullable=False)
    rule_metadata = Column(JSON, nullable=False)


class SupplierCatalog(Base):
    __tablename__ = "supplier_catalog"

    id = Column(Integer, primary_key=True, index=True)
    supplier_name = Column(String(140), nullable=False)
    city_state = Column(String(100), nullable=False)
    bis_fssai_certified = Column(Boolean, default=True, nullable=False)
    supported_structures = Column(JSON, nullable=False)
    min_moq_kg = Column(Integer, nullable=False)
    stock_pouch_supported = Column(Boolean, default=False, nullable=False)
    price_band_inr_kg = Column(String(60), nullable=False)
    stock_price_band_inr_pc = Column(String(60), nullable=True)
    lead_time_days = Column(Integer, default=12, nullable=False)


class FeedbackReport(Base):
    __tablename__ = "feedback_reports"

    id = Column(Integer, primary_key=True, index=True)
    commodity_slug = Column(String(80), nullable=False)
    structure_code = Column(String(60), nullable=False)
    defect_text = Column(Text, nullable=False)
    detected_mode = Column(String(60), nullable=False)
    sentiment_score = Column(Float, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
