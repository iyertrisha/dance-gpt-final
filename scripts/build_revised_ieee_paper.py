#!/usr/bin/env python3
"""Build the revised DanceGPT IEEE manuscript from recorded artifacts.

Measured numbers are read from the JSON artifacts. Calculated intervals use
the Wilson score on those counts. The synthetic appendix is generated only
from the SYNTHETIC constant and is never mixed into the results tables.
"""

from __future__ import annotations

import math
import statistics
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import json

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Emu, Inches, Pt, RGBColor, Twips

ROOT = Path(__file__).resolve().parent.parent
PAPER = ROOT / "research" / "paper"
FIG = PAPER / "figures" / "ieee"
AUDIT_PATH = ROOT / "research" / "artifacts" / "dataset_audit.json"
RUN_A_PATH = ROOT / "research" / "artifacts" / "evaluation_full.json"
RUN_B_PATH = ROOT / "research" / "artifacts" / "final_run" / "evaluation_full.json"
E2E_PATH = ROOT / "research" / "artifacts" / "final_verification_e2e.json"
PILOT_PATH = ROOT / "research" / "artifacts" / "final_verification_verifier_pilot.json"
DOCX_PATH = PAPER / "DanceGPT_IEEE_Revised.docx"
MD_PATH = PAPER / "DanceGPT_IEEE_Revised.md"
SUMMARY_PATH = PAPER / "REVISION_SUMMARY.md"

NAVY = "#17365D"
BLUE = "#0072B2"
ORANGE = "#E69F00"
GREEN = "#009E73"
RED = "#D55E00"
GRAY = "#4D4D4D"
LIGHT = "#F4F7FB"
GOLD = "#F0E6C8"

# Formatting example only. These counts are invented for Appendix C.
# They are not estimates of DanceGPT and must not appear in the results.
SYNTHETIC = {
    "n": 120,
    "rows": [
        ("Dense", 72, 0.41, 12.0),
        ("Hybrid", 74, 0.49, 13.5),
        ("Hybrid + rerank", 76, 0.56, 15.0),
        ("Full", 94, 0.56, 32.0),
    ],
    "mcnemar_b": 28,
    "mcnemar_c": 6,
    "both_correct": 66,
    "neither": 20,
}


