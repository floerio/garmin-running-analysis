# F07 — PDF export per conversation item

## Status
Not implemented.

## Dependencies
- F01 (Multi-page navigation) — chat logic lives in `pages/chat.py`.
- F15 (Shared UI utilities module) — `build_pdf_export()` lives in `src/ui_utils.py`.

## What this feature does

A `:material/picture_as_pdf: Export as PDF` download button appears below each conversation item. Clicking it downloads an A4 PDF containing:

1. The user's question as a heading
2. The answer — with full Markdown rendering (headings, bold/italic, bullet lists, numbered lists, pipe tables, fenced code blocks, horizontal rules)
3. The chart image (if one was generated)
4. The SQL query in a monospace code block

The filename is derived from the question text (sanitised, truncated to 60 chars, spaces replaced with underscores).

If PDF generation fails, the button is rendered as disabled with a tooltip showing the error.

## New dependency: `reportlab`

Add to `requirements.txt`:
```
reportlab
```

## Implementation

The full implementation goes in `src/ui_utils.py` (see F15 for the module structure).

### `build_pdf_export(item: dict) -> tuple[str, bytes]`

```python
def build_pdf_export(item: dict) -> tuple[str, bytes]:
    """Build a PDF for a history item (question, answer, chart, SQL).
    Returns (filename, bytes).
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        HRFlowable, Image, Paragraph, Preformatted, SimpleDocTemplate, Spacer,
    )

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm,
        topMargin=2 * cm,  bottomMargin=2 * cm,
    )

    base = getSampleStyleSheet()
    styles = {
        "h1":         ParagraphStyle("H1",     parent=base["Heading1"], fontSize=16, spaceAfter=6),
        "h2":         ParagraphStyle("H2",     parent=base["Heading2"], fontSize=13, spaceBefore=14, spaceAfter=4),
        "md_h1":      ParagraphStyle("MdH1",   parent=base["Heading1"], fontSize=13, spaceBefore=10, spaceAfter=4),
        "md_h2":      ParagraphStyle("MdH2",   parent=base["Heading2"], fontSize=11, spaceBefore=8,  spaceAfter=3),
        "md_h3":      ParagraphStyle("MdH3",   parent=base["Heading3"], fontSize=10, spaceBefore=6,  spaceAfter=2),
        "body":       ParagraphStyle("Body",   parent=base["Normal"],   fontSize=10, leading=14, spaceAfter=4),
        "bullet":     ParagraphStyle("Bullet", parent=base["Normal"],   fontSize=10, leading=14,
                                     leftIndent=14, spaceAfter=2),
        "table_cell": ParagraphStyle("TCell",  parent=base["Normal"],   fontSize=9,  leading=12),
        "code":       ParagraphStyle("Code",   parent=base["Code"],     fontSize=8,  leading=11,
                                     backColor=colors.HexColor("#f5f5f5"),
                                     leftIndent=8, rightIndent=8, borderPadding=(4, 4, 4, 4)),
    }

    page_width = A4[0] - 4 * cm
    story = []

    # Question
    story.append(Paragraph(item["question"], styles["h1"]))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#cccccc")))
    story.append(Spacer(1, 0.3 * cm))

    # Answer
    story.append(Paragraph("Answer", styles["h2"]))
    story.extend(_md_to_flowables(item["answer"], styles))
    story.append(Spacer(1, 0.3 * cm))

    # Chart
    if item.get("fig") is not None:
        story.append(Paragraph("Chart", styles["h2"]))
        img_buf = io.BytesIO()
        item["fig"].savefig(img_buf, format="png", bbox_inches="tight", dpi=150)
        img_buf.seek(0)
        story.append(Image(img_buf, width=page_width, height=page_width * 0.55))
        story.append(Spacer(1, 0.3 * cm))

    # SQL
    story.append(Paragraph("SQL", styles["h2"]))
    wrapped_sql = "\n".join(
        "\n".join(textwrap.wrap(line, width=90)) if len(line) > 90 else line
        for line in item["final_sql"].splitlines()
    )
    story.append(Preformatted(wrapped_sql, styles["code"]))

    doc.build(story)
    buf.seek(0)

    safe = re.sub(r"[^\w\s-]", "", item["question"]).strip()
    safe = re.sub(r"[\s]+", "_", safe)[:60]
    return f"{safe}.pdf", buf.read()
```

### `_md_to_flowables(md_text, styles)` — Markdown → ReportLab

