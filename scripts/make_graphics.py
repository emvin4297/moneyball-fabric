#!/usr/bin/env python3
"""Publication-ready Dark-First PNG+SVG graphics from real CC0 data.

After-sprint VertiPaq/BPA values are live-only; pass them with --after-json
or --bpa-after / --vertipaq-after-mb. Unset values render as TODO placeholders.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from moneyball_fabric.config import BRAND, THEME_REQUIRED_HEX  # noqa: E402

ASSETS = ROOT / "docs" / "assets"
METRICS = ROOT / "docs" / "local_sprint_metrics.json"


def _register_fonts() -> tuple[str, str]:
    headline = BRAND["font_headline"]
    body = BRAND["font_body"]
    cache = Path("/tmp/moneyball-fonts")
    cache.mkdir(parents=True, exist_ok=True)
    wanted = {
        "SpaceGrotesk-Bold.ttf": "https://github.com/google/fonts/raw/main/ofl/spacegrotesk/SpaceGrotesk%5Bwght%5D.ttf",
        "Inter-Regular.ttf": "https://github.com/rsms/inter/raw/master/docs/font-files/Inter-Regular.otf",
    }
    try:
        import urllib.request

        for name, url in wanted.items():
            dest = cache / name
            if not dest.exists():
                try:
                    urllib.request.urlretrieve(url, dest)
                except Exception:
                    continue
            if dest.exists():
                font_manager.fontManager.addfont(str(dest))
    except Exception:
        pass
    available = {f.name for f in font_manager.fontManager.ttflist}
    if "Space Grotesk" not in available:
        headline = "DejaVu Sans"
    if "Inter" not in available:
        body = "DejaVu Sans"
    plt.rcParams.update(
        {
            "font.family": body,
            "axes.titlesize": 14,
            "axes.titleweight": "bold",
            "axes.labelsize": 11,
            "figure.facecolor": BRAND["background"],
            "axes.facecolor": BRAND["surface_0"],
            "axes.edgecolor": BRAND["surface_2"],
            "axes.labelcolor": BRAND["text"],
            "xtick.color": BRAND["muted"],
            "ytick.color": BRAND["muted"],
            "text.color": BRAND["text"],
            "axes.grid": True,
            "grid.color": BRAND["surface_2"],
            "grid.alpha": 0.35,
            "savefig.facecolor": BRAND["background"],
            "savefig.bbox": "tight",
            "savefig.pad_inches": 0.25,
        }
    )
    return headline, body


def _save(fig: plt.Figure, stem: str) -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    fig.savefig(ASSETS / f"{stem}.png", dpi=160)
    fig.savefig(ASSETS / f"{stem}.svg")
    plt.close(fig)
    print("wrote", ASSETS / f"{stem}.png")


def _style_ax(ax: plt.Axes, title: str, headline: str) -> None:
    ax.set_title(title, fontname=headline, color=BRAND["text"], pad=12)
    for spine in ax.spines.values():
        spine.set_color(BRAND["surface_2"])
    ax.tick_params(colors=BRAND["muted"])


def chart_age_curves(metrics: dict, headline: str) -> None:
    curves = [c for c in metrics.get("age_curves", []) if c.get("position") != "Missing"]
    if not curves:
        return
    fig, ax = plt.subplots(figsize=(11, 6.2))
    ages = np.arange(16, 41)
    colors = [BRAND["teal"], BRAND["coral"], BRAND["gold"], BRAND["muted"], BRAND["hairline"]]
    for i, curve in enumerate(curves):
        pred = curve["intercept"] + curve["age_coef"] * ages + curve["age_sq_coef"] * ages**2
        ax.plot(
            ages,
            np.exp(pred) / 1e6,
            label=f"{curve['position']} (peak {curve['peak_age']:.1f})",
            color=colors[i % len(colors)],
            linewidth=2.4,
        )
        peak = curve["peak_age"]
        if peak and 16 <= peak <= 40:
            ax.axvline(peak, color=colors[i % len(colors)], linestyle=":", alpha=0.5)
    ax.set_xlabel("Age (years)")
    ax.set_ylabel("Predicted market value (€m)")
    ax.legend(frameon=False, labelcolor=BRAND["text"])
    _style_ax(ax, "Position age curves  ·  log(MV) ~ age + age²", headline)
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"€{v:.0f}m"))
    fig.text(
        0.02,
        0.01,
        "Fitted locally on CC0 Transfermarkt valuations in the analytical (Top-5 + scouting) scope.",
        color=BRAND["muted"],
        fontsize=8,
    )
    _save(fig, "age-curves")


def chart_model_comparison(metrics: dict, headline: str) -> None:
    rows = [r for r in metrics.get("model_comparison", []) if r.get("split_name") != "train"]
    if not rows:
        return
    fig, ax = plt.subplots(figsize=(10.5, 6))
    models = sorted({r["model_name"] for r in rows})
    splits = ["validation", "test"]
    x = np.arange(len(models))
    width = 0.36
    for i, split in enumerate(splits):
        vals = []
        for model in models:
            hit = next((r for r in rows if r["model_name"] == model and r["split_name"] == split), None)
            vals.append(None if hit is None else hit.get("r2_log"))
        ax.bar(
            x + (i - 0.5) * width,
            [0 if v is None else v for v in vals],
            width,
            label=split,
            color=BRAND["teal"] if i == 0 else BRAND["coral"],
        )
        for xi, v in zip(x + (i - 0.5) * width, vals, strict=False):
            if v is not None:
                ax.text(xi, v + 0.01, f"{v:.3f}", ha="center", va="bottom", fontsize=8, color=BRAND["text"])
    ax.set_xticks(x)
    ax.set_xticklabels(models)
    ax.set_ylabel("Log R²")
    ax.set_ylim(0, 0.9)
    ax.legend(frameon=False, labelcolor=BRAND["text"])
    _style_ax(ax, "Model comparison on analytical-scope holdouts", headline)
    fig.text(
        0.02,
        0.01,
        f"Computed {metrics.get('run_finished_utc')} from the same CC0 R2 extract. n_estimators=200.",
        color=BRAND["muted"],
        fontsize=8,
    )
    _save(fig, "model-comparison")


def chart_roi_matrix(metrics: dict, headline: str) -> None:
    strength = metrics.get("league_strength") or []
    if not strength:
        return
    fig, ax = plt.subplots(figsize=(11.5, 6.5))
    strength = sorted(strength, key=lambda r: r.get("league_strength_index") or 0, reverse=True)
    names = [r["league_name"] for r in strength]
    idx = [r.get("league_strength_index") or 0 for r in strength]
    colors = [BRAND["gold"] if r.get("tier_group") == "top5_first_tier" else BRAND["teal"] for r in strength]
    ax.barh(names[::-1], idx[::-1], color=colors[::-1])
    ax.set_xlabel("League strength index (median log-MV / Premier League)")
    ax.axvline(1.0, color=BRAND["coral"], linestyle="--", linewidth=1)
    _style_ax(ax, "League strength  ·  scouting vs Top-5", headline)
    fig.text(
        0.02,
        0.01,
        f"Paid-transfer ROI sample: n={int(metrics['roi_summary']['n_paid']):,}  ·  "
        f"median 12m ROI {metrics['roi_summary']['median_roi_12m']:.1%}  ·  "
        f"median 24m ROI {metrics['roi_summary']['median_roi_24m']:.1%}",
        color=BRAND["muted"],
        fontsize=8,
    )
    _save(fig, "league-arbitrage")


def chart_governance(after: dict, headline: str) -> None:
    before_warn, after_warn_known = 179, 73
    before_vp, after_vp_known = 6.0, 5.95
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 5.6))
    bpa_after = after.get("bpa_warnings")
    vp_after = after.get("vertipaq_mb")
    axes[0].bar(
        ["Before hardening", "After hardening\n(verified)", "After this sprint"],
        [before_warn, after_warn_known, after_warn_known if bpa_after is None else bpa_after],
        color=[BRAND["coral"], BRAND["teal"], BRAND["gold"]],
    )
    axes[0].set_ylabel("BPA warnings")
    _style_ax(axes[0], "Best Practice Analyzer warnings", headline)
    if bpa_after is None:
        axes[0].text(2, after_warn_known + 5, "<!-- LIVE_FABRIC:bpa_warnings_after -->", ha="center", fontsize=8, color=BRAND["gold"])
    axes[1].bar(
        ["Before", "After hardening\n(verified)", "After this sprint"],
        [before_vp, after_vp_known, after_vp_known if vp_after is None else vp_after],
        color=[BRAND["coral"], BRAND["teal"], BRAND["gold"]],
    )
    axes[1].set_ylabel("VertiPaq size (MB)")
    _style_ax(axes[1], "VertiPaq analyzer", headline)
    if vp_after is None:
        axes[1].text(2, after_vp_known + 0.08, "<!-- LIVE_FABRIC:vertipaq_mb_after -->", ha="center", fontsize=8, color=BRAND["gold"])
    fig.suptitle("Governance  ·  0 errors  ·  0 Direct Lake fallbacks (verified)", fontname=headline, color=BRAND["text"])
    fig.text(
        0.02,
        0.01,
        "Verified live Fabric run 2026-12-02: BPA 179→73 warnings, 0 errors, VertiPaq 6.0→5.95 MB, 0 fallbacks.",
        color=BRAND["muted"],
        fontsize=8,
    )
    _save(fig, "governance-bpa-vertipaq")


def chart_scatter_from_metrics(metrics: dict, headline: str) -> None:
    """Predicted vs actual is produced when optional parquet exists; else a metric card."""
    fig, ax = plt.subplots(figsize=(10.5, 6.2))
    rows = [r for r in metrics.get("model_comparison", []) if r.get("split_name") == "test"]
    if not rows:
        ax.text(0.5, 0.5, "No local model comparison", ha="center")
        _save(fig, "pred-vs-actual")
        return
    names = [r["model_name"] for r in rows]
    medae = [r.get("medae_eur", 0) / 1e6 for r in rows]
    r2 = [r.get("r2_log", 0) for r in rows]
    ax.scatter(r2, medae, s=220, color=BRAND["teal"], zorder=3)
    for name, x, y in zip(names, r2, medae, strict=False):
        ax.annotate(name, (x, y), textcoords="offset points", xytext=(8, 8), color=BRAND["text"])
    ax.set_xlabel("Test log R²")
    ax.set_ylabel("Test MedAE (€m)")
    _style_ax(ax, "Holdout trade-off  ·  log R² vs MedAE", headline)
    fig.text(0.02, 0.01, "Outlier labels for player-level scatter are generated when SHAP parquet is supplied.", color=BRAND["muted"], fontsize=8)
    _save(fig, "pred-vs-actual")


def write_architecture_svg(headline: str) -> None:
    svg = ROOT / "docs" / "architecture.svg"
    svg.write_text(
        f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1480 860" role="img" aria-labelledby="title desc">
  <title id="title">Moneyball in Fabric architecture</title>
  <desc id="desc">CC0 Transfermarkt data on Cloudflare R2 flows through Bronze, Silver and Gold into Fabric Data Science, Direct Lake and an 8-page Power BI report.</desc>
  <defs>
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600&amp;family=Plus+Jakarta+Sans:wght@600;700&amp;family=Space+Grotesk:wght@600;700&amp;display=swap');
    </style>
    <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
      <path d="M 0 0 L 10 5 L 0 10 z" fill="#9FB1C6"/>
    </marker>
  </defs>
  <rect width="1480" height="860" fill="{BRAND['background']}"/>
  <rect x="24" y="24" width="1432" height="812" rx="20" fill="{BRAND['surface_0']}" stroke="{BRAND['surface_2']}" stroke-width="1.5"/>
  <text x="56" y="78" font-family="Space Grotesk, Plus Jakarta Sans, sans-serif" font-size="28" font-weight="700" fill="{BRAND['text']}">Moneyball in Fabric</text>
  <text x="56" y="108" font-family="Inter, sans-serif" font-size="15" fill="{BRAND['muted']}">Fair-value modeling · Top-5 + European scouting first tiers · Medallion Lakehouse · 8-page Direct Lake report</text>
  <text x="56" y="132" font-family="Inter, sans-serif" font-size="12" fill="{BRAND['gold']}">CC0 dcaribou/transfermarkt-datasets · notebooks 01→09 · no second paid source</text>
  <text x="1100" y="78" text-anchor="end" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['muted']}">Icons: @fabric-msft/svg-icons@13.0.0</text>

  <rect x="56" y="168" width="200" height="470" rx="16" fill="{BRAND['background']}" stroke="{BRAND['teal']}" stroke-width="2"/>
  <text x="156" y="200" text-anchor="middle" font-family="Plus Jakarta Sans, sans-serif" font-size="14" font-weight="700" fill="{BRAND['teal']}">OPEN DATA</text>
  <g transform="translate(136 214) scale(2)">
    <path d="M2 3.5A2.5 2.5 0 0 1 4.5 1h11A2.5 2.5 0 0 1 18 3.5v13a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 2 16.5z" fill="#008080"/>
    <path d="M8.99 14.69a1.5 1.5 0 0 0-.153.31H6.5A1.5 1.5 0 0 1 5 13.5V9.668c0-.425.18-.83.497-1.115l3.5-3.15a1.5 1.5 0 0 1 2.007 0l3.5 3.15A1.5 1.5 0 0 1 15 9.668v.34L14.98 10a1.5 1.5 0 0 0-.94-.01l-.12.05c-.37.15-.66.44-.81.81-.01.02-.05.07-.11.13-.06-.05-.11-.11-.11-.13a1.49 1.49 0 0 0-1.39-.93h-.14c-.57.05-1.05.42-1.26.95-.04.08-.06.13-.06.13a.3.3 0 0 1-.09.031l-.03.009a1.5 1.5 0 0 0-1.13 1.79 1.46 1.46 0 0 0 1.264 1.15l-.004.01a.3.3 0 0 1-.09.031l-.03.009c-.39.09-.73.32-.94.66" fill="#F4F4F6"/>
  </g>
  <text x="156" y="270" text-anchor="middle" font-family="Inter, sans-serif" font-size="13" fill="{BRAND['text']}">Cloudflare R2</text>
  <text x="156" y="292" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['muted']}">csv.gz · no auth</text>
  <text x="156" y="330" text-anchor="middle" font-family="Inter, sans-serif" font-size="12" fill="{BRAND['text']}">12 bronze tables</text>
  <text x="156" y="390" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['coral']}">No L2 / Championship</text>
  <text x="156" y="410" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['muted']}">in this extract</text>
  <text x="156" y="460" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['gold']}">01_bronze_ingest</text>

  <rect x="300" y="168" width="200" height="470" rx="16" fill="{BRAND['background']}" stroke="{BRAND['coral']}" stroke-width="2"/>
  <text x="400" y="200" text-anchor="middle" font-family="Plus Jakarta Sans, sans-serif" font-size="14" font-weight="700" fill="{BRAND['coral']}">BRONZE</text>
  <text x="400" y="260" text-anchor="middle" font-family="Inter, sans-serif" font-size="13" fill="{BRAND['text']}">Raw Delta</text>
  <text x="400" y="284" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['muted']}">full extract kept</text>
  <text x="400" y="360" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['muted']}">ETag · Last-Modified</text>
  <text x="400" y="460" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['gold']}">overwrite Delta</text>

  <rect x="544" y="168" width="210" height="470" rx="16" fill="{BRAND['background']}" stroke="{BRAND['muted']}" stroke-width="2"/>
  <text x="649" y="200" text-anchor="middle" font-family="Plus Jakarta Sans, sans-serif" font-size="14" font-weight="700" fill="{BRAND['muted']}">SILVER</text>
  <text x="649" y="250" text-anchor="middle" font-family="Inter, sans-serif" font-size="13" fill="{BRAND['text']}">02 Top-5</text>
  <text x="649" y="272" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['muted']}">L1 GB1 ES1 IT1 FR1</text>
  <text x="649" y="330" text-anchor="middle" font-family="Inter, sans-serif" font-size="13" fill="{BRAND['text']}">06 scouting</text>
  <text x="649" y="352" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['teal']}">NL1 PO1 BE1 + 13</text>
  <text x="649" y="400" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['muted']}">age · fee class · per-90</text>
  <text x="649" y="460" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['gold']}">club_games used</text>

  <rect x="798" y="168" width="230" height="470" rx="16" fill="{BRAND['background']}" stroke="{BRAND['gold']}" stroke-width="2"/>
  <text x="913" y="200" text-anchor="middle" font-family="Plus Jakarta Sans, sans-serif" font-size="14" font-weight="700" fill="{BRAND['gold']}">GOLD</text>
  <text x="913" y="248" text-anchor="middle" font-family="Inter, sans-serif" font-size="12" fill="{BRAND['text']}">Star + extended facts</text>
  <text x="913" y="280" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['muted']}">valuation history · ROI</text>
  <text x="913" y="300" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['muted']}">age curve · similarity</text>
  <text x="913" y="320" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['muted']}">career · DQ · diagnostics</text>
  <text x="913" y="380" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['teal']}">V-Order · ZORDER</text>
  <text x="913" y="460" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['gold']}">03 + 06 + 07 + 08</text>

  <rect x="1072" y="168" width="360" height="220" rx="16" fill="{BRAND['background']}" stroke="{BRAND['teal']}" stroke-width="2"/>
  <text x="1252" y="200" text-anchor="middle" font-family="Plus Jakarta Sans, sans-serif" font-size="14" font-weight="700" fill="{BRAND['teal']}">FABRIC DATA SCIENCE</text>
  <text x="1252" y="240" text-anchor="middle" font-family="Inter, sans-serif" font-size="12" fill="{BRAND['text']}">OLS · LightGBM · XGBoost · CatBoost</text>
  <text x="1252" y="264" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['muted']}">SHAP · breakout classifier · kNN replacements</text>
  <text x="1252" y="300" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['gold']}">MLflow experiment moneyball-fair-value</text>
  <text x="1252" y="340" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['muted']}">04 + 07</text>

  <rect x="1072" y="408" width="360" height="230" rx="16" fill="{BRAND['background']}" stroke="{BRAND['gold']}" stroke-width="2"/>
  <text x="1252" y="440" text-anchor="middle" font-family="Plus Jakarta Sans, sans-serif" font-size="14" font-weight="700" fill="{BRAND['gold']}">DIRECT LAKE + 8-PAGE REPORT</text>
  <text x="1252" y="478" text-anchor="middle" font-family="Inter, sans-serif" font-size="12" fill="{BRAND['text']}">Moneyball Fair Value  ·  Showcase</text>
  <text x="1252" y="506" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['muted']}">1 Overview  2 Scouting  3 Explainability  4 Clubs</text>
  <text x="1252" y="526" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['muted']}">5 Age curves  6 Replacement finder</text>
  <text x="1252" y="546" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['muted']}">7 Transfer ROI  8 Diagnostics &amp; governance</text>
  <text x="1252" y="580" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" fill="{BRAND['teal']}">05 then 09  ·  sempy_labs BPA  ·  0 fallbacks target</text>

  <text x="56" y="680" font-family="Inter, sans-serif" font-size="12" fill="{BRAND['muted']}">Run order in Fabric: 01 → 02 → 03 → 04 → 05 → 06 → 07 → 08 → 09 (re-binds the 8-page report after new Gold tables exist).</text>
  <text x="56" y="704" font-family="Inter, sans-serif" font-size="12" fill="{BRAND['muted']}">Core logic is unit-tested in src/moneyball_fabric. Metrics in docs/local_sprint_metrics.json were computed from this extract.</text>
  <rect x="56" y="736" width="18" height="18" rx="4" fill="{BRAND['teal']}"/>
  <text x="82" y="750" font-family="Inter, sans-serif" font-size="12" fill="{BRAND['text']}">Teal {BRAND['teal']}</text>
  <rect x="220" y="736" width="18" height="18" rx="4" fill="{BRAND['coral']}"/>
  <text x="246" y="750" font-family="Inter, sans-serif" font-size="12" fill="{BRAND['text']}">Coral {BRAND['coral']}</text>
  <rect x="400" y="736" width="18" height="18" rx="4" fill="{BRAND['gold']}"/>
  <text x="426" y="750" font-family="Inter, sans-serif" font-size="12" fill="{BRAND['text']}">Gold {BRAND['gold']}</text>
  <rect x="580" y="736" width="18" height="18" rx="4" fill="{BRAND['background']}" stroke="{BRAND['muted']}"/>
  <text x="606" y="750" font-family="Inter, sans-serif" font-size="12" fill="{BRAND['text']}">Deep Cloud Blue {BRAND['background']}</text>
</svg>
""",
        encoding="utf-8",
    )
    print("wrote", svg)
    ASSETS.mkdir(parents=True, exist_ok=True)
    # PNG companion via matplotlib; SVG in assets is the official drawing (copied after save).
    fig, ax = plt.subplots(figsize=(14.8, 8.6))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.set_facecolor(BRAND["background"])
    fig.patch.set_facecolor(BRAND["background"])
    ax.text(0.03, 0.93, "Moneyball in Fabric", fontsize=22, color=BRAND["text"], fontname=headline, fontweight="bold")
    ax.text(0.03, 0.88, "R2 → Bronze → Silver → Gold → Data Science → Direct Lake 8-page report", color=BRAND["muted"])
    boxes = [
        (0.03, 0.18, 0.14, 0.62, "OPEN DATA", BRAND["teal"]),
        (0.20, 0.18, 0.14, 0.62, "BRONZE 01", BRAND["coral"]),
        (0.37, 0.18, 0.14, 0.62, "SILVER 02+06", BRAND["muted"]),
        (0.54, 0.18, 0.16, 0.62, "GOLD 03+06", BRAND["gold"]),
        (0.73, 0.52, 0.24, 0.28, "DS 04+07", BRAND["teal"]),
        (0.73, 0.18, 0.24, 0.28, "PBI 05+09", BRAND["gold"]),
    ]
    for x, y, w, h, label, color in boxes:
        ax.add_patch(plt.Rectangle((x, y), w, h, fill=True, facecolor=BRAND["surface_0"], edgecolor=color, linewidth=2, transform=ax.transAxes))
        ax.text(x + w / 2, y + h - 0.04, label, ha="center", va="top", color=color, fontsize=11, fontweight="bold", transform=ax.transAxes)
    _save(fig, "architecture")
    # Matplotlib overwrites architecture.svg; restore the official drawing with Fabric icons.
    (ASSETS / "architecture.svg").write_text(svg.read_text(encoding="utf-8"), encoding="utf-8")