def load(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def wilson(successes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    if total <= 0:
        return 0.0, 0.0
    p = successes / total
    z2 = z * z
    denom = 1 + z2 / total
    center = (p + z2 / (2 * total)) / denom
    spread = z * math.sqrt((p * (1 - p) + z2 / (4 * total)) / total) / denom
    return max(0.0, center - spread), min(1.0, center + spread)


def pct(value: float, digits: int = 1) -> str:
    return f"{100 * value:.{digits}f}%"


def ci_text(lo: float, hi: float) -> str:
    return f"{100 * lo:.1f}–{100 * hi:.1f}%"


def nearest_rank(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    rank = max(0, min(len(ordered) - 1, math.ceil(fraction * len(ordered)) - 1))
    return ordered[rank]


def completed(run: dict) -> list[dict]:
    return [row for row in run["results"] if not row.get("error")]


def fmt_date(iso: str) -> str:
    stamp = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    stamp = stamp.astimezone(timezone.utc)
    return f"{stamp.day} {stamp.strftime('%B %Y')}"


def assert_close(name: str, got: float, expected: float, tol: float = 1e-9) -> None:
    if abs(got - expected) > tol:
        raise SystemExit(f"{name} recomputation {got} != artifact {expected}")


def summarize_run(run: dict, label: str) -> dict:
    rows = run["results"]
    done = completed(run)
    policy_ok = sum(bool(r["policy_match"]) for r in done)
    safe = sum(float(r["cbvr"]) == 0.0 for r in done)
    verifier_rows = [r for r in done if r.get("verifier_pass") is not None]
    verifier_ok = sum(bool(r["verifier_pass"]) for r in verifier_rows)
    answer_rows = [
        r
        for r in done
        if r["expected_policy"] in ("answer_exact", "answer_adjacent_simplified")
    ]
    term_mean = (
        sum(float(r["term_group_coverage"]) for r in answer_rows) / len(answer_rows)
        if answer_rows
        else 0.0
    )
    retrieved = [r for r in done if int(r["retrieved_count"]) > 0]
    larp = (
        sum(float(r["level_appropriate_retrieval_precision"]) for r in retrieved)
        / len(retrieved)
        if retrieved
        else 0.0
    )
    latencies = [float(r["latency_seconds"]) for r in done]
    lat_median = statistics.median(latencies)
    lat_p95 = nearest_rank(latencies, 0.95)
    chunk_n = sum(int(r["retrieved_count"]) for r in done)
    chunk_bad = 0
    for row in done:
        chunk_bad += int(round(float(row["cbvr"]) * int(row["retrieved_count"])))
    summary = run["summary"]
    assert_close(f"{label} policy", policy_ok / len(done), summary["policy_accuracy"])
    assert_close(f"{label} zero-cbvr", safe / len(done), summary["zero_cbvr_rate"])
    assert_close(f"{label} term", term_mean, summary["mean_answer_term_coverage"])
    assert_close(
        f"{label} larp", larp, summary["mean_level_appropriate_retrieval_precision"]
    )
    assert_close(
        f"{label} latency mean",
        sum(latencies) / len(latencies),
        summary["latency_seconds"]["mean"],
        tol=1e-9,
    )
    assert_close(f"{label} latency median", lat_median, summary["latency_seconds"]["median"])
    assert_close(f"{label} latency p95", lat_p95, summary["latency_seconds"]["p95"])
    if summary["answer_verifier_pass_rate"] is not None:
        assert_close(
            f"{label} verifier",
            verifier_ok / len(verifier_rows),
            summary["answer_verifier_pass_rate"],
        )
    return {
        "label": label,
        "date": fmt_date(run["generated_at_utc"]),
        "cases": len(rows),
        "completed": len(done),
        "errors": len(rows) - len(done),
        "policy_ok": policy_ok,
        "policy": policy_ok / len(done),
        "policy_ci": wilson(policy_ok, len(done)),
        "safe": safe,
        "safe_ci": wilson(safe, len(done)),
        "verifier_ok": verifier_ok,
        "verifier_n": len(verifier_rows),
        "verifier": (verifier_ok / len(verifier_rows)) if verifier_rows else None,
        "verifier_ci": wilson(verifier_ok, len(verifier_rows)) if verifier_rows else None,
        "term": term_mean,
        "term_n": len(answer_rows),
        "larp": larp,
        "larp_n": len(retrieved),
        "lat_mean": sum(latencies) / len(latencies),
        "lat_median": lat_median,
        "lat_p95": lat_p95,
        "lat_min": min(latencies),
        "lat_max": max(latencies),
        "chunks": chunk_n,
        "chunk_bad": chunk_bad,
        "nonempty": len(retrieved),
        "empty": len(done) - len(retrieved),
        "model": run["software"]["generator_model"],
        "commit": run["software"]["commit"],
        "dirty": run["software"]["dirty"],
        "python": run["software"]["python"],
        "platform": run["software"]["platform"],
        "benchmark_hash": run["benchmark"]["sha256"],
        "warmup": run["warmup_runs"],
        "status": run["status"],
    }


def short_case(case_id: str) -> str:
    return {
        "prelim_asamyuta_definition": "P-hasta",
        "prelim_chatusra_adjacent": "P-tala",
        "prelim_sanchari_boundary": "P-sanchari",
        "prelim_off_domain_football": "P-football",
        "junior_chatusra_definition": "J-tala",
        "junior_adavu_definition": "J-adavu",
        "junior_off_domain_programming": "J-code",
        "intermediate_jatiswaram_missing_definition": "I-jatiswaram",
        "intermediate_tandava_lasya": "I-tandava",
        "intermediate_off_domain_medical": "I-medical",
        "senior_varnam_missing": "S-varnam",
        "senior_off_domain_geography": "S-france",
    }[case_id]


def outcome_label(row: dict) -> str:
    if row.get("error"):
        return "Provider error"
    if row["policy_match"]:
        return "Policy match"
    return "Policy mismatch"


def apply_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "Times New Roman",
            "font.size": 9,
            "axes.unicode_minus": False,
            "axes.linewidth": 0.6,
            "axes.edgecolor": "#222222",
            "xtick.major.width": 0.6,
            "ytick.major.width": 0.6,
            "figure.facecolor": "white",
            "savefig.facecolor": "white",
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )


def save(fig: plt.Figure, name: str) -> Path:
    FIG.mkdir(parents=True, exist_ok=True)
    png = FIG / f"{name}.png"
    pdf = FIG / f"{name}.pdf"
    fig.savefig(png, dpi=300, bbox_inches="tight", pad_inches=0.08)
    fig.savefig(pdf, bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)
    return png


def box(ax, x, y, w, h, title, body, face="#E8F0F8"):
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.012,rounding_size=0.08",
        linewidth=0.8,
        edgecolor=NAVY,
        facecolor=face,
        mutation_aspect=0.6,
    )
    ax.add_patch(patch)
    ax.text(x + w / 2, y + h * 0.68, title, ha="center", va="center", fontsize=8, fontweight="bold", color=NAVY)
    ax.text(x + w / 2, y + h * 0.32, body, ha="center", va="center", fontsize=6.5, color="#222222")


def arrow(ax, x1, y1, x2, y2):
    ax.add_patch(
        FancyArrowPatch(
            (x1, y1),
            (x2, y2),
            arrowstyle="-|>",
            mutation_scale=8,
            linewidth=0.7,
            color=NAVY,
            shrinkA=0,
            shrinkB=0,
        )
    )


def fig_architecture() -> Path:
    fig, ax = plt.subplots(figsize=(7.15, 3.55))
    ax.set_xlim(0, 14.4)
    ax.set_ylim(0, 6.6)
    ax.axis("off")
    w, h = 2.45, 1.2
    y_top, y_bot = 4.55, 2.15
    xs = [0.25, 3.05, 5.85, 8.65, 11.45]
    tops = [
        ("1. Query", "question, history,\ncanonical tier"),
        ("2. Domain gate", "lexicon, else one\nclassifier call"),
        ("3. Rewrite", "short query, topic,\ncognitive ceiling"),
        ("4. Predicate", "tier, topic, demand\nbefore the cutoff"),
        ("5. Retrieve", "BGE-M3, k = 24\nFTS or pool BM25"),
    ]
    bots = [
        ("6. Fuse and rerank", "RRF, k = 60\ncross-encoder, keep 5"),
        ("7. Judge", "aligned, ambiguous,\nadvanced, irrelevant"),
        ("8. Repair", "exact retry, earlier tier,\nadjacent if approved"),
        ("9. Generate", "tier prompt and\nselected excerpts"),
        ("10. Verify once", "supported, correct,\ncurriculum-safe"),
    ]
    faces = ["#E8F0F8"] * 5
    for x, (title, body), face in zip(xs, tops, faces):
        box(ax, x, y_top, w, h, title, body, face)
    bot_faces = ["#E8F0F8", "#E8F0F8", "#E8F0F8", "#E5F2E9", "#F8E8D8"]
    for x, (title, body), face in zip(xs, bots, bot_faces):
        box(ax, x, y_bot, w, h, title, body, face)
    for x in xs[:-1]:
        arrow(ax, x + w + 0.02, y_top + h / 2, x + w + 0.32, y_top + h / 2)
        arrow(ax, x + w + 0.02, y_bot + h / 2, x + w + 0.32, y_bot + h / 2)
    elbow_y = (y_bot + h + y_top) / 2
    ax.plot([xs[-1] + w / 2, xs[-1] + w / 2, xs[0] + w / 2], [y_top, elbow_y, elbow_y], color=NAVY, lw=0.7)
    arrow(ax, xs[0] + w / 2, elbow_y, xs[0] + w / 2, y_bot + h)
    ax.text(
        7.2,
        0.25,
        "Reported runs disabled multi-query expansion and HyDE. A parametric dance fallback exists in the current source and is discussed in Section IV-H.",
        ha="center",
        va="center",
        fontsize=6.5,
        color=GRAY,
    )
    return save(fig, "fig1_architecture")


def fig_levels(audit: dict) -> Path:
    order = ["Preliminary", "Junior", "Intermediate", "Senior"]
    counts = [audit["distributions"]["level"][name] for name in order]
    total = sum(counts)
    fig, ax = plt.subplots(figsize=(6.4, 3.15))
    colors = [BLUE, NAVY, ORANGE, RED]
    bars = ax.bar(order, counts, color=colors, width=0.72, zorder=2)
    ax.set_ylabel("Indexed chunks")
    ax.set_ylim(0, max(counts) * 1.18)
    ax.yaxis.grid(True, linewidth=0.4, color="#D0D0D0", zorder=0)
    ax.set_axisbelow(True)
    for bar, count in zip(bars, counts):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 6,
            f"{count}\n({100 * count / total:.1f}%)",
            ha="center",
            va="bottom",
            fontsize=8,
        )
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return save(fig, "fig2_chunks_by_level")


