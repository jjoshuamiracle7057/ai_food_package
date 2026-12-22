# MoFPI PackWise AI — Food Packaging Decision-Support Platform

A hybrid physics-informed and machine learning (ML) food packaging recommendation platform built on **Python (FastAPI)**, **SQLAlchemy (PostgreSQL / SQLite)**, **SciPy / NumPy / scikit-learn**, and an **offline-capable PWA Web Workbench**.

## Implemented Engineering Modules

1. **Biophysical Mass-Transfer Solvers (`app/engines/biophysics.py`)**
   - **GAB Moisture Sorption Isotherm** & numerical inversion (`brentq`) across $a_w \in (0, 0.97)$.
   - **Labuza Permeation Mass Balance** ODE integration + **Arrhenius Temperature Scaling** (defaulting Indian ambient distribution to 35°C / 75% RH) and inverse `WVTR_max` / `OTR_max` solver.
   - **Michaelis–Menten + Fickian Micro-Perforated MAP Solver** with end-effect correction ($\delta = 1.1d$), integer perforation count $N$, 48-hour headspace equilibration curve, and $\text{Ca(OH)}_2$ $\text{CO}_2$ scavenger sizing.
   - **Series-Resistance Laminate Solver** ($1/\text{WVTR}_{\text{lam}} = \sum 1/\text{WVTR}_i$) with high-RH barrier derating and $\text{CO}_2/\text{N}_2$ scaling fallbacks.

2. **FSSAI Version-V (Apr 2025) & CPCB EPR Compliance Engine (`app/engines/regulatory.py`)**
   - Hard deterministic pre-filter blocking newspaper/non-food inks, unlacquered Al foil for acidic foods ($pH < 4.5$), heat-seal incompatibilities, and thermal process mismatches ($121^\circ\text{C}$ retort / $-18^\circ\text{C}$ frozen).
   - Automatic IS 9845:1998 food simulant mapping, SML checklist, March 2025 FG rPET eligibility, and CPCB EPR Categories I–IV.

3. **Net System Carbon Impact & PWM 2025 QR Traceability (`app/engines/sustainability.py`, `app/engines/traceability.py`)**
   - Pairs embodied packaging $\text{CO}_2\text{e}$ and EPR end-of-life penalties against avoided food-loss emissions.
   - Generates PWM (Amendment) Rules 2025 Digital Link JSON payloads and scannable QR codes.

4. **Hybrid ML Surrogate & Multi-Objective Pareto Ranker (`app/engines/ml_ranker.py`)**
   - Gradient-Boosted + Random Forest ensemble predicting real-world distribution retention & confidence bounds.
   - Indian converter ₹/kg → ₹/unit economics, custom MOQ (100–200 kg) alerts, stock pouch guidance, and NLP field-defect telemetry.

## Quickstart (Local)

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Open `http://127.0.0.1:8000` in Chrome.

## Render Deployment

This repository includes `render.yaml` (FastAPI Web Service + managed PostgreSQL) and `Dockerfile` for one-click Blueprint deployment on Render.