def try_shap_and_scatter(headline: str) -> None:
    """Optional richer charts when the landing extract is present."""
    landing = Path("/tmp/moneyball-r2")
    if not (landing / "player_valuations.csv.gz").exists():
        return
    try:
        import gzip

        from moneyball_fabric.features import add_lagged_season_features, design_matrix, model_ready_frame
        from moneyball_fabric.silver import build_silver_tables
        from moneyball_fabric.splits import SPLIT_TEST, SPLIT_TRAIN, temporal_split
        from moneyball_fabric.trees import _shap_values, train_tree
    except Exception as exc:
        print("shap charts skipped", exc)
        return

    def load(name: str) -> pd.DataFrame:
        return pd.read_csv(gzip.open(landing / f"{name}.csv.gz"), low_memory=False)

    bronze = {
        "competitions": load("competitions"),
        "clubs": load("clubs"),
        "players": load("players"),
        "player_valuations": load("player_valuations"),
        "transfers": load("transfers"),
        "appearances": load("appearances"),
        "games": load("games"),
    }
    silver = build_silver_tables(bronze, top5_only=True)
    featured = add_lagged_season_features(silver["silver_player_valuations"], silver["silver_player_season_stats"])
    ready = model_ready_frame(featured)
    splits = temporal_split(ready)
    tree = train_tree(splits[SPLIT_TRAIN].sample(n=min(12000, len(splits[SPLIT_TRAIN])), random_state=42), random_state=42)
    sample = splits[SPLIT_TEST].sample(n=min(800, len(splits[SPLIT_TEST])), random_state=42)
    x, y, _ = design_matrix(sample, dummy_columns=tree.dummy_columns, include_interactions=True)
    x = x[tree.feature_names]
    pred = tree.predict_log(sample)
    shap_values = _shap_values(tree.model, tree.backend, x)
    actual = np.exp(y.to_numpy())
    predicted = np.exp(pred)

    fig, ax = plt.subplots(figsize=(10.8, 6.4))
    ax.scatter(actual / 1e6, predicted / 1e6, s=18, alpha=0.55, color=BRAND["teal"], linewidths=0)
    hi, lo = 0.5, min(actual.max(), predicted.max()) / 1e6
    ax.plot([0, lo], [0, lo], color=BRAND["coral"], linestyle="--", linewidth=1)
    # label a few undervalued outliers
    gap = predicted - actual
    labeled = sample.assign(actual=actual, predicted=predicted, gap=gap).nlargest(6, "gap")
    for _, row in labeled.iterrows():
        name = row.get("name") or row.get("player_id")
        ax.annotate(
            str(name),
            (row["actual"] / 1e6, row["predicted"] / 1e6),
            textcoords="offset points",
            xytext=(6, 6),
            fontsize=8,
            color=BRAND["gold"],
        )
    ax.set_xlabel("Observed market value (€m)")
    ax.set_ylabel("Predicted fair value (€m)")
    _style_ax(ax, "Predicted vs actual  ·  Top-5 test split (subsample)", headline)
    ax.set_xlim(left=0)
    ax.set_ylim(bottom=0)
    _save(fig, "pred-vs-actual-labelled")

    if shap_values is None:
        return
    mean_abs = np.mean(np.abs(shap_values), axis=0)
    order = np.argsort(-mean_abs)[:12]
    fig, ax = plt.subplots(figsize=(10.5, 6.4))
    ax.barh(
        [tree.feature_names[i] for i in order][::-1],
        mean_abs[order][::-1],
        color=BRAND["teal"],
    )
    ax.set_xlabel("Mean |SHAP| (log-EUR)")
    _style_ax(ax, "SHAP feature importance  ·  LightGBM test subsample", headline)
    _save(fig, "shap-importance")

    fig, ax = plt.subplots(figsize=(10.8, 6.6))
    top = order[:8]
    rng = np.random.default_rng(0)
    for yi, feat_i in enumerate(top[::-1]):
        vals = shap_values[:, feat_i]
        jitter = rng.normal(0, 0.12, size=len(vals))
        ax.scatter(vals, np.full(len(vals), yi) + jitter, s=8, alpha=0.35, color=BRAND["coral"] if yi % 2 else BRAND["teal"], linewidths=0)
    ax.set_yticks(range(len(top)))
    ax.set_yticklabels([tree.feature_names[i] for i in top[::-1]])
    ax.set_xlabel("SHAP value (log-EUR)")
    _style_ax(ax, "SHAP beeswarm (top drivers, test subsample)", headline)
    _save(fig, "shap-beeswarm")