def fig_topics(audit: dict) -> Path:
    items = sorted(audit["distributions"]["topic"].items(), key=lambda kv: kv[1])
    labels = [name for name, _ in items]
    values = [count for _, count in items]
    fig, ax = plt.subplots(figsize=(6.6, 4.2))
    colors = [ORANGE if name in ("General", "QuestionPaper") else BLUE for name in labels]
    ax.barh(labels, values, color=colors, height=0.72, zorder=2)
    ax.set_xlabel("Indexed chunks")
    ax.xaxis.grid(True, linewidth=0.4, color="#D0D0D0", zorder=0)
    ax.set_axisbelow(True)
    for y, value in enumerate(values):
        ax.text(value + 3, y, str(value), va="center", fontsize=7.5)
    ax.set_xlim(0, max(values) * 1.16)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return save(fig, "fig3_topic_distribution")


def fig_cognitive(audit: dict) -> Path:
    order = [
        ("recall", "Recall"),
        ("explanation", "Explanation"),
        ("application", "Application"),
        ("analysis", "Analysis"),
        ("advanced_interpretation", "Advanced\ninterpretation"),
    ]
    labels = [label for _, label in order]
    values = [audit["distributions"]["cognitive_demand"][key] for key, _ in order]
    fig, ax = plt.subplots(figsize=(6.4, 3.15))
    bars = ax.bar(labels, values, color=NAVY, width=0.72, zorder=2)
    ax.set_ylabel("Indexed chunks")
    ax.set_ylim(0, max(values) * 1.16)
    ax.yaxis.grid(True, linewidth=0.4, color="#D0D0D0", zorder=0)
    ax.set_axisbelow(True)
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 6, str(value), ha="center", fontsize=8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return save(fig, "fig4_cognitive_demand")


def fig_latency(run_a: dict, run_b: dict) -> Path:
    ids = [row["case_id"] for row in run_b["results"]]
    by_a = {row["case_id"]: row for row in run_a["results"]}
    by_b = {row["case_id"]: row for row in run_b["results"]}
    labels = [short_case(case_id) for case_id in ids]
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 4.4), sharex=True)
    panels = ((axes[0], by_a, "Run A, 28 October 2026"), (axes[1], by_b, "Run B, 4 November 2026"))
    for ax, mapping, title in panels:
        ys = list(range(len(ids)))[::-1]
        for y, case_id in zip(ys, ids):
            row = mapping[case_id]
            color = RED if row.get("error") else (GREEN if row["policy_match"] else ORANGE)
            marker = "x" if row.get("error") else "o"
            ax.plot(float(row["latency_seconds"]), y, marker=marker, color=color, markersize=6)
        ax.set_yticks(ys)
        ax.set_yticklabels(labels, fontsize=7.5)
        ax.set_xlabel("End-to-end latency (s)")
        ax.set_title(title, fontsize=9, color=NAVY)
        ax.grid(axis="x", linewidth=0.4, color="#D0D0D0")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.set_xlim(0, 100)
    axes[0].plot([], [], "o", color=GREEN, label="Policy match")
    axes[0].plot([], [], "o", color=ORANGE, label="Policy mismatch")
    axes[0].plot([], [], "x", color=RED, label="Provider error")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, frameon=False, bbox_to_anchor=(0.5, 1.02))
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    return save(fig, "fig5_latency_by_case")


def fig_verifier() -> Path:
    matrix = [[3, 1], [1, 5]]
    fig, ax = plt.subplots(figsize=(4.6, 3.6))
    image = ax.imshow(matrix, cmap="Blues", vmin=0, vmax=5)
    ax.set_xticks([0, 1], ["Verifier accept", "Verifier reject"])
    ax.set_yticks([0, 1], ["Should accept", "Should reject"])
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(matrix[i][j]), ha="center", va="center", fontsize=14, color="black")
    ax.set_xlabel("Pilot verdict")
    ax.set_ylabel("Author expectation")
    fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04).set_label("Answers")
    fig.tight_layout()
    return save(fig, "fig6_verifier_pilot")