This is a private helper used by `build_pdf_export`. It converts a Markdown string to a list of ReportLab flowable objects. Handles: `#`/`##`/`###` headings, `**bold**`, `*italic*`, `` `code` `` inline, `- ` / `* ` bullet lists, `1. ` numbered lists, `|` pipe tables, ```` ``` ```` fenced code blocks, `---` horizontal rules, blank lines, plain paragraphs.

```python
def _md_to_flowables(md_text: str, styles: dict) -> list:
    from reportlab.platypus import HRFlowable, Paragraph, Preformatted, Spacer
    from reportlab.lib.units import cm

    def _escape(text: str) -> str:
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def _inline(text: str) -> str:
        """Convert inline markdown to ReportLab XML tags.
        Backtick spans are extracted first to prevent * or _ inside them
        from being processed as bold/italic markers.
        """
        text = _escape(text)
        placeholders = []
        def _stash_code(m):
            idx = len(placeholders)
            placeholders.append(f'<font name="Courier">{m.group(1)}</font>')
            return f"\x00CODE{idx}\x00"
        text = re.sub(r"`([^`]+)`", _stash_code, text)

        text = re.sub(r"\*\*\*(.+?)\*\*\*", r"<b><i>\1</i></b>", text)
        text = re.sub(r"___(.+?)___",        r"<b><i>\1</i></b>", text)
        text = re.sub(r"\*\*(.+?)\*\*",      r"<b>\1</b>",        text)
        text = re.sub(r"__(.+?)__",          r"<b>\1</b>",        text)
        text = re.sub(r"\*(.+?)\*",          r"<i>\1</i>",        text)
        text = re.sub(r"_(.+?)_",            r"<i>\1</i>",        text)

        for idx, snippet in enumerate(placeholders):
            text = text.replace(f"\x00CODE{idx}\x00", snippet)
        return text

    flowables = []
    lines = md_text.splitlines()
    i = 0

    while i < len(lines):
        line = lines[i]

        # Fenced code block
        if line.strip().startswith("```"):
            code_lines = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            code = "\n".join(code_lines)
            wrapped = "\n".join(
                "\n".join(textwrap.wrap(l, width=90)) if len(l) > 90 else l
                for l in code.splitlines()
            )
            flowables.append(Preformatted(wrapped, styles["code"]))
            i += 1
            continue

        # Horizontal rule
        if re.match(r"^[-*_]{3,}\s*$", line.strip()):
            flowables.append(HRFlowable(width="100%", thickness=0.5))
            i += 1
            continue

        # Headings
        m = re.match(r"^(#{1,3})\s+(.*)", line)
        if m:
            level = len(m.group(1))
            text = _inline(m.group(2))
            style_key = {1: "md_h1", 2: "md_h2", 3: "md_h3"}[level]
            flowables.append(Paragraph(text, styles[style_key]))
            i += 1
            continue

        # Pipe table
        if "|" in line and line.strip().startswith("|"):
            from reportlab.lib import colors as rl_colors
            from reportlab.platypus import Table, TableStyle

            table_lines = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip().startswith("|"):
                row = lines[i].strip().strip("|")
                if re.match(r"^[\s|:\-]+$", row):
                    i += 1
                    continue
                cells = [_inline(c.strip()) for c in row.split("|")]
                table_lines.append(cells)
                i += 1

            if table_lines:
                para_rows = [
                    [Paragraph(cell, styles["table_cell"]) for cell in row]
                    for row in table_lines
                ]
                tbl = Table(para_rows, repeatRows=1)
                tbl.setStyle(TableStyle([
                    ("BACKGROUND",    (0, 0), (-1, 0),  rl_colors.HexColor("#e8e8e8")),
                    ("FONTNAME",      (0, 0), (-1, 0),  "Helvetica-Bold"),
                    ("FONTSIZE",      (0, 0), (-1, -1), 9),
                    ("GRID",          (0, 0), (-1, -1), 0.5, rl_colors.HexColor("#cccccc")),
                    ("ROWBACKGROUNDS",(0, 1), (-1, -1),
                     [rl_colors.white, rl_colors.HexColor("#f9f9f9")]),
                    ("VALIGN",        (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING",    (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("LEFTPADDING",   (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING",  (0, 0), (-1, -1), 6),
                ]))
                flowables.append(tbl)
                flowables.append(Spacer(1, 0.2 * cm))
            continue

        # Bullet list
        if re.match(r"^[\-\*\+]\s+", line):
            while i < len(lines) and re.match(r"^[\-\*\+]\s+", lines[i]):
                text = _inline(lines[i][2:].strip())
                flowables.append(Paragraph(f"\u2022\u00a0\u00a0{text}", styles["bullet"]))
                i += 1
            continue

        # Numbered list
        if re.match(r"^\d+\.\s+", line):
            while i < len(lines) and re.match(r"^\d+\.\s+", lines[i]):
                text = _inline(re.sub(r"^\d+\.\s+", "", lines[i]))
                num = re.match(r"^(\d+)\.", lines[i]).group(1)
                flowables.append(Paragraph(f"{num}.\u00a0\u00a0{text}", styles["bullet"]))
                i += 1
            continue

        # Blank line
        if line.strip() == "":
            flowables.append(Spacer(1, 0.15 * cm))
            i += 1
            continue

        # Plain paragraph
        flowables.append(Paragraph(_inline(line), styles["body"]))
        i += 1

    return flowables
```

### Imports needed at top of `src/ui_utils.py`

```python
import io
import json
import os
import re
import textwrap
```

(`reportlab` is imported lazily inside `build_pdf_export` and `_md_to_flowables` to avoid import errors if `reportlab` is not installed.)

### Changes to `pages/chat.py` — add download button

In the history rendering loop, after `_render_chart_button(i)`:

```python
try:
    filename, content = ui_utils.build_pdf_export(item)
    st.download_button(
        label=":material/picture_as_pdf: Export as PDF",
        data=content,
        file_name=filename,
        mime="application/pdf",
        key=f"dl_{i}",
    )
except Exception as e:
    import logging
    logging.getLogger(__name__).error(
        "PDF export failed for history item %d (question: %r): %s",
        i, item.get("question", "")[:80], e,
    )
    st.button(
        ":material/picture_as_pdf: Export as PDF",
        key=f"dl_{i}",
        disabled=True,
        help=f"PDF export failed: {e}",
    )
```

## Notes
- ReportLab is a pure-Python library, no system dependencies needed.
- The button is a `st.download_button` — it triggers a browser download directly, no extra click needed.
- Chart images are embedded at full page width with a fixed aspect ratio (0.55).
- If the chart has not been generated yet (`fig is None` and `chart_on_demand is True`), the PDF is generated without the chart section — this is correct behaviour.