def parse_after(args: argparse.Namespace) -> dict:
    after = {"bpa_warnings": None, "vertipaq_mb": None, "fallbacks": None}
    if args.after_json:
        payload = json.loads(Path(args.after_json).read_text(encoding="utf-8"))
        after["bpa_warnings"] = payload.get("bpa_warnings")
        after["vertipaq_mb"] = payload.get("vertipaq_mb")
        after["fallbacks"] = payload.get("fallbacks")
    if args.bpa_after is not None:
        after["bpa_warnings"] = args.bpa_after
    if args.vertipaq_after_mb is not None:
        after["vertipaq_mb"] = args.vertipaq_after_mb
    if args.fallbacks_after is not None:
        after["fallbacks"] = args.fallbacks_after
    return after


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--metrics", type=Path, default=METRICS)
    parser.add_argument("--after-json", type=Path, default=None)
    parser.add_argument("--bpa-after", type=int, default=None)
    parser.add_argument("--vertipaq-after-mb", type=float, default=None)
    parser.add_argument("--fallbacks-after", type=int, default=None)
    parser.add_argument("--skip-shap", action="store_true")
    args = parser.parse_args()
    headline, _body = _register_fonts()
    metrics = json.loads(args.metrics.read_text(encoding="utf-8")) if args.metrics.exists() else {}
    after = parse_after(args)
    write_architecture_svg(headline)
    if metrics:
        chart_age_curves(metrics, headline)
        chart_model_comparison(metrics, headline)
        chart_roi_matrix(metrics, headline)
        chart_scatter_from_metrics(metrics, headline)
    chart_governance(after, headline)
    if not args.skip_shap:
        try_shap_and_scatter(headline)
    print("theme colors", THEME_REQUIRED_HEX)


if __name__ == "__main__":
    main()