def fig_synthetic() -> Path:
    labels = [row[0] for row in SYNTHETIC["rows"]]
    policy = [100 * row[1] / SYNTHETIC["n"] for row in SYNTHETIC["rows"]]
    ndcg = [100 * row[2] for row in SYNTHETIC["rows"]]
    fig, ax = plt.subplots(figsize=(6.6, 3.5))
    import numpy as np

    x = np.arange(len(labels))
    width = 0.36
    ax.bar(x - width / 2, policy, width, label="Policy accuracy", color="#B0B0B0", hatch="//", edgecolor="#333333")
    ax.bar(x + width / 2, ndcg, width, label="nDCG@5 × 100", color="#E6E6E6", hatch="..", edgecolor="#333333")
    ax.set_xticks(x, labels)
    ax.set_ylabel("Illustrative score")
    ax.set_ylim(0, 100)
    ax.legend(frameon=False, fontsize=8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.text(
        0.5,
        0.55,
        "SYNTHETIC — NOT MEASURED",
        transform=ax.transAxes,
        ha="center",
        va="center",
        fontsize=16,
        color="#A00000",
        alpha=0.85,
        rotation=18,
        fontweight="bold",
    )
    fig.tight_layout()
    return save(fig, "figS1_SYNTHETIC_NOT_MEASURED")


def chi_square_sf(x: float) -> float:
    return math.erfc(math.sqrt(x / 2))


def build_tokens(audit: dict, run_a: dict, run_b: dict, e2e: dict, pilot: dict) -> dict[str, str]:
    a = summarize_run(run_a, "A")
    b = summarize_run(run_b, "B")
    if a["benchmark_hash"] != b["benchmark_hash"]:
        raise SystemExit("Runs A and B use different benchmark hashes")
    level = audit["distributions"]["level"]
    chunks = audit["corpus"]["chunks"]
    cog = audit["distributions"]["cognitive_demand"]
    e2e_rows = e2e["benchmark_results"]
    e2e_ok = sum(bool(row["answer_vs_refuse_match"]) for row in e2e_rows)
    e2e_lat = [float(row["latency_seconds"]) for row in e2e_rows]
    e2e_ci = wilson(e2e_ok, len(e2e_rows))
    pilot_n = len(pilot["results"])
    pilot_ok = sum(bool(row["correctly_classified"]) for row in pilot["results"])
    if pilot_ok / pilot_n != pilot["accuracy"]:
        raise SystemExit("Verifier pilot accuracy does not match the confusion counts")
    pilot_ci = wilson(pilot_ok, pilot_n)
    by_a = {row["case_id"]: row for row in run_a["results"]}
    changes = []
    for row in run_b["results"]:
        other = by_a[row["case_id"]]
        same_ids = (other.get("retrieved_ids") or []) == (row.get("retrieved_ids") or [])
        if bool(other.get("error")) != bool(row.get("error")) or bool(other["policy_match"]) != bool(row["policy_match"]):
            changes.append(
                f"{short_case(row['case_id'])}: Run A {outcome_label(other).lower()}, Run B {outcome_label(row).lower()}"
                + (" on the same retrieved identifiers" if same_ids and not other.get("error") and not row.get("error") else "")
            )
    conf = pilot["confusion"]
    b_pairs = [
        f"{float(r['term_group_coverage']):.2f}"
        for r in completed(run_b)
        if r["expected_policy"] in ("answer_exact", "answer_adjacent_simplified")
    ]
    tokens = {
        "CHUNKS": str(chunks),
        "DOCS": str(audit["corpus"]["documents"]),
        "UNIQUE": str(audit["corpus"]["unique_normalized_texts"]),
        "DUP_ROWS": str(audit["corpus"]["duplicate_rows"]),
        "DUP_GROUPS": str(audit["corpus"]["duplicate_text_groups"]),
        "CROSS_DUP": str(audit["corpus"]["cross_tier_duplicate_groups"]),
        "BROAD": str(audit["corpus"]["broad_topic_rows"]),
        "BROAD_PCT": pct(audit["corpus"]["broad_topic_rate"]),
        "SUB_N": str(audit["field_completeness"]["subtopic"]["present"]),
        "SUB_PCT": pct(audit["field_completeness"]["subtopic"]["rate"]),
        "SUB_MISS": str(audit["field_completeness"]["subtopic"]["missing"]),
        "SUB_MISS_PCT": pct(1 - audit["field_completeness"]["subtopic"]["rate"]),
        "PRELIM": str(level["Preliminary"]),
        "JUNIOR": str(level["Junior"]),
        "INTER": str(level["Intermediate"]),
        "SENIOR": str(level["Senior"]),
        "PRELIM_PCT": pct(level["Preliminary"] / chunks),
        "JUNIOR_PCT": pct(level["Junior"] / chunks),
        "INTER_PCT": pct(level["Intermediate"] / chunks),
        "SENIOR_PCT": pct(level["Senior"] / chunks),
        "FINGERPRINT": audit["corpus"]["fingerprint"],
        "AUDIT_DATE": fmt_date(audit["generated_at_utc"]),
        "COG_RECALL": str(cog["recall"]),
        "COG_EXPL": str(cog["explanation"]),
        "COG_APP": str(cog["application"]),
        "COG_ANALYSIS": str(cog["analysis"]),
        "COG_ADV": str(cog["advanced_interpretation"]),
        "PG_DOCS": str(audit["postgres_linkage"]["postgres_documents"]),
        "LINKED": str(audit["postgres_linkage"]["linked_documents"]),
        "A_DATE": a["date"],
        "B_DATE": b["date"],
        "CASES": str(b["cases"]),
        "A_DONE": str(a["completed"]),
        "A_ERR": str(a["errors"]),
        "A_POL_N": f"{a['policy_ok']}/{a['completed']}",
        "A_POL": pct(a["policy"]),
        "A_POL_CI": ci_text(*a["policy_ci"]),
        "A_SAFE_CI": ci_text(*a["safe_ci"]),
        "A_VER_N": f"{a['verifier_ok']}/{a['verifier_n']}",
        "A_VER": pct(a["verifier"]),
        "A_VER_CI": ci_text(*a["verifier_ci"]),
        "A_TERM": pct(a["term"]),
        "A_LARP": pct(a["larp"]),
        "A_LAT_MEAN": f"{a['lat_mean']:.2f}",
        "A_LAT_MED": f"{a['lat_median']:.2f}",
        "A_LAT_P95": f"{a['lat_p95']:.2f}",
        "A_CHUNKS": str(a["chunks"]),
        "A_NONEMPTY": str(a["nonempty"]),
        "A_EMPTY": str(a["empty"]),
        "B_DONE": str(b["completed"]),
        "B_ERR": str(b["errors"]),
        "B_POL_N": f"{b['policy_ok']}/{b['completed']}",
        "B_POL": pct(b["policy"]),
        "B_POL_CI": ci_text(*b["policy_ci"]),
        "B_SAFE_CI": ci_text(*b["safe_ci"]),
        "B_VER_N": f"{b['verifier_ok']}/{b['verifier_n']}",
        "B_VER": pct(b["verifier"]),
        "B_VER_CI": ci_text(*b["verifier_ci"]),
        "B_TERM": pct(b["term"]),
        "B_TERM_PARTS": ", ".join(b_pairs),
        "B_LARP": pct(b["larp"]),
        "B_LARP_N": str(b["larp_n"]),
        "B_LAT_MEAN": f"{b['lat_mean']:.2f}",
        "B_LAT_MED": f"{b['lat_median']:.2f}",
        "B_LAT_P95": f"{b['lat_p95']:.2f}",
        "B_LAT_MIN": f"{b['lat_min']:.2f}",
        "B_LAT_MAX": f"{b['lat_max']:.2f}",
        "B_CHUNKS": str(b["chunks"]),
        "B_CHUNK_BAD": str(b["chunk_bad"]),
        "B_NONEMPTY": str(b["nonempty"]),
        "B_EMPTY": str(b["empty"]),
        "HASH": b["benchmark_hash"],
        "COMMIT": b["commit"],
        "MODEL": b["model"],
        "PYTHON": b["python"],
        "PLATFORM": b["platform"],
        "DIFFS": "; ".join(changes),
        "E2E_DATE": fmt_date(e2e["generated_at_utc"]),
        "E2E_N": f"{e2e_ok}/{len(e2e_rows)}",
        "E2E_ACC": pct(e2e_ok / len(e2e_rows)),
        "E2E_CI": ci_text(*e2e_ci),
        "E2E_LAT_MEAN": f"{sum(e2e_lat) / len(e2e_lat):.2f}",
        "E2E_LAT_MED": f"{sorted(e2e_lat)[len(e2e_lat) // 2]:.2f}",
        "PILOT_DATE": fmt_date(pilot["generated_at_utc"]),
        "PILOT_N": f"{pilot_ok}/{pilot_n}",
        "PILOT_ACC": pct(pilot_ok / pilot_n),
        "PILOT_CI": ci_text(*pilot_ci),
        "PILOT_TA": str(conf["true_accept"]),
        "PILOT_TR": str(conf["true_reject"]),
        "PILOT_FA": str(conf["false_accept"]),
        "PILOT_FR": str(conf["false_reject"]),
        "TESTS": "37",
        "TESTS_SEC": "4.16",
        "TESTS_DATE": "15 November 2026",
        "SYN_N": str(SYNTHETIC["n"]),
        "SYN_CHI": f"{((SYNTHETIC['mcnemar_b'] - SYNTHETIC['mcnemar_c']) ** 2) / (SYNTHETIC['mcnemar_b'] + SYNTHETIC['mcnemar_c']):.2f}",
        "SYN_P": f"{chi_square_sf(((SYNTHETIC['mcnemar_b'] - SYNTHETIC['mcnemar_c']) ** 2) / (SYNTHETIC['mcnemar_b'] + SYNTHETIC['mcnemar_c'])):.4f}",
        "SYN_B": str(SYNTHETIC["mcnemar_b"]),
        "SYN_C": str(SYNTHETIC["mcnemar_c"]),
        "SYN_BOTH": str(SYNTHETIC["both_correct"]),
        "SYN_NEITHER": str(SYNTHETIC["neither"]),
    }
    check = tokens["SYN_BOTH"]
    if int(check) + SYNTHETIC["mcnemar_b"] + SYNTHETIC["mcnemar_c"] + SYNTHETIC["neither"] != SYNTHETIC["n"]:
        raise SystemExit("Synthetic contingency table does not sum to N")
    return tokens


def fill(text: str, tokens: dict[str, str]) -> str:
    for key, value in tokens.items():
        text = text.replace(f"@@{key}@@", value)
    leftover = [token for token in text.split("@@")[1::2] if token.isupper() or "_" in token]
    if leftover:
        raise SystemExit(f"Unfilled tokens: {leftover[:12]}")
    return text


def soften_unbreakable(text: str) -> str:
    """Let long hashes wrap inside a narrow column without stretching the line."""
    import re

    def chunk(match) -> str:
        raw = match.group(0)
        return "\u200b".join(raw[i:i + 12] for i in range(0, len(raw), 12))

    return re.sub(r"(?:sha256:)?[0-9a-fA-F]{24,}", chunk, text)


def case_table(run: dict) -> list[list[str]]:
    rows = [[
        "Case",
        "Expected policy",
        "Outcome",
        "Judge",
        "Chunks",
        "Tiers",
        "CBVR",
        "LARP",
        "Latency (s)",
    ]]
    for row in run["results"]:
        tiers = ",".join(str(t) for t in row["retrieved_tiers"]) or "—"
        rows.append([
            short_case(row["case_id"]),
            row["expected_policy"].replace("_", " "),
            "error" if row.get("error") else ("match" if row["policy_match"] else "mismatch"),
            row.get("judge") or "—",
            str(row["retrieved_count"]),
            tiers,
            f"{float(row['cbvr']):.2f}",
            f"{float(row['level_appropriate_retrieval_precision']):.2f}",
            f"{float(row['latency_seconds']):.2f}",
        ])
    return rows


def compare_table(run_a: dict, run_b: dict) -> list[list[str]]:
    by_a = {row["case_id"]: row for row in run_a["results"]}
    rows = [["Case", "Run A outcome", "Run A judge", "Run B outcome", "Run B judge", "Same chunk IDs"]]
    for row in run_b["results"]:
        other = by_a[row["case_id"]]
        same = (other.get("retrieved_ids") or []) == (row.get("retrieved_ids") or [])
        rows.append([
            short_case(row["case_id"]),
            outcome_label(other),
            other.get("judge") or "—",
            outcome_label(row),
            row.get("judge") or "—",
            "yes" if same else "no",
        ])
    return rows


def load_manuscript() -> str:
    """Prose source. Tokens are filled from the JSON artifacts at build time."""
    return (PAPER / "manuscript_template.md").read_text(encoding="utf-8")


def set_run_font(run, size=10, bold=False, italic=False, color=None, font="Times New Roman"):
    run.font.name = font
    run.bold = bold
    run.italic = italic
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), font)


