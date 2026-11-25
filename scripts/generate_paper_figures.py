#!/usr/bin/env python3
"""Generate IEEE-friendly SVG figures from research artifacts.

All quantitative plots read committed JSON artifacts. The architecture figure
is derived from the implemented pipeline and contains no performance data.
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
from typing import Iterable

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_AUDIT = PROJECT_ROOT / "research" / "artifacts" / "dataset_audit.json"
DEFAULT_EVAL = PROJECT_ROOT / "research" / "artifacts" / "evaluation_full.json"
DEFAULT_OUTPUT = PROJECT_ROOT / "research" / "paper" / "figures"

NAVY = "#17365D"
BLUE = "#4472C4"
LIGHT_BLUE = "#D9EAF7"
ORANGE = "#ED7D31"
GRAY = "#666666"
LIGHT_GRAY = "#E7E6E6"
DARK = "#202020"
GREEN = "#548235"
RED = "#C00000"
WHITE = "#FFFFFF"


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _write_svg(path: Path, width: int, height: int, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">
<style>
  text {{ font-family: Arial, Helvetica, sans-serif; fill: {DARK}; }}
  .title {{ font-size: 24px; font-weight: 700; }}
  .subtitle {{ font-size: 14px; fill: {GRAY}; }}
  .label {{ font-size: 15px; }}
  .value {{ font-size: 14px; font-weight: 700; }}
  .small {{ font-size: 12px; fill: {GRAY}; }}
  .boxTitle {{ font-size: 15px; font-weight: 700; }}
  .boxText {{ font-size: 12px; }}
</style>
<rect width="100%" height="100%" fill="{WHITE}"/>
{body}
</svg>
"""
    path.write_text(svg, encoding="utf-8")


def horizontal_bar_chart(
    path: Path,
    title: str,
    subtitle: str,
    labels: list[str],
    values: list[float],
    *,
    value_suffix: str = "",
    colors: list[str] | None = None,
    source: str,
    width: int = 1000,
) -> None:
    if not labels or len(labels) != len(values):
        raise ValueError("labels and values must be non-empty and aligned")
    row_h = 42
    top = 100
    left = 245
    right = 100
    height = top + row_h * len(labels) + 70
    chart_w = width - left - right
    maximum = max(values) or 1
    elements = [
        f'<text x="28" y="38" class="title">{_esc(title)}</text>',
        f'<text x="28" y="65" class="subtitle">{_esc(subtitle)}</text>',
    ]
    for index, (label, value) in enumerate(zip(labels, values)):
        y = top + index * row_h
        bar_w = chart_w * value / maximum
        color = (colors or [BLUE])[index % len(colors or [BLUE])]
        elements.extend(
            [
                f'<text x="{left - 12}" y="{y + 20}" text-anchor="end" class="label">{_esc(label)}</text>',
                f'<rect x="{left}" y="{y + 4}" width="{chart_w}" height="23" fill="{LIGHT_GRAY}"/>',
                f'<rect x="{left}" y="{y + 4}" width="{bar_w:.2f}" height="23" fill="{color}"/>',
                f'<text x="{min(left + bar_w + 9, width - 55):.2f}" y="{y + 21}" class="value">{value:g}{_esc(value_suffix)}</text>',
            ]
        )
    elements.append(
        f'<text x="28" y="{height - 20}" class="small">{_esc(source)}</text>'
    )
    _write_svg(path, width, height, "\n".join(elements))


def _box(
    x: int,
    y: int,
    width: int,
    height: int,
    title: str,
    lines: Iterable[str],
    fill: str = LIGHT_BLUE,
) -> str:
    text = [
        f'<rect x="{x}" y="{y}" rx="7" ry="7" width="{width}" height="{height}" fill="{fill}" stroke="{NAVY}" stroke-width="1.5"/>',
        f'<text x="{x + width / 2}" y="{y + 25}" text-anchor="middle" class="boxTitle">{_esc(title)}</text>',
    ]
    for index, line in enumerate(lines):
        text.append(
            f'<text x="{x + width / 2}" y="{y + 45 + index * 16}" text-anchor="middle" class="boxText">{_esc(line)}</text>'
        )
    return "\n".join(text)


