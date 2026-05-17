#!/usr/bin/env node
/**
 * render_doc.js — Render a formatted .docx from a JSON spec.
 *
 * Reads a JSON spec on stdin or from a file, writes a .docx to the path given.
 *
 * Usage:
 *     node render_doc.js <spec.json> <output.docx> [media_dir]
 *     cat spec.json | node render_doc.js - <output.docx> [media_dir]
 *
 * media_dir is the directory containing image files referenced by the spec.
 * Defaults to the directory of spec.json if a file path is given, otherwise cwd.
 *
 * See reference/spec.md for the full schema.
 */
const fs = require('fs');
const path = require('path');
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, ImageRun,
  AlignmentType, BorderStyle, WidthType, ShadingType, VerticalAlign, PageOrientation,
} = require('docx');

// ---------- Defaults ----------
const DEFAULTS = {
  page: { size: 'us-letter', margins_inches: 0.75 },
  fonts: { body: 'Calibri', header: 'Times New Roman', code: 'Consolas' },
  sizes: { body_pt: 11, code_pt: 10, caption_pt: 9 },
  colors: { code_comment: '4A4A4A', caption: '595959', banner_bg: 'D9D9D9' },
};

const PAGE_SIZES = {
  'us-letter': { w: 12240, h: 15840 },
  a4: { w: 11906, h: 16838 },
};

// ---------- State (set after spec is loaded) ----------
let SPEC = null;
let MEDIA_DIR = null;
let CONTENT_W = 9360;       // computed from page size + margins
let LABEL_W = 2400;         // default; can be overridden per table
let DEFAULT_TBL_W = 9360;

const BORDER = { style: BorderStyle.SINGLE, size: 4, color: '000000' };
const ALL_BORDERS = { top: BORDER, bottom: BORDER, left: BORDER, right: BORDER };
const CELL_MARGINS = { top: 80, bottom: 80, left: 120, right: 120 };

// ---------- Helpers ----------
const ptToHalfPt = (pt) => Math.round(pt * 2);
const inchesToDxa = (inches) => Math.round(inches * 1440);

function font(role) {
  return SPEC.fonts?.[role] ?? DEFAULTS.fonts[role];
}
function sizeHalfPt(role) {
  const pt = SPEC.sizes?.[role] ?? DEFAULTS.sizes[role];
  return ptToHalfPt(pt);
}

function blank() {
  return new Paragraph({ children: [new TextRun('')] });
}

// Build a TextRun from a styled-text spec.
function buildRun(textOrRun, defaults = {}) {
  if (typeof textOrRun === 'string') {
    return new TextRun({
      text: textOrRun,
      font: defaults.font ?? font('body'),
      size: defaults.size ?? sizeHalfPt('body_pt'),
      bold: defaults.bold,
      italics: defaults.italics,
      color: defaults.color,
    });
  }
  return new TextRun({
    text: textOrRun.text ?? '',
    font: textOrRun.font ?? defaults.font ?? font('body'),
    size: textOrRun.size_pt ? ptToHalfPt(textOrRun.size_pt) : (defaults.size ?? sizeHalfPt('body_pt')),
    bold: textOrRun.bold ?? defaults.bold,
    italics: textOrRun.italics ?? defaults.italics,
    color: textOrRun.color ?? defaults.color,
  });
}