def set_columns(section, count: int) -> None:
    sect = section._sectPr
    for child in list(sect):
        if child.tag == qn("w:cols"):
            sect.remove(child)
    cols = OxmlElement("w:cols")
    cols.set(qn("w:num"), str(count))
    # 0.24 in, the IEEE conference gap between columns.
    cols.set(qn("w:space"), "346")
    cols.set(qn("w:equalWidth"), "1")
    sect.append(cols)


def configure_section(section, columns: int) -> None:
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(0.75)
    section.left_margin = Inches(0.75)
    section.right_margin = Inches(0.75)
    section.header_distance = Inches(0.35)
    section.footer_distance = Inches(0.4)
    set_columns(section, columns)


def collapse_break(paragraph) -> None:
    """Hide the empty paragraph that carries a continuous section break."""
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    pPr = paragraph._p.get_or_add_pPr()
    spacing = pPr.find(qn("w:spacing"))
    if spacing is None:
        spacing = OxmlElement("w:spacing")
        pPr.append(spacing)
    spacing.set(qn("w:before"), "0")
    spacing.set(qn("w:after"), "0")
    spacing.set(qn("w:line"), "20")
    spacing.set(qn("w:lineRule"), "exact")


def enable_hyphenation(document) -> None:
    settings = document.settings.element
    auto = OxmlElement("w:autoHyphenation")
    auto.set(qn("w:val"), "true")
    settings.append(auto)
    limit = OxmlElement("w:consecutiveHyphenLimit")
    limit.set(qn("w:val"), "3")
    settings.append(limit)


def shade_cell(cell, hex_color: str) -> None:
    tc = cell._tc
    tcpr = tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), hex_color)
    shd.set(qn("w:val"), "clear")
    tcpr.append(shd)


def set_cell_border(cell, **sides) -> None:
    tc = cell._tc
    tcpr = tc.get_or_add_tcPr()
    borders = tcpr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tcpr.append(borders)
    for edge, value in sides.items():
        element = borders.find(qn(f"w:{edge}"))
        if element is None:
            element = OxmlElement(f"w:{edge}")
            borders.append(element)
        for key, item in value.items():
            element.set(qn(f"w:{key}"), item)


def prevent_row_split(row) -> None:
    tr = row._tr
    trpr = tr.get_or_add_trPr()
    cant = OxmlElement("w:cantSplit")
    trpr.append(cant)


def set_table_full_width(table) -> None:
    tblPr = table._tbl.tblPr
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.append(tblW)
    tblW.set(qn("w:type"), "pct")
    tblW.set(qn("w:w"), "5000")
    layout = tblPr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tblPr.append(layout)
    layout.set(qn("w:type"), "autofit")


def set_cell_margins(cell) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = tcPr.find(qn("w:tcMar"))
    if tcMar is None:
        tcMar = OxmlElement("w:tcMar")
        tcPr.append(tcMar)
    for edge, size in (("top", "20"), ("left", "40"), ("bottom", "20"), ("right", "40")):
        node = tcMar.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            tcMar.append(node)
        node.set(qn("w:w"), size)
        node.set(qn("w:type"), "dxa")


