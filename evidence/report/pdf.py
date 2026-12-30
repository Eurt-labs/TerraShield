"""Generate truthful PDF and HTML evidence summary reports for TerraShield cases."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_summary_html(
    case: dict[str, Any],
    context_features: list[dict[str, Any]],
    recommendations: list[dict[str, Any]],
    reviews: list[dict[str, Any]],
    plan_summary: dict[str, Any] | None,
    output_path: Path,
) -> Path:
    esc = html.escape
    feat_rows = "".join(
        f"<tr><td>{esc(str(f.get('receptor','')))}</td>"
        f"<td>{esc(str(f.get('name','')))}</td>"
        f"<td>{esc(str(f.get('value')))} {esc(str(f.get('unit') or ''))}</td>"
        f"<td>{esc(str(f.get('status','')))}</td>"
        f"<td>{esc(str(f.get('interpretation_limit','')))}</td></tr>"
        for f in context_features
    )
    rec_rows = "".join(
        f"<li><strong>{esc(str(r.get('title','')))}</strong> "
        f"[{esc(str(r.get('status','')))}] — {esc(str(r.get('rationale','')))} "
        f"(Sources: {', '.join(esc(s.get('source_id','')) for s in r.get('source_refs', []))})</li>"
        for r in recommendations
    ) or "<li>No recommendations generated yet.</li>"
    rev_rows = "".join(
        f"<li>{esc(str(rv.get('created_at','')))} — {esc(str(rv.get('actor_role','')))}: "
        f"{esc(str(rv.get('previous_state','')))} → {esc(str(rv.get('new_state','')))} "
        f"({esc(str(rv.get('reason','')))})</li>"
        for rv in reviews
    ) or "<li>No review events recorded yet.</li>"

    plan_html = "<p>No draft recovery plan attached.</p>"
    if plan_summary:
        plan_html = (
            f"<p><strong>{esc(str(plan_summary.get('title','')))}</strong> "
            f"(Status: {esc(str(plan_summary.get('status','')))}, "
            f"Monitoring: {esc(str(plan_summary.get('monitoring_status','')))}, "
            f"Tasks: {len(plan_summary.get('tasks', []))})</p>"
        )

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>TerraShield Evidence Summary — {esc(str(case.get('case_id','')))}</title>
<style>
  body {{ font-family: system-ui, sans-serif; color: #102E2A; background: #F2F4ED; margin: 2rem; }}
  .banner {{ background: #0A2726; color: #F2F4ED; padding: 1.25rem; border-radius: 8px; }}
  .warn {{ background: #FFF3E6; border-left: 4px solid #CD7A3B; padding: 0.75rem 1rem; margin: 1rem 0; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; margin: 1rem 0; }}
  th, td {{ border: 1px solid #C5D8CE; padding: 0.5rem; text-align: left; font-size: 0.9rem; }}
  th {{ background: #DCECE4; }}
</style>
</head>
<body>
  <div class="banner">
    <h1>TerraShield — Evidence &amp; Recovery Summary</h1>
    <p>Case: {esc(str(case.get('case_id','')))} (Revision {esc(str(case.get('revision',1)))}) |
       Origin: {esc(str(case.get('origin','unknown')))} |
       Review state: {esc(str(case.get('review_state','')))}</p>
  </div>
  <div class="warn">
    <strong>Important Disclaimer:</strong> This report documents measurable land-cover change
    candidates and review records. It is NOT proof of illegality, environmental crime, or
    an official enforcement finding. Missing boundaries remain unknown.
  </div>
  <h2>Observation Metadata</h2>
  <table>
    <tr><th>Site Label</th><td>{esc(str(case.get('site_label','')))}</td></tr>
    <tr><th>Candidate Type</th><td>{esc(str(case.get('candidate_type','')))}</td></tr>
    <tr><th>Before Window</th><td>{esc(str(case.get('before_window',{})))}</td></tr>
    <tr><th>After Window</th><td>{esc(str(case.get('after_window',{})))}</td></tr>
    <tr><th>Measured Area (ha)</th><td>{esc(str(case.get('changed_area_ha')))}</td></tr>
    <tr><th>Valid Coverage Fraction</th><td>{esc(str(case.get('valid_coverage_fraction')))}</td></tr>
    <tr><th>Effective Grid Resolution</th><td>{esc(str(case.get('effective_grid_resolution_m',20)))} m</td></tr>
    <tr><th>Measurement CRS</th><td>{esc(str(case.get('measurement_crs')))}</td></tr>
    <tr><th>Algorithm / Model</th><td>{esc(str(case.get('algorithm_version','baseline-v1')))} ({esc(str(case.get('model_id')) )})</td></tr>
    <tr><th>Boundary Status</th><td>{esc(str(case.get('boundary',{}).get('status','unavailable')))} — {esc(str(case.get('boundary',{}).get('note','')))}</td></tr>
    <tr><th>Source Scene IDs</th><td>{esc(', '.join(case.get('source_scene_ids', [])))}</td></tr>
  </table>
  <h2>Environmental Context &amp; Impact Features</h2>
  <table>
    <thead><tr><th>Receptor</th><th>Feature</th><th>Value</th><th>Status</th><th>Limitation</th></tr></thead>
    <tbody>{feat_rows or '<tr><td colspan="5">No context features recorded.</td></tr>'}</tbody>
  </table>
  <h2>Review History</h2>
  <ul>{rev_rows}</ul>
  <h2>Recommendations (Draft / Reviewed)</h2>
  <ul>{rec_rows}</ul>
  <h2>Recovery Plan Summary</h2>
  {plan_html}
</body>
</html>
"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(doc, encoding="utf-8")
    return output_path


def generate_summary_pdf(
    case: dict[str, Any],
    context_features: list[dict[str, Any]],
    recommendations: list[dict[str, Any]],
    reviews: list[dict[str, Any]],
    plan_summary: dict[str, Any] | None,
    output_path: Path,
    preview_images: list[tuple[str, Path]] | None = None,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        title=f"TerraShield Evidence Summary - {case.get('case_id', '')}",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TSTitle",
        parent=styles["Heading1"],
        textColor=colors.HexColor("#0A2726"),
        fontSize=16,
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "TSH2",
        parent=styles["Heading2"],
        textColor=colors.HexColor("#0B806C"),
        fontSize=12,
        spaceBefore=10,
        spaceAfter=4,
    )
    body = ParagraphStyle("TSBody", parent=styles["BodyText"], fontSize=9, leading=12)
    warn_style = ParagraphStyle(
        "TSWarn",
        parent=body,
        backColor=colors.HexColor("#FFF3E6"),
        borderColor=colors.HexColor("#CD7A3B"),
        borderWidth=0.8,
        borderPadding=6,
        spaceBefore=4,
        spaceAfter=8,
    )

    story: list[Any] = [
        Paragraph("TerraShield 2.0 — Evidence &amp; Recovery Summary", title_style),
        Paragraph(
            f"<b>Case ID:</b> {html.escape(str(case.get('case_id', '')))} | "
            f"<b>Revision:</b> {html.escape(str(case.get('revision', 1)))} | "
            f"<b>Data Origin:</b> {html.escape(str(case.get('origin', 'unknown')))} | "
            f"<b>Review State:</b> {html.escape(str(case.get('review_state', '')))}",
            body,
        ),
        Spacer(1, 4),
        Paragraph(
            "<b>Disclaimer:</b> Satellite change screening identifies measurable land-cover "
            "change candidates for human review. It is NOT proof of illegality, environmental crime, "
            "or a certified engineering remediation order. SHA-256 hashes verify byte integrity "
            "relative to manifest.json only.",
            warn_style,
        ),
        Paragraph("Observation &amp; Provenance Metadata", h2_style),
    ]

    meta_rows = [
        ["Site Label", str(case.get("site_label", ""))],
        ["Candidate Type", str(case.get("candidate_type", ""))],
        [
            "Before / After Windows",
            f"{case.get('before_window', {}).get('start')}..{case.get('before_window', {}).get('end')}  vs  "
            f"{case.get('after_window', {}).get('start')}..{case.get('after_window', {}).get('end')}",
        ],
        ["Changed Area (ha)", str(case.get("changed_area_ha"))],
        ["Valid Coverage Fraction", str(case.get("valid_coverage_fraction"))],
        ["Grid / Native Resolution", f"{case.get('effective_grid_resolution_m', 20)} m (B11/B12 native 20 m; RGB/NIR 10 m)"],
        ["Measurement CRS", str(case.get("measurement_crs"))],
        ["Algorithm / Model", f"{case.get('algorithm_version', 'baseline-v1')} / {case.get('model_id')}"],
        ["Boundary Status", f"{case.get('boundary', {}).get('status', 'unavailable')} (synthetic={case.get('boundary', {}).get('synthetic', False)})"],
        ["Source Scene IDs", ", ".join(case.get("source_scene_ids", [])) or "None"],
    ]
    tbl = Table(meta_rows, colWidths=[5.0 * cm, 12.5 * cm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#DCECE4")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#A9C3B7")),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(tbl)

    if preview_images:
        valid_imgs = [(lbl, p) for lbl, p in preview_images if p.exists()]
        if valid_imgs:
            story.append(Paragraph("Imagery Previews (Display-Stretched, Not Raw Radiometry)", h2_style))
            img_cells = []
            label_cells = []
            for lbl, p in valid_imgs[:3]:
                img_cells.append(RLImage(str(p), width=5.4 * cm, height=5.4 * cm))
                label_cells.append(Paragraph(html.escape(lbl), body))
            img_tbl = Table([img_cells, label_cells], colWidths=[5.8 * cm] * len(img_cells))
            img_tbl.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER")]))
            story.append(img_tbl)

    story.append(Paragraph("Environmental Context &amp; Impact Screening", h2_style))
    ctx_rows = [["Receptor", "Feature", "Value / Status", "Limitation"]]
    for f in context_features[:12]:
        val_txt = f"{f.get('value')} {f.get('unit') or ''} [{f.get('status')}]".strip()
        ctx_rows.append(
            [
                str(f.get("receptor", "")),
                str(f.get("name", "")),
                val_txt,
                str(f.get("interpretation_limit", ""))[:120],
            ]
        )
    if len(ctx_rows) == 1:
        ctx_rows.append(["-", "No context features recorded", "-", "-"])
    ctx_tbl = Table(ctx_rows, colWidths=[2.5 * cm, 3.8 * cm, 4.0 * cm, 7.2 * cm])
    ctx_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0A2726")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#A9C3B7")),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(ctx_tbl)

    story.append(Paragraph("Review History", h2_style))
    if reviews:
        for rv in reviews[-10:]:
            story.append(
                Paragraph(
                    f"• {html.escape(str(rv.get('created_at', '')))} — "
                    f"<b>{html.escape(str(rv.get('actor_role', '')))}</b>: "
                    f"{html.escape(str(rv.get('previous_state', '')))} → "
                    f"{html.escape(str(rv.get('new_state', '')))} — "
                    f"{html.escape(str(rv.get('reason', '')))}",
                    body,
                )
            )
    else:
        story.append(Paragraph("No review events recorded yet.", body))

    story.append(Paragraph("Recommendations &amp; Recovery Plan", h2_style))
    if recommendations:
        for r in recommendations[:8]:
            srcs = ", ".join(s.get("source_id", "") for s in r.get("source_refs", []))
            story.append(
                Paragraph(
                    f"• <b>{html.escape(str(r.get('title', '')))}</b> "
                    f"[{html.escape(str(r.get('status', '')))}]: "
                    f"{html.escape(str(r.get('rationale', '')))} "
                    f"<i>(Sources: {html.escape(srcs or 'none')})</i>",
                    body,
                )
            )
    else:
        story.append(Paragraph("No recommendations generated yet.", body))

    if plan_summary:
        story.append(
            Paragraph(
                f"<b>Recovery Plan:</b> {html.escape(str(plan_summary.get('title', '')))} "
                f"| Status: {html.escape(str(plan_summary.get('status', '')))} "
                f"| Monitoring: {html.escape(str(plan_summary.get('monitoring_status', '')))} "
                f"| Tasks: {len(plan_summary.get('tasks', []))}",
                body,
            )
        )

    doc.build(story)
    return output_path
