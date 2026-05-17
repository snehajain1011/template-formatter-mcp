#!/usr/bin/env python3
"""
extract_doc.py — Extract ordered text + image content from a .docx file.

Walks word/document.xml in document order and emits a JSON list of blocks:
  - {"type": "text", "text": "..."}
  - {"type": "image", "filename": "image1.png", "width": 645, "height": 148}

Images are copied to <out_dir>/media/ alongside the JSON. Adjacent text runs
are merged into single paragraphs.

Usage:
    python extract_doc.py <input.docx> <out_dir>

Output:
    <out_dir>/blocks.json   -- ordered blocks (text + image refs)
    <out_dir>/media/*.png   -- extracted image files
"""
import json
import shutil
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
}
W = NS["w"]
R_EMBED = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"


def extract(docx_path: Path, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    media_dir = out_dir / "media"
    media_dir.mkdir(exist_ok=True)

    # Unzip docx into a temp dir under out_dir
    unpacked = out_dir / "_unpacked"
    if unpacked.exists():
        shutil.rmtree(unpacked)
    unpacked.mkdir()
    with zipfile.ZipFile(docx_path) as zf:
        zf.extractall(unpacked)

    # Build rId -> media filename map from document.xml.rels
    rels_path = unpacked / "word" / "_rels" / "document.xml.rels"
    rid_to_image = {}
    if rels_path.exists():
        rels = ET.parse(rels_path).getroot()
        for rel in rels:
            rid = rel.get("Id")
            target = rel.get("Target") or ""
            if "media/" in target.lower():
                rid_to_image[rid] = target.split("/")[-1]

    # Copy images to out_dir/media and gather dimensions
    src_media = unpacked / "word" / "media"
    image_dims = {}
    if src_media.exists():
        for f in src_media.iterdir():
            shutil.copy(f, media_dir / f.name)
        # Try to read dimensions if Pillow is available; otherwise leave as None
        try:
            from PIL import Image  # type: ignore
            for f in media_dir.iterdir():
                with Image.open(f) as im:
                    image_dims[f.name] = list(im.size)  # [w, h]
        except ImportError:
            for f in media_dir.iterdir():
                image_dims[f.name] = None

    # Walk document.xml at the paragraph level so we keep paragraph boundaries
    doc_path = unpacked / "word" / "document.xml"
    tree = ET.parse(doc_path)
    body = tree.getroot().find(f"{{{W}}}body")
    if body is None:
        raise RuntimeError(f"No body element in {doc_path}")

    blocks = []
    for elem in body.iter():
        tag = elem.tag.split("}")[-1]
        if tag == "p":
            # Collect text from the paragraph
            text_parts = []
            for t in elem.iter(f"{{{W}}}t"):
                if t.text:
                    text_parts.append(t.text)
            text = "".join(text_parts).strip()
            if text:
                blocks.append({"type": "text", "text": text})
            # Collect any images embedded inside this paragraph
            for blip in elem.iter(f"{{{NS['a']}}}blip"):
                rid = blip.get(R_EMBED)
                if rid and rid in rid_to_image:
                    fname = rid_to_image[rid]
                    dims = image_dims.get(fname)
                    block = {"type": "image", "filename": fname}
                    if dims:
                        block["width"], block["height"] = dims
                    blocks.append(block)

    # Clean up
    shutil.rmtree(unpacked)

    out = {
        "source": str(docx_path),
        "image_count": sum(1 for b in blocks if b["type"] == "image"),
        "text_block_count": sum(1 for b in blocks if b["type"] == "text"),
        "blocks": blocks,
    }
    (out_dir / "blocks.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"Extracted {out['text_block_count']} text blocks and "
        f"{out['image_count']} images from {docx_path.name}",
        file=sys.stderr,
    )
    print(f"  -> {out_dir / 'blocks.json'}", file=sys.stderr)
    print(f"  -> {media_dir}/", file=sys.stderr)


def main():
    if len(sys.argv) != 3:
        print("Usage: python extract_doc.py <input.docx> <out_dir>", file=sys.stderr)
        sys.exit(2)
    extract(Path(sys.argv[1]), Path(sys.argv[2]))


if __name__ == "__main__":
    main()