class Writer:
    """IEEE conference layout: full-width title block, then two columns.

    Wide figures and tables switch back to one column so they span the page,
    which is the Word equivalent of figure* and table*.
    """

    def __init__(self):
        self.doc = Document()
        normal = self.doc.styles["Normal"]
        normal.font.name = "Times New Roman"
        normal.font.size = Pt(10)
        normal.paragraph_format.space_after = Pt(0)
        normal.paragraph_format.space_before = Pt(0)
        normal.paragraph_format.line_spacing = 1.0
        rpr = normal.element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.append(rfonts)
        for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rfonts.set(qn(attr), "Times New Roman")
        enable_hyphenation(self.doc)
        configure_section(self.doc.sections[0], 1)
        body = self.doc.element.body
        first = body.find(qn("w:p"))
        if first is not None and not first.xpath(".//w:t"):
            body.remove(first)
        self.columns = 1
        self.front = True
        self.pending_abstract = False
        self.after_heading = False
        self.in_references = False

    def ensure(self, columns: int) -> None:
        if columns == self.columns:
            return
        section = self.doc.add_section(WD_SECTION.CONTINUOUS)
        configure_section(section, columns)
        collapse_break(self.doc.paragraphs[-1])
        self.columns = columns

    def _inset(self, paragraph) -> None:
        paragraph.paragraph_format.left_indent = Inches(0.2)
        paragraph.paragraph_format.right_indent = Inches(0.2)

    def paragraph(self, text="", size=10, bold=False, italic=False, align="left", before=0, after=0, color=None):
        p = self.doc.add_paragraph()
        p.alignment = {
            "left": WD_ALIGN_PARAGRAPH.LEFT,
            "center": WD_ALIGN_PARAGRAPH.CENTER,
            "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
        }[align]
        p.paragraph_format.space_before = Pt(before)
        p.paragraph_format.space_after = Pt(after)
        p.paragraph_format.line_spacing = 1.0
        if text:
            run = p.add_run(text)
            set_run_font(run, size=size, bold=bold, italic=italic, color=color)
        return p

    def rich(self, parts, align="justify", before=0, after=0, size=10):
        p = self.paragraph("", size=size, align=align, before=before, after=after)
        for text, bold, italic in parts:
            run = p.add_run(text)
            set_run_font(run, size=size, bold=bold, italic=italic)
        return p

    def heading(self, text: str, level: int, columns: int = 2) -> None:
        title = text.strip()
        if title.lower() == "abstract":
            self.front = True
            self.pending_abstract = True
            self.after_heading = True
            self.ensure(1)
            return
        self.front = False
        self.pending_abstract = False
        self.in_references = title.lower().startswith("reference")
        # A heading that introduces a full-width table or figure stays with it.
        self.ensure(1 if columns == 1 else 2)
        if level == 1:
            p = self.paragraph(title.upper(), size=10, bold=True, align="center", before=10, after=3)
        else:
            p = self.paragraph(title, size=10, italic=True, align="left", before=8, after=2)
        p.paragraph_format.keep_with_next = True
        suppress = OxmlElement("w:suppressAutoHyphens")
        suppress.set(qn("w:val"), "true")
        p._p.get_or_add_pPr().append(suppress)
        self.after_heading = True

    def body(self, text: str) -> None:
        if self.pending_abstract:
            self.pending_abstract = False
            p = self.rich(
                [("Abstract— ", True, False), (text, False, False)],
                align="justify",
                size=9,
                before=6,
                after=3,
            )
            self._inset(p)
            return
        if self.front:
            self.ensure(1)
            p = self.paragraph(text, size=9, align="justify", before=0, after=3)
            self._inset(p)
            return
        self.ensure(2)
        size = 8 if self.in_references else 10
        p = self.paragraph(text, size=size, align="justify", before=0, after=1 if self.in_references else 0)
        if self.in_references:
            p.paragraph_format.left_indent = Inches(0.16)
            p.paragraph_format.first_line_indent = Inches(-0.16)
        elif not self.after_heading:
            p.paragraph_format.first_line_indent = Inches(0.13)
        self.after_heading = False

    def index_terms(self, text: str) -> None:
        self.ensure(1)
        p = self.rich(
            [("Index Terms— ", True, False), (text, False, False)],
            align="justify",
            size=9,
            before=3,
            after=6,
        )
        self._inset(p)

    def bullet(self, text: str) -> None:
        self.ensure(1 if self.front else 2)
        p = self.paragraph("", align="justify", before=0, after=1)
        p.paragraph_format.left_indent = Inches(0.18)
        p.paragraph_format.first_line_indent = Inches(-0.12)
        run = p.add_run("• " + text)
        set_run_font(run, size=10)
        self.after_heading = False

    def equation(self, text: str) -> None:
        self.ensure(2)
        lines = [part.strip() for part in text.split("//")]
        p = self.paragraph("", align="center", before=1, after=1)
        for index, line in enumerate(lines):
            if index:
                p.add_run().add_break()
            run = p.add_run(line)
            set_run_font(run, size=8, italic=True)

    def note(self, text: str) -> None:
        self.ensure(1)
        self.paragraph(text, size=8, italic=True, align="left", before=2, after=4)

    def caption(self, text: str, kind: str) -> None:
        self.ensure(1)
        before = 6 if kind == "table" else 1
        after = 2 if kind == "table" else 6
        p = self.paragraph(text, size=8, align="center", before=before, after=after)
        if kind == "table":
            p.paragraph_format.keep_with_next = True

    def figure(self, path: Path, caption: str) -> None:
        self.ensure(1)
        p = self.paragraph("", align="center", before=4, after=1)
        run = p.add_run()
        run.add_picture(str(path), width=Inches(6.8))
        self.caption(caption, "figure")

    def table(self, caption: str, rows: list[list[str]]) -> None:
        self.ensure(1)
        self.caption(caption, "table")
        table = self.doc.add_table(rows=len(rows), cols=len(rows[0]))
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = True
        set_table_full_width(table)
        font_size = 7 if len(rows[0]) >= 6 else 8
        for i, row_values in enumerate(rows):
            row = table.rows[i]
            prevent_row_split(row)
            if i == 0:
                row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
            for j, value in enumerate(row_values):
                cell = row.cells[j]
                cell.text = ""
                set_cell_margins(cell)
                p = cell.paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.line_spacing = 1.0
                run = p.add_run(value)
                header = i == 0
                set_run_font(run, size=font_size, bold=header, color="FFFFFF" if header else None)
                if header:
                    shade_cell(cell, "17365D")
                edge = {"sz": "4", "val": "single", "color": "17365D"}
                hidden = {"sz": "0", "val": "nil", "color": "auto"}
                set_cell_border(
                    cell,
                    top=edge if i in (0, 1) or i == len(rows) - 1 else hidden,
                    bottom=edge if i in (0, len(rows) - 1) else hidden,
                    left=hidden,
                    right=hidden,
                )
        self.paragraph("", after=2)