def _arrow(x1: int, y1: int, x2: int, y2: int, label: str = "") -> str:
    parts = [
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{NAVY}" stroke-width="2" marker-end="url(#arrow)"/>'
    ]
    if label:
        parts.append(
            f'<text x="{(x1 + x2) / 2}" y="{(y1 + y2) / 2 - 7}" text-anchor="middle" class="small">{_esc(label)}</text>'
        )
    return "\n".join(parts)


def architecture_figure(path: Path) -> None:
    defs = f"""<defs>
  <marker id="arrow" markerWidth="9" markerHeight="7" refX="8" refY="3.5" orient="auto">
    <polygon points="0 0, 9 3.5, 0 7" fill="{NAVY}"/>
  </marker>
</defs>"""
    elements = [
        defs,
        '<text x="28" y="38" class="title">DanceGPT curriculum-boundary RAG pipeline</text>',
        '<text x="28" y="65" class="subtitle">Implemented query-time control flow; all retrieval predicates execute before ANN/FTS limits</text>',
        _box(30, 105, 150, 78, "Query", ["question", "student level"]),
        _box(225, 105, 165, 78, "Rewrite", ["topic + subtopic", "cognitive demand"]),
        _box(435, 93, 190, 102, "Hard curriculum gate", ["exact tier + topic", "exact tier without topic", "adjacent only if needed"], LIGHT_BLUE),
        _box(675, 93, 190, 102, "Hybrid retrieval", ["BGE-M3 dense", "BM25 + RRF", "cross-encoder rerank"]),
        _box(675, 260, 190, 102, "Curriculum judge", ["ALIGNED / AMBIGUOUS", "ADVANCED / IRRELEVANT", "corrective re-retrieval"], "#FFF2CC"),
        _box(435, 260, 190, 102, "Generator", ["tier-conditioned prompt", "configured Groq model", "evidence only"]),
        _box(225, 260, 165, 102, "Answer verifier", ["supported", "correct", "curriculum-safe"], "#E2F0D9"),
        _box(30, 272, 150, 78, "Outcome", ["answer", "or refusal"], "#E2F0D9"),
        _arrow(180, 144, 225, 144),
        _arrow(390, 144, 435, 144),
        _arrow(625, 144, 675, 144),
        _arrow(770, 195, 770, 260),
        _arrow(675, 311, 625, 311),
        _arrow(435, 311, 390, 311),
        _arrow(225, 311, 180, 311),
        _arrow(690, 278, 625, 190, "re-retrieve"),
        f'<text x="28" y="410" class="small">Source: implemented control flow in ai/rag.py and ai/lancedb_client.py.</text>',
    ]
    _write_svg(path, 900, 435, "\n".join(elements))


def generate(audit_path: Path, eval_path: Path, output_dir: Path) -> list[Path]:
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    output_dir.mkdir(parents=True, exist_ok=True)
    generated: list[Path] = []

    architecture = output_dir / "fig1_pipeline_architecture.svg"
    architecture_figure(architecture)
    generated.append(architecture)

    level = audit["distributions"]["level"]
    level_order = ["Preliminary", "Junior", "Intermediate", "Senior"]
    level_path = output_dir / "fig2_chunks_by_level.svg"
    horizontal_bar_chart(
        level_path,
        "Indexed syllabus chunks by exam level",
        f"Total n={audit['corpus']['chunks']} chunks; substantial level imbalance",
        level_order,
        [level.get(name, 0) for name in level_order],
        colors=[ORANGE, BLUE, NAVY, RED],
        source=(
            "Source: research/artifacts/dataset_audit.json; "
            f"corpus {audit['corpus']['fingerprint'][:23]}…"
        ),
    )
    generated.append(level_path)

    completeness = audit["field_completeness"]
    quality_labels = [
        "Tier",
        "Topic",
        "Cognitive demand",
        "Subtopic",
        "Source provenance",
        "PostgreSQL document linkage",
        "Unique text rows",
    ]
    quality_values = [
        round(completeness["tier"]["rate"] * 100, 1),
        round(completeness["topic"]["rate"] * 100, 1),
        round(completeness["cognitive_demand"]["rate"] * 100, 1),
        round(completeness["subtopic"]["rate"] * 100, 1),
        round(completeness["source"]["rate"] * 100, 1),
        round(audit["postgres_linkage"].get("lancedb_link_rate", 0) * 100, 1),
        round(
            audit["corpus"]["unique_normalized_texts"]
            / audit["corpus"]["chunks"]
            * 100,
            1,
        ),
    ]
    quality_path = output_dir / "fig3_metadata_quality.svg"
    horizontal_bar_chart(
        quality_path,
        "Corpus metadata and uniqueness quality",
        "Percentage of indexed chunks or documents satisfying each property",
        quality_labels,
        quality_values,
        value_suffix="%",
        colors=[GREEN, GREEN, GREEN, ORANGE, RED, RED, ORANGE],
        source="Source: research/artifacts/dataset_audit.json; percentages are derived from 539 indexed chunks and 32 document IDs.",
    )
    generated.append(quality_path)

    topics = audit["distributions"]["topic"]
    topic_path = output_dir / "fig4_topic_distribution.svg"
    horizontal_bar_chart(
        topic_path,
        "Indexed chunks by topic label",
        f"Broad General and QuestionPaper labels account for {audit['corpus']['broad_topic_rate'] * 100:.1f}% of the corpus",
        list(topics.keys()),
        list(topics.values()),
        colors=[ORANGE if key in {"General", "QuestionPaper"} else BLUE for key in topics],
        source="Source: research/artifacts/dataset_audit.json; all topic labels shown.",
    )
    generated.append(topic_path)

    cognitive = audit["distributions"]["cognitive_demand"]
    cognitive_path = output_dir / "fig5_cognitive_demand.svg"
    horizontal_bar_chart(
        cognitive_path,
        "Heuristic cognitive-demand labels",
        "Labels are rule-derived metadata, not human annotations",
        list(cognitive.keys()),
        list(cognitive.values()),
        colors=[BLUE, NAVY, ORANGE, ORANGE, RED],
        source="Source: research/artifacts/dataset_audit.json; n=539 chunks.",
    )
    generated.append(cognitive_path)

    if eval_path.exists():
        report = json.loads(eval_path.read_text(encoding="utf-8"))
        summary = report["summary"]
        verifier_n = sum(
            row.get("verifier_pass") is not None for row in report["results"]
        )
        eval_labels = [
            "Policy accuracy",
            "Zero-CBVR cases",
            "Verifier pass",
            "Answer term coverage",
            "Level-appropriate precision",
        ]
        eval_values = [
            round((summary.get("policy_accuracy") or 0) * 100, 1),
            round((summary.get("zero_cbvr_rate") or 0) * 100, 1),
            round((summary.get("answer_verifier_pass_rate") or 0) * 100, 1),
            round((summary.get("mean_answer_term_coverage") or 0) * 100, 1),
            round(
                (summary.get("mean_level_appropriate_retrieval_precision") or 0)
                * 100,
                1,
            ),
        ]
        eval_chart = output_dir / "fig6_exploratory_evaluation.svg"
        horizontal_bar_chart(
            eval_chart,
            "Exploratory end-to-end evaluation",
            (
                f"Full pipeline; {summary['completed']}/{summary['cases']} completed, "
                f"verifier n={verifier_n}; one trial; labels are not SME-approved"
            ),
            eval_labels,
            eval_values,
            value_suffix="%",
            colors=[BLUE, GREEN, GREEN, ORANGE, NAVY],
            source=(
                "Source: research/artifacts/evaluation_full.json. "
                "Exploratory only; not a publication-grade result."
            ),
        )
        generated.append(eval_chart)

    return generated


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, default=DEFAULT_AUDIT)
    parser.add_argument("--evaluation", type=Path, default=DEFAULT_EVAL)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    generated = generate(args.audit, args.evaluation, args.output_dir)
    for path in generated:
        print(path.relative_to(PROJECT_ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
