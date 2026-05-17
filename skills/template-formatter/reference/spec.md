# `render_doc.js` Spec Reference

The renderer takes a JSON document and produces a `.docx`. The top-level shape:

```json
{
  "page":     { "size": "us-letter" | "a4", "margins_inches": 0.75 },
  "fonts":    { "body": "Calibri", "header": "Times New Roman", "code": "Consolas" },
  "sizes":    { "body_pt": 11, "code_pt": 10, "caption_pt": 9 },
  "colors":   { "code_comment": "4A4A4A", "caption": "595959", "banner_bg": "D9D9D9" },
  "default_label_col_width_dxa": 2400,
  "blocks":   [ /* ordered content */ ]
}
```

All top-level fields except `blocks` are optional; defaults shown above.

## Block types

Each entry in `blocks` is an object with a `type` field. Blocks render in order.

### `centered`
Centered paragraph, defaults to bold + header font. Use for institutional headings.
```json
{ "type": "centered", "text": "BHARATIYA VIDYA BHAVAN'S", "size_pt": 14, "bold": true }
```
Optional: `font`, `bold`, `size_pt`, `space_before`, `space_after`.

### `paragraph` (alias `p`)
Body paragraph. Either `text` (single run) or `runs` (multiple styled runs).
```json
{ "type": "p", "text": "Some text" }
{ "type": "p", "runs": [
  { "text": "Bold start ", "bold": true },
  { "text": "then italic", "italics": true }
]}
```
Optional on the block: `align` ("left"|"center"|"right"|"justify"), `space_before`, `space_after`, plus run-level `bold`, `italics`, `color` for the simple `text` form.

### `heading`
Bold heading paragraph. `level` 1–3 (defaults to 1). Used outside tables for appendix-style sections.
```json
{ "type": "heading", "text": "Common errors and fixes", "level": 1 }
```

### `bullet`
Bulleted list item.
```json
{ "type": "bullet", "text": "Multipass not starting → restart the host." }
```

### `code`
Monospace code line. One paragraph per `code` block — emit one block per line.
```json
{ "type": "code", "text": "multipass version" }
```

### `code_comment`
Italic gray monospace line, used for step headings inside command blocks.
```json
{ "type": "code_comment", "text": "# Step 1 — Install Multipass" }
```

### `caption`
Italic gray small paragraph, used under images.
```json
{ "type": "caption", "text": "Output: multipass version verified." }
```

### `image`
Inserts an image scaled to fit. `filename` is resolved relative to the
`media_dir` argument passed to `render_doc.js` (or the spec's directory).
```json
{
  "type": "image",
  "filename": "image1.png",
  "width": 645, "height": 148,
  "max_width_px": 430
}
```
- `width`/`height` are the image's native dimensions in pixels. If provided, the
  renderer scales to `max_width_px` (default 430) preserving aspect ratio.
- `target_height_px` is a fallback if no `width`/`height` is given.
- `align` works the same as on paragraphs.

### `spacer`
Empty paragraph for vertical breathing room.
```json
{ "type": "spacer" }
```

### `table`
A bordered table with two-column "label/value" rows, optional full-width "banner"
rows, or generic multi-cell rows.
```json
{
  "type": "table",
  "width_dxa": 9360,
  "label_col_width_dxa": 2400,
  "rows": [ /* row objects */ ]
}
```

#### Row types

**`lv` / `lv_row`** — bold label cell + value cell containing nested blocks:
```json
{
  "type": "lv",
  "label": "AIM:",
  "value": [
    { "type": "p", "text": "To explore..." }
  ]
}
```

**`banner`** — full-width shaded section header spanning both columns:
```json
{ "type": "banner", "text": "Task 1 — Multipass", "size_pt": 12 }
```
Optional `bg` (hex without `#`) overrides the shading color.

**`cells`** — generic row of N cells:
```json
{
  "type": "cells",
  "column_widths_dxa": [3000, 6360],
  "cells": [
    [ { "type": "p", "text": "Left cell" } ],
    [ { "type": "p", "text": "Right cell" } ]
  ]
}
```

## Units
- `_dxa`: twentieths of a point. 1440 dxa = 1 inch.
- `_pt`: points (font size).
- `_px`: pixels (image dimensions; the renderer maps to EMUs internally).
- Colors: hex without `#`, e.g. `"4A4A4A"`.

## Worked example: PDS-style experiment report

Excerpt showing the typical pattern (header → info table → main experiment table):

```json
{
  "blocks": [
    { "type": "centered", "text": "BHARATIYA VIDYA BHAVAN'S", "size_pt": 14 },
    { "type": "centered", "text": "SARDAR PATEL INSTITUTE OF TECHNOLOGY", "size_pt": 14 },
    { "type": "centered", "text": "Department of Computer Engineering", "size_pt": 12, "space_after": 240 },
    {
      "type": "table",
      "rows": [
        { "type": "lv", "label": "Name", "value": [{"type": "p", "text": ""}] },
        { "type": "lv", "label": "UID no.", "value": [{"type": "p", "text": ""}] },
        { "type": "lv", "label": "Experiment No.", "value": [{"type": "p", "text": "7"}] }
      ]
    },
    { "type": "spacer" },
    {
      "type": "table",
      "rows": [
        { "type": "lv", "label": "AIM:", "value": [{"type": "p", "text": "To ..."}] },
        { "type": "banner", "text": "Task 1 — Multipass" },
        { "type": "lv", "label": "PROBLEM STATEMENT:", "value": [{"type": "p", "text": "..."}] },
        {
          "type": "lv", "label": "COMMANDS & OUTPUT:",
          "value": [
            { "type": "code_comment", "text": "# Step 1 — Install Multipass" },
            { "type": "code", "text": "multipass version" },
            { "type": "image", "filename": "image1.png", "width": 645, "height": 148 },
            { "type": "caption", "text": "Output: multipass installed and version verified." }
          ]
        },
        { "type": "lv", "label": "RESULT:", "value": [{"type": "p", "text": "..."}] }
      ]
    }
  ]
}
```