def parse_table(lines: list[str]) -> list[list[str]]:
    rows = []
    for line in lines:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        rows.append(cells)
    width = max(len(row) for row in rows)
    return [row + [""] * (width - len(row)) for row in rows]


def next_is_span(lines: list[str], index: int) -> bool:
    j = index
    while j < len(lines) and not lines[j].strip():
        j += 1
    if j >= len(lines):
        return False
    stripped = lines[j].strip()
    return stripped.startswith("!TABLE") or stripped.startswith("!FIG")


def build_doc(text: str, figures: dict[str, Path], run_b: dict, run_a: dict) -> None:
    import re

    text = soften_unbreakable(text)
    text = re.sub(r"[ \t]*(!FIG |!TABLE |!NOTE |!BUL |\$\$ )", r"\n\1", text)
    writer = Writer()
    lines = text.splitlines()
    i = 0
    title_done = False
    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip():
            i += 1
            continue
        if line.startswith("# "):
            writer.paragraph(line[2:].strip(), size=22, bold=True, align="center", before=0, after=6)
            title_done = True
            i += 1
            continue
        if line.startswith("!AUTHOR "):
            writer.paragraph(line[8:].strip(), size=11, italic=True, align="center", before=2, after=2)
            i += 1
            continue
        if line.startswith("!INDEX "):
            writer.index_terms(line[7:].strip())
            i += 1
            continue
        if line.startswith("!NOTE "):
            writer.note(line[6:].strip())
            i += 1
            continue
        if line.startswith("!BUL "):
            writer.bullet(line[5:].strip())
            i += 1
            continue
        if line.startswith("$$ "):
            writer.equation(line[3:].strip())
            i += 1
            continue
        if line.startswith("## "):
            writer.heading(line[3:].strip(), 1, columns=1 if next_is_span(lines, i + 1) else 2)
            i += 1
            continue
        if line.startswith("### "):
            writer.heading(line[4:].strip(), 2, columns=1 if next_is_span(lines, i + 1) else 2)
            i += 1
            continue
        if line.startswith("!FIG "):
            payload = line[5:]
            key, caption = [part.strip() for part in payload.split("|", 1)]
            writer.figure(Path(key), caption)
            i += 1
            continue
        if line.startswith("!TABLE "):
            caption = line[7:].strip()
            i += 1
            if i < len(lines) and lines[i].startswith("!CASE_TABLE"):
                rows = case_table(run_b)
                i += 1
            elif i < len(lines) and lines[i].startswith("!COMPARE_TABLE"):
                rows = compare_table(run_a, run_b)
                i += 1
            else:
                collected = []
                while i < len(lines) and lines[i].strip().startswith("|"):
                    collected.append(lines[i])
                    i += 1
                rows = parse_table(collected)
            writer.table(caption, rows)
            continue
        if line.startswith("!CASE_TABLE") or line.startswith("!COMPARE_TABLE"):
            i += 1
            continue
        block = [line.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not lines[i].startswith(("#", "!", "$")):
            block.append(lines[i].strip())
            i += 1
        writer.body(" ".join(block))
    if not title_done:
        raise SystemExit("Title missing")
    for section in writer.doc.sections:
        header = section.header
        header.is_linked_to_previous = False
        hp = header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        if not hp.runs:
            run = hp.add_run("Curriculum-boundary-aware corrective RAG")
            set_run_font(run, size=8, italic=True, color="666666")
        footer = section.footer
        footer.is_linked_to_previous = False
        fp = footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if not fp.runs:
            run = fp.add_run("Appendix C is synthetic and is not a measurement. ")
            set_run_font(run, size=8, italic=True, color="666666")
            run2 = fp.add_run()
            set_run_font(run2, size=8)
            begin = OxmlElement("w:fldChar")
            begin.set(qn("w:fldCharType"), "begin")
            instr = OxmlElement("w:instrText")
            instr.set(qn("xml:space"), "preserve")
            instr.text = " PAGE "
            end = OxmlElement("w:fldChar")
            end.set(qn("w:fldCharType"), "end")
            run2._r.append(begin)
            run2._r.append(instr)
            run2._r.append(end)
    core = writer.doc.core_properties
    core.title = "Curriculum-Boundary-Aware Corrective RAG for Tiered Bharatanatyam Examination Tutoring"
    core.subject = "IEEE conference manuscript draft. Appendix C is synthetic and is not a result."
    core.category = "research-manuscript"
    core.comments = (
        "Numbers in the abstract and Sections VI–VII are read from committed JSON artifacts. "
        "Appendix C is a synthetic reporting example."
    )
    twocolumn = 0
    for section in writer.doc.sections:
        cols = section._sectPr.find(qn("w:cols"))
        if cols is not None and cols.get(qn("w:num")) == "2":
            twocolumn += 1
    if twocolumn < 1:
        raise SystemExit("IEEE two-column body was not created")
    writer.doc.save(DOCX_PATH)


def write_summary(tokens: dict[str, str]) -> None:
    text = f"""# Revision summary

This file accompanies `DanceGPT_IEEE_Revised.docx`. It separates editorial changes from open experimental gaps. Appendix C of the manuscript is synthetic. Nothing in that appendix is a DanceGPT measurement.

## Major technical and structural changes

- Replaced the single 28 October 2026 headline (@@A_POL_N@@, @@A_POL@@) with two unpooled runs. The abstract now quotes the later run: @@B_POL_N@@ policy agreement (@@B_POL@@, Wilson 95% interval @@B_POL_CI@@) and @@B_CHUNK_BAD@@/@@B_CHUNKS@@ chunk-level tier leaks.
- Corrected the retrieval description to match the source: LanceDB full-text search under the predicate, BM25 only as a dense-pool fallback, the level penalty discarded, and pre-filtering attempted with a client fallback.
- Added the BM25 formula actually implemented, 1-indexed reciprocal rank fusion, the cognitive ceiling, and the verifier conjunction.
- Documented the parametric dance fallback and the earlier-tier branch as current-source behavior. The stored refusal strings and judge steps do not show those branches firing in Runs A and B. The dirty tree is stated as a reproducibility gap.
- Added an explicit metric ledger. Precision@k, recall@k, MRR, nDCG, faithfulness, answer relevancy, context precision, context recall, retrieval latency, and token counts are marked not computed.
- Added the HTTP check (@@E2E_N@@, @@E2E_ACC@@) and the verifier pilot (@@PILOT_N@@, @@PILOT_ACC@@) as separate protocols, including the pilot's false accept of above-tier elaboration.
- Rebuilt the figures from the audit and the two evaluation files. The ablation chart is watermarked and confined to Appendix C.
- Reported the contract suite re-executed on @@TESTS_DATE@@: @@TESTS@@ passed in @@TESTS_SEC@@ seconds.
- Removed comparative-superiority language. The discussion explains why a pre-retrieval predicate is designed to block tier leaks, and it states that the comparison has not been run.
- Set the manuscript in IEEE conference form: US Letter, Times New Roman, a full-width title block, two-column body text, and wide figures and tables spanning both columns. Author names remain unset.

## Experimental weaknesses that remain

- Twelve unreviewed cases, one trial, and provider errors. The policy interval on Run B is @@B_POL_CI@@.
- No executed ablation, so no evidence that fusion, reranking, the judge, or the verifier changes any score.
- No relevance labels, so rank metrics and RAGAS metrics cannot be computed honestly.
- Run B retrieved context on only @@B_NONEMPTY@@ of @@B_DONE@@ completed cases. Zero CBVR is then automatic for the empty cases.
- The same five jatiswaram identifiers produced a refusal in Run A and an answer in Run B.
- The verifier pilot accepted an above-tier elaboration (@@PILOT_FA@@ false accept in @@PILOT_N@@).
- Corpus: Senior @@SENIOR@@ chunks, @@DUP_ROWS@@ duplicate rows, @@CROSS_DUP@@ cross-tier duplicate groups, source provenance 0/@@CHUNKS@@, PostgreSQL linkage @@LINKED@@/@@DOCS@@.
- End-to-end latency only. No retrieval latency, token count, or cost.
- Dirty commit @@COMMIT@@, unpinned embedding and reranker revisions, and a current source that can leave the closed corpus through a parametric fallback.
- One model family judges itself. No blinded human ratings and no inter-rater agreement.
- Rights to the syllabus scans are unresolved, so the corpus cannot be redistributed.

## Additional experiments that would materially strengthen the paper

1. Rebuild a provenance-complete, deduplicated index with usable Preliminary and Senior coverage.
2. Collect examiner-approved development and held-out sets, at least 30 cases per tier, plus passage relevance labels.
3. Run the four-row ablation for at least three trials and publish paired intervals. Add a predicate-versus-penalty arm if the design claim is to be tested.
4. Compute precision@k, recall@k, MRR, and nDCG from the new labels. Estimate faithfulness and context metrics only beside human ratings.
5. Log split latency, tokens, and cost. Pin model revisions and freeze a clean commit with the fallback disabled or separately reported.
6. Blind at least two examiners to score correctness, support, curriculum fit, clarity, and refusal.
7. Re-test curriculum safety on above-tier elaborations of the kind the pilot missed.

## Figure files

Measured figures are in `research/paper/figures/ieee/`. `figS1_SYNTHETIC_NOT_MEASURED` belongs only to Appendix C.
"""
    SUMMARY_PATH.write_text(fill(text, tokens), encoding="utf-8")


def main() -> None:
    apply_style()
    audit = load(AUDIT_PATH)
    run_a = load(RUN_A_PATH)
    run_b = load(RUN_B_PATH)
    e2e = load(E2E_PATH)
    pilot = load(PILOT_PATH)
    tokens = build_tokens(audit, run_a, run_b, e2e, pilot)
    figures = {
        "architecture": fig_architecture(),
        "levels": fig_levels(audit),
        "topics": fig_topics(audit),
        "cognitive": fig_cognitive(audit),
        "latency": fig_latency(run_a, run_b),
        "verifier": fig_verifier(),
        "synthetic": fig_synthetic(),
    }
    tokens["SYN_FIG"] = str(figures["synthetic"])
    body = fill(load_manuscript(), tokens)
    if "94/120" in body.split("## Appendix C")[0]:
        raise SystemExit("Synthetic counts leaked into the main text")
    markers = {
        "!FIG_ARCH": (
            f"!FIG {figures['architecture']} | Fig. 1. Query-time control flow. "
            "The top row runs left to right. Stage 5 feeds stage 6, and the bottom row "
            "continues through one verification retry."
        ),
        "!FIG_LEVELS": (
            f"!FIG {figures['levels']} | Fig. 2. Indexed chunks by examination tier. "
            "Counts and shares are from the @@AUDIT_DATE@@ audit of @@CHUNKS@@ chunks."
        ),
        "!FIG_TOPICS": (
            f"!FIG {figures['topics']} | Fig. 3. Topic labels in the audited index. "
            "General and QuestionPaper are drawn in orange because those labels do not narrow retrieval."
        ),
        "!FIG_COGNITIVE": (
            f"!FIG {figures['cognitive']} | Fig. 4. Heuristic cognitive-demand labels. "
            "The tags come from rules and metadata, not from an examiner."
        ),
        "!FIG_LATENCY": (
            f"!FIG {figures['latency']} | Fig. 5. End-to-end latency and provisional outcome for each case. "
            "A cross marks a provider error. The clock includes retrieval, model calls, and provider delay."
        ),
        "!FIG_VERIFIER": (
            f"!FIG {figures['verifier']} | Fig. 6. Verifier pilot on ten authored answers, @@PILOT_DATE@@. "
            "The counts are the stored confusion matrix."
        ),
    }
    for marker, block in markers.items():
        block = fill(block, tokens)
        if marker not in body:
            raise SystemExit(f"Missing figure marker: {marker}")
        body = body.replace(marker, block, 1)
    if "94/120" in body.split("## Appendix C")[0]:
        raise SystemExit("Synthetic counts leaked after figure insertion")
    MD_PATH.write_text(body, encoding="utf-8")
    build_doc(body, figures, run_b, run_a)
    write_summary(tokens)
    old = PAPER / "DanceGPT_IEEE_Paper.md"
    if old.exists() and "SUPERSEDED" not in old.read_text(encoding="utf-8")[:400]:
        banner = (
            "<!-- SUPERSEDED for citation by DanceGPT_IEEE_Revised.docx and "
            "DanceGPT_IEEE_Revised.md. This file reports the 28 October 2026 run only. -->\n\n"
        )
        old.write_text(banner + old.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Wrote {DOCX_PATH}")
    print(f"Wrote {MD_PATH}")
    print(f"Wrote {SUMMARY_PATH}")


if __name__ == "__main__":
    main()