// Render a single content block into one or more Paragraphs.
function renderBlock(block) {
  switch (block.type) {
    case 'p':
    case 'paragraph': {
      const runs = block.runs
        ? block.runs.map(r => buildRun(r))
        : [buildRun(block.text || '', {
            bold: block.bold, italics: block.italics, color: block.color,
          })];
      return [new Paragraph({
        alignment: alignmentFromString(block.align),
        spacing: { after: block.space_after ?? 80, before: block.space_before ?? 0 },
        children: runs,
      })];
    }

    case 'h1':
    case 'heading': {
      const level = block.level ?? 1;
      const sizePt = block.size_pt ?? (level === 1 ? 13 : level === 2 ? 12 : 11);
      return [new Paragraph({
        spacing: { before: block.space_before ?? 200, after: block.space_after ?? 100 },
        children: [new TextRun({
          text: block.text ?? '',
          bold: true,
          font: block.font ?? font('body'),
          size: ptToHalfPt(sizePt),
        })],
      })];
    }

    case 'centered': {
      const sizePt = block.size_pt ?? 14;
      return [new Paragraph({
        alignment: AlignmentType.CENTER,
        spacing: { after: block.space_after ?? 60, before: block.space_before ?? 0 },
        children: [new TextRun({
          text: block.text ?? '',
          bold: block.bold ?? true,
          font: block.font ?? font('header'),
          size: ptToHalfPt(sizePt),
        })],
      })];
    }

    case 'bullet': {
      return [new Paragraph({
        bullet: { level: block.level ?? 0 },
        spacing: { after: block.space_after ?? 40 },
        children: [new TextRun({
          text: block.text ?? '',
          font: font('body'),
          size: sizeHalfPt('body_pt'),
        })],
      })];
    }

    case 'code': {
      return [new Paragraph({
        spacing: { after: block.space_after ?? 40 },
        children: [new TextRun({
          text: block.text ?? '',
          font: font('code'),
          size: sizeHalfPt('code_pt'),
        })],
      })];
    }

    case 'code_comment': {
      return [new Paragraph({
        spacing: { after: 40, before: block.space_before ?? 80 },
        children: [new TextRun({
          text: block.text ?? '',
          font: font('code'),
          size: sizeHalfPt('code_pt'),
          italics: true,
          color: SPEC.colors?.code_comment ?? DEFAULTS.colors.code_comment,
        })],
      })];
    }

    case 'caption': {
      return [new Paragraph({
        spacing: { after: 100 },
        children: [new TextRun({
          text: block.text ?? '',
          font: font('body'),
          size: ptToHalfPt(SPEC.sizes?.caption_pt ?? DEFAULTS.sizes.caption_pt),
          italics: true,
          color: SPEC.colors?.caption ?? DEFAULTS.colors.caption,
        })],
      })];
    }

    case 'image': {
      const fname = block.filename;
      if (!fname) throw new Error('image block missing filename');
      const fullPath = path.isAbsolute(fname) ? fname : path.join(MEDIA_DIR, fname);
      if (!fs.existsSync(fullPath)) {
        // Don't crash — emit a placeholder paragraph so the doc still renders
        return [new Paragraph({
          spacing: { after: 80 },
          children: [new TextRun({
            text: `[missing image: ${fname}]`,
            italics: true, color: 'B22222',
            font: font('body'), size: sizeHalfPt('body_pt'),
          })],
        })];
      }
      const ext = fname.split('.').pop().toLowerCase();
      const type = (ext === 'jpeg' || ext === 'jpg') ? 'jpg' : ext;
      // Decide target width
      const maxW = block.max_width_px ?? 430;
      let targetW = maxW;
      let targetH;
      if (block.width && block.height) {
        targetW = Math.min(block.width, maxW);
        targetH = Math.round(block.height * (targetW / block.width));
      } else {
        // Try to infer from file via image dims passed in spec, or just default 200
        targetH = block.target_height_px ?? 200;
      }
      return [new Paragraph({
        spacing: { before: block.space_before ?? 80, after: block.space_after ?? 120 },
        alignment: alignmentFromString(block.align),
        children: [new ImageRun({
          data: fs.readFileSync(fullPath),
          transformation: { width: targetW, height: targetH },
          type,
        })],
      })];
    }

    case 'spacer': {
      return [blank()];
    }

    case 'table': {
      return [renderTable(block)];
    }

    default:
      throw new Error(`Unknown block type: ${block.type}`);
  }
}

function alignmentFromString(s) {
  if (!s) return undefined;
  const m = { left: AlignmentType.LEFT, center: AlignmentType.CENTER, right: AlignmentType.RIGHT, justify: AlignmentType.JUSTIFIED };
  return m[s];
}

