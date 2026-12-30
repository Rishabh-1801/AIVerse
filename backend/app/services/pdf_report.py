from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


NAVY = colors.HexColor("#0f172a")
ELECTRIC = colors.HexColor("#4f46e5")
BLUE = colors.HexColor("#2563eb")
SLATE = colors.HexColor("#475569")
LIGHT_BG = colors.HexColor("#f1f5f9")
BORDER = colors.HexColor("#cbd5e1")
AMBER = colors.HexColor("#d97706")


def generate_research_pdf(
    output_path: Path,
    *,
    title: str,
    objective: str,
    methodology: str,
    limitations: str,
    conclusions: str,
    summary: dict[str, Any],
    is_demo: bool = False,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=0.7 * inch,
        rightMargin=0.7 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.65 * inch,
        title=title,
        author="AIVerse Research Lab",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("AIVerseTitle", parent=styles["Heading1"], fontSize=20, textColor=NAVY, spaceAfter=6)
    subtitle_style = ParagraphStyle("AIVerseSub", parent=styles["Normal"], fontSize=9.5, textColor=SLATE, spaceAfter=14)
    h2_style = ParagraphStyle("AIVerseH2", parent=styles["Heading2"], fontSize=13, textColor=ELECTRIC, spaceBefore=14, spaceAfter=6)
    body_style = ParagraphStyle("AIVerseBody", parent=styles["Normal"], fontSize=9.5, leading=14, textColor=colors.HexColor("#1e293b"), spaceAfter=8)
    demo_style = ParagraphStyle("DemoWarn", parent=styles["Normal"], fontSize=9, textColor=AMBER, backColor=colors.HexColor("#fef3c7"), borderPadding=6, spaceAfter=12)

    story = []
    story.append(Paragraph("AIVerse — AI Model Research & Evaluation Lab", subtitle_style))
    story.append(Paragraph(title, title_style))
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    story.append(Paragraph(f"Generated: {ts} | Experiment: {summary.get('experiment_name', 'Portfolio Summary')}", subtitle_style))

    if is_demo or summary.get("contains_demo_data"):
        story.append(
            Paragraph(
                "<b>DATA INTEGRITY NOTICE:</b> This report includes clearly labeled Local Demo Mode records. "
                "Do not interpret demo figures as live production benchmarks.",
                demo_style,
            )
        )

    story.append(Paragraph("1. Experiment Objective", h2_style))
    story.append(Paragraph(objective or "Evaluate and compare LLM accuracy, grounding faithfulness, latency, token usage, and estimated cost.", body_style))

    # Dataset / Scope info
    dataset_info = summary.get("dataset_info") or {}
    if dataset_info:
        story.append(Paragraph("2. Dataset & Experiment Configuration", h2_style))
        ds_table = Table(
            [
                ["Parameter", "Value"],
                ["Dataset", str(dataset_info.get("name", "N/A"))],
                ["Version", str(dataset_info.get("version", "N/A"))],
                ["Items Evaluated", str(dataset_info.get("item_count", "N/A"))],
                ["Scoring Method", str(summary.get("scoring_method", "Mixed (ground-truth + automated heuristic)"))],
            ],
            colWidths=[2.0 * inch, 4.8 * inch],
        )
        ds_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(ds_table)

    story.append(Paragraph("3. Methodology", h2_style))
    story.append(
        Paragraph(
            methodology
            or "Responses are evaluated using deterministic token Precision/Recall/F1, ROUGE-L, TF-IDF cosine semantic similarity, "
            "context faithfulness, claim-level hallucination checks, safety pattern verification, latency profiling, and configurable token pricing. "
            "Automated heuristic metrics are explicitly separated from verified ground-truth accuracy.",
            body_style,
        )
    )

    models_data = summary.get("models") or []
    story.append(Paragraph("4. Evaluation Results Summary", h2_style))
    if models_data:
        rows = [["Model", "Accuracy", "F1", "Faithful.", "Halluc. %", "Latency (ms)", "Cost (USD)", "Mode"]]
        for m in models_data:
            rows.append(
                [
                    str(m.get("model_name", ""))[:26],
                    f"{m['accuracy'] * 100:.1f}%" if m.get("accuracy") is not None else "N/A",
                    f"{m['f1_score'] * 100:.1f}%" if m.get("f1_score") is not None else "N/A",
                    f"{m['faithfulness'] * 100:.1f}%" if m.get("faithfulness") is not None else "N/A",
                    f"{m['hallucination_rate'] * 100:.1f}%" if m.get("hallucination_rate") is not None else "N/A",
                    f"{m['avg_latency_ms']:.0f}" if m.get("avg_latency_ms") is not None else "N/A",
                    f"${m.get('estimated_cost_usd', 0.0):.5f}",
                    str(m.get("execution_mode", "demo")).upper(),
                ]
            )
        table = Table(rows, colWidths=[1.65 * inch, 0.72 * inch, 0.62 * inch, 0.72 * inch, 0.72 * inch, 0.85 * inch, 0.82 * inch, 0.65 * inch])
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.8),
                    ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                    ("ALIGN", (0, 0), (0, -1), "LEFT"),
                    ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(table)
        story.append(Spacer(1, 14))

        # Vector bar chart comparing model accuracy / faithfulness
        chart_vals = [round((m.get("accuracy") or m.get("semantic_similarity") or 0) * 100, 1) for m in models_data[:8]]
        chart_labels = [str(m.get("model_name", ""))[:12] for m in models_data[:8]]
        if any(v > 0 for v in chart_vals):
            drawing = Drawing(470, 180)
            drawing.add(String(10, 165, "Model Primary Score Comparison (%)", fontName="Helvetica-Bold", fontSize=10, fillColor=NAVY))
            bc = VerticalBarChart()
            bc.x = 40
            bc.y = 32
            bc.height = 118
            bc.width = 410
            bc.data = [chart_vals]
            bc.valueAxis.valueMin = 0
            bc.valueAxis.valueMax = 100
            bc.valueAxis.valueStep = 20
            bc.categoryAxis.categoryNames = chart_labels
            bc.categoryAxis.labels.fontSize = 7.5
            bc.categoryAxis.labels.angle = 12
            bc.categoryAxis.labels.dy = -6
            bc.bars[0].fillColor = BLUE
            bc.barLabelFormat = "%.0f%%"
            bc.barLabels.nudge = 5
            bc.barLabels.fontSize = 7
            drawing.add(bc)
            story.append(drawing)
    else:
        story.append(Paragraph("No completed experiment runs were attached to this report.", body_style))

    story.append(Paragraph("5. Model Limitations & Threat Model", h2_style))
    story.append(
        Paragraph(
            limitations
            or "Automated hallucination detection and semantic overlap cannot guarantee 100% factual accuracy. "
            "TF-IDF metrics under-credit valid paraphrases compared to dense neural embeddings. "
            "API latency fluctuates with network and provider load; token cost uses configured list pricing.",
            body_style,
        )
    )

    story.append(Paragraph("6. Research Conclusions", h2_style))
    story.append(
        Paragraph(
            conclusions
            or "Use the weighted recommendation engine in Benchmarks to select models matching task accuracy, grounding, latency, and budget constraints. "
            "Re-run regression suites whenever prompt templates, dataset versions, or model weights change.",
            body_style,
        )
    )

    doc.build(story)
    return output_path