function renderTable(t) {
  const tableW = t.width_dxa ?? CONTENT_W;
  const labelW = t.label_col_width_dxa ?? LABEL_W;
  const valueW = tableW - labelW;

  const rows = t.rows.map(row => {
    if (row.type === 'banner') {
      const bg = row.bg ?? SPEC.colors?.banner_bg ?? DEFAULTS.colors.banner_bg;
      return new TableRow({
        children: [new TableCell({
          borders: ALL_BORDERS, margins: CELL_MARGINS, columnSpan: 2,
          width: { size: tableW, type: WidthType.DXA },
          shading: { fill: bg, type: ShadingType.CLEAR },
          children: [new Paragraph({
            alignment: AlignmentType.CENTER,
            children: [new TextRun({
              text: row.text ?? '', bold: true,
              font: font('body'),
              size: ptToHalfPt(row.size_pt ?? 12),
            })],
          })],
        })],
      });
    }
    if (row.type === 'lv' || row.type === 'lv_row') {
      const labelCell = new TableCell({
        borders: ALL_BORDERS, margins: CELL_MARGINS,
        width: { size: labelW, type: WidthType.DXA },
        verticalAlign: VerticalAlign.TOP,
        children: [new Paragraph({
          children: [new TextRun({
            text: row.label ?? '', bold: true,
            font: font('body'), size: sizeHalfPt('body_pt'),
          })],
        })],
      });
      const valueChildren = (row.value ?? []).flatMap(renderBlock);
      const valueCell = new TableCell({
        borders: ALL_BORDERS, margins: CELL_MARGINS,
        width: { size: valueW, type: WidthType.DXA },
        verticalAlign: VerticalAlign.TOP,
        children: valueChildren.length ? valueChildren : [blank()],
      });
      return new TableRow({ children: [labelCell, valueCell] });
    }
    if (row.type === 'cells') {
      // Generic row of cells (any number of columns)
      const widths = row.column_widths_dxa ?? [];
      const cells = row.cells.map((cellBlocks, i) => {
        const w = widths[i] ?? Math.floor(tableW / row.cells.length);
        const children = cellBlocks.flatMap(renderBlock);
        return new TableCell({
          borders: ALL_BORDERS, margins: CELL_MARGINS,
          width: { size: w, type: WidthType.DXA },
          verticalAlign: VerticalAlign.TOP,
          children: children.length ? children : [blank()],
        });
      });
      return new TableRow({ children: cells });
    }
    throw new Error(`Unknown table row type: ${row.type}`);
  });

  return new Table({
    width: { size: tableW, type: WidthType.DXA },
    columnWidths: [labelW, tableW - labelW],
    rows,
  });
}

// ---------- Main ----------
function loadSpec(arg) {
  if (arg === '-') {
    return JSON.parse(fs.readFileSync(0, 'utf8')); // stdin
  }
  return JSON.parse(fs.readFileSync(arg, 'utf8'));
}

function main() {
  const args = process.argv.slice(2);
  if (args.length < 2) {
    console.error('Usage: node render_doc.js <spec.json|-> <output.docx> [media_dir]');
    process.exit(2);
  }
  const [specArg, outPath, mediaArg] = args;
  SPEC = loadSpec(specArg);

  if (mediaArg) {
    MEDIA_DIR = path.resolve(mediaArg);
  } else if (specArg !== '-') {
    MEDIA_DIR = path.dirname(path.resolve(specArg));
  } else {
    MEDIA_DIR = process.cwd();
  }

  // Page setup
  const pageKey = SPEC.page?.size ?? 'us-letter';
  const pageSize = PAGE_SIZES[pageKey] || PAGE_SIZES['us-letter'];
  const marginIn = SPEC.page?.margins_inches ?? 0.75;
  const margin = inchesToDxa(marginIn);
  CONTENT_W = pageSize.w - 2 * margin;
  DEFAULT_TBL_W = CONTENT_W;
  LABEL_W = SPEC.default_label_col_width_dxa ?? Math.round(CONTENT_W * 0.26);

  const blocks = (SPEC.blocks ?? []).flatMap(renderBlock);

  const doc = new Document({
    styles: {
      default: {
        document: {
          run: { font: font('body'), size: sizeHalfPt('body_pt') },
        },
      },
    },
    sections: [{
      properties: {
        page: {
          size: { width: pageSize.w, height: pageSize.h },
          margin: { top: margin, right: margin, bottom: margin, left: margin },
        },
      },
      children: blocks,
    }],
  });

  Packer.toBuffer(doc).then(buf => {
    fs.writeFileSync(outPath, buf);
    console.error(`Wrote ${outPath} (${buf.length} bytes, ${blocks.length} top-level blocks)`);
  }).catch(err => {
    console.error('Render failed:', err);
    process.exit(1);
  });
}

main();
