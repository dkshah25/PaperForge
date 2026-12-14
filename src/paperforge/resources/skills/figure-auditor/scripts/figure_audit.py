#!/usr/bin/env python3
"""
figure_audit.py - brutal, deterministic first-pass audit of figures in a research paper.

Usage:
  python figure_audit.py paper.pdf  --out audit_out [--dpi 200] [--pages 3,4,5]
  python figure_audit.py fig1.png fig2.jpg --out audit_out

Produces:
  audit_out/findings.json   machine-readable findings
  audit_out/findings.md     human-readable report
  audit_out/pages/*.png     rendered pages (for visual inspection)
  audit_out/flags/*.png     annotated pages with red boxes on every automated finding
  audit_out/crops/*.png     4x zoomed crops of every flagged region
  audit_out/cvd/*.png       colour-vision-deficiency simulations of pages that contain figures

This script only finds what is *measurable*. It does NOT replace looking at the
figures. Claude must still view every rendered page/crop (see SKILL.md).
"""
import argparse, json, os, sys, math, warnings
warnings.filterwarnings("ignore")
import numpy as np
from PIL import Image, ImageDraw

try:
    import pymupdf as fitz
except ImportError:
    import fitz  # type: ignore[no-redef]

SEV = {"CRITICAL": 3, "MAJOR": 2, "MINOR": 1}
findings: list[dict] = []


def add(sev, page, code, msg, bbox=None, src=""):
    findings.append(dict(severity=sev, page=page, code=code, message=msg,
                         bbox=[round(float(v), 1) for v in bbox] if bbox else None, source=src))


# ---------- helpers ----------
def rel_lum(rgb):
    def f(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a, b):
    la, lb = rel_lum(a), rel_lum(b)
    if la < lb:
        la, lb = lb, la
    return (la + 0.05) / (lb + 0.05)


def inter(a, b):
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    return max(0, x1 - x0) * max(0, y1 - y0)


def area(r):
    return max(0, r[2] - r[0]) * max(0, r[3] - r[1])


def int_to_rgb(c):
    return ((c >> 16) & 255, (c >> 8) & 255, c & 255)


# CVD simulation matrices (Machado 2009, severity 1.0), applied in linear RGB
CVD = {
    "protanopia":   np.array([[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]]),
    "deuteranopia": np.array([[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]]),
    "tritanopia":   np.array([[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]]),
}


def simulate(img, m):
    a = np.asarray(img.convert("RGB")).astype(np.float32) / 255
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    out = np.clip(lin @ m.T, 0, 1)
    srgb = np.where(out <= 0.0031308, out * 12.92, 1.055 * out ** (1 / 2.4) - 0.055)
    return Image.fromarray((srgb * 255).astype(np.uint8))


def laplacian_var(gray):
    g = gray.astype(np.float32)
    lap = (-4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:])
    return float(lap.var())


def blockiness(gray):
    """JPEG 8x8 blockiness: ratio of gradient energy on 8px boundaries vs elsewhere."""
    g = gray.astype(np.float32)
    if g.shape[0] < 64 or g.shape[1] < 64:
        return 1.0
    dx = np.abs(np.diff(g, axis=1)).mean(axis=0)
    idx = np.arange(len(dx))
    on = dx[idx % 8 == 7].mean()
    off = dx[idx % 8 != 7].mean() + 1e-6
    return float(on / off)


# ---------- raw image audit ----------
def audit_image_file(path, tag):
    im = Image.open(path)
    w, h = im.size
    dpi = im.info.get("dpi", (None, None))[0]
    mode = im.mode
    src = os.path.basename(path)
    if mode == "CMYK":
        add("MAJOR", tag, "IMG_CMYK", "CMYK image - colours will shift on screen/print conversion; convert to sRGB.", src=src)
    if "A" in mode or im.info.get("transparency") is not None:
        add("MINOR", tag, "IMG_ALPHA", "Transparency present - may render black/white inconsistently across viewers/LaTeX.", src=src)
    if w < 1000:
        add("MAJOR", tag, "IMG_LOWRES", f"Only {w}x{h}px. A single-column figure (~3.4in) needs >=1000px wide at 300dpi; double-column (~7in) >=2100px.", src=src)
    if dpi and dpi < 150:
        add("MAJOR", tag, "IMG_DPI_META", f"Metadata DPI {dpi}. Low.", src=src)
    gray = np.asarray(im.convert("L"))
    lv = laplacian_var(gray)
    if lv < 15:
        add("MAJOR", tag, "IMG_BLUR", f"Laplacian variance {lv:.1f} - image looks blurry / upsampled / screenshot-of-screenshot.", src=src)
    bk = blockiness(gray)
    if path.lower().endswith((".jpg", ".jpeg")):
        add("MAJOR", tag, "IMG_JPEG_LINEART", "JPEG format for a figure. JPEG ringing destroys text/line-art; use PDF/SVG/PNG.", src=src)
        if bk > 1.15:
            add("MAJOR", tag, "IMG_JPEG_ARTIFACTS", f"JPEG blocking ratio {bk:.2f} - visible compression artefacts around text/lines.", src=src)
    ratio = w / h
    if ratio > 3.5 or ratio < 0.3:
        add("MINOR", tag, "IMG_ASPECT", f"Extreme aspect ratio {ratio:.2f}; will not fit a column cleanly.", src=src)
    # whitespace margin
    arr = np.asarray(im.convert("L"))
    ys, xs = np.where(arr < 245)
    if len(xs):
        l, r_, t, b = xs.min() / w, 1 - xs.max() / w, ys.min() / h, 1 - ys.max() / h
        if max(l, r_, t, b) > 0.12:
            add("MINOR", tag, "IMG_WHITESPACE", f"Excess blank margin (L{l:.0%} R{r_:.0%} T{t:.0%} B{b:.0%}) - crop it; wasted column space shrinks text.", src=src)
        if min(l, r_, t, b) < 0.003:
            add("MAJOR", tag, "IMG_CLIPPED", "Content touches the image edge - likely cropped axis labels/legend/arrow heads.", src=src)
    return im


# ---------- PDF audit ----------
def audit_pdf(path, outdir, dpi, pages_sel):
    doc = fitz.open(path)
    os.makedirs(f"{outdir}/pages", exist_ok=True)
    os.makedirs(f"{outdir}/flags", exist_ok=True)
    os.makedirs(f"{outdir}/crops", exist_ok=True)
    os.makedirs(f"{outdir}/cvd", exist_ok=True)
    zoom = dpi / 72.0
    per_page_boxes = {}
    pages_with_figs = set()

    for pno in range(len(doc)):
        if pages_sel and (pno + 1) not in pages_sel:
            continue
        page = doc[pno]
        P = pno + 1
        pr = page.rect
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        png = f"{outdir}/pages/page_{P:03d}.png"
        pix.save(png)
        render = Image.open(png).convert("RGB")
        rarr = np.asarray(render)
        boxes = []

        # ---- embedded raster images
        infos = page.get_image_info(xrefs=True)
        img_rects = []
        for info in infos:
            r = fitz.Rect(info["bbox"])
            if r.width < 20 or r.height < 20:
                continue
            img_rects.append(r)
            pages_with_figs.add(P)
            w_in, h_in = r.width / 72, r.height / 72
            eff = min(info["width"] / w_in, info["height"] / h_in)
            if eff < 100:
                add("CRITICAL", P, "RASTER_DPI", f"Effective {eff:.0f} dpi ({info['width']}x{info['height']}px in {w_in:.1f}x{h_in:.1f}in). Will look pixelated. Need >=300 (>=600 for line art).", r, "image")
                boxes.append((r, "CRITICAL"))
            elif eff < 200:
                add("MAJOR", P, "RASTER_DPI", f"Effective {eff:.0f} dpi - soft/fuzzy text likely. Need >=300 (>=600 for line art).", r, "image")
                boxes.append((r, "MAJOR"))
            elif eff < 300:
                add("MINOR", P, "RASTER_DPI", f"Effective {eff:.0f} dpi - below 300 dpi print standard.", r, "image")
            # aspect distortion
            if info["height"] and info["width"]:
                native = info["width"] / info["height"]
                placed = r.width / r.height
                if abs(native - placed) / native > 0.03:
                    add("CRITICAL", P, "IMG_DISTORTED", f"Aspect ratio stretched: native {native:.2f} vs placed {placed:.2f}. Circles become ellipses.", r, "image")
                    boxes.append((r, "CRITICAL"))
            # upsample-blur check on the rendered region
            x0, y0, x1, y1 = [int(v * zoom) for v in r]
            crop = rarr[max(0, y0):y1, max(0, x0):x1]
            if crop.size:
                g = crop.mean(axis=2)
                if laplacian_var(g) < 8 and crop.shape[0] > 60:
                    add("MAJOR", P, "IMG_BLUR", "Region is extremely smooth - probably upscaled or a blurred screenshot.", r, "image")
                    boxes.append((r, "MAJOR"))
            if page.rotation or info.get("transform"):
                pass

        # ---- vector drawings
        draws = page.get_drawings()
        vec_rects = [fitz.Rect(d["rect"]) for d in draws if d.get("rect") and d["rect"].width > 2 and d["rect"].height > 2]
        if len(draws) > 40:
            pages_with_figs.add(P)
        if len(draws) > 20000:
            add("MINOR", P, "VECTOR_HEAVY", f"{len(draws)} vector paths on page - scatter plots this dense should be rasterised to avoid slow rendering / viewer crashes.", None, "vector")
        # hairlines
        thin = [d for d in draws if d.get("width") is not None and 0 < d["width"] < 0.25 and d.get("color")]
        if len(thin) > 15:
            add("MAJOR", P, "HAIRLINES", f"{len(thin)} strokes thinner than 0.25pt - vanish in print/projection. Minimum ~0.5pt.", None, "vector")

        # ---- text analysis
        td = page.get_text("dict")
        spans = []
        for b in td["blocks"]:
            if b["type"] != 0:
                continue
            for ln in b["lines"]:
                for s in ln["spans"]:
                    if not s["text"].strip():
                        continue
                    spans.append(dict(bbox=fitz.Rect(s["bbox"]), size=s["size"], text=s["text"], color=int_to_rgb(s["color"]),
                                      font=s["font"], line=id(ln), origin=s["origin"], dir=ln["dir"]))
        in_fig = lambda r: any(inter(r, f) > 0.3 * area(r) for f in img_rects)
        fig_like = pages_with_figs and P in pages_with_figs

        # tiny text
        seen_tiny = set()
        for s in spans:
            figtext = in_fig(s["bbox"]) or fig_like
            if s["size"] < 5.0:
                key = (round(s["bbox"].x0), round(s["bbox"].y0))
                if key not in seen_tiny:
                    seen_tiny.add(key)
                    add("CRITICAL", P, "TEXT_TINY", f"{s['size']:.1f}pt text '{s['text'][:30]}' - illegible at print size (min 6pt, aim >=7-8pt).", s["bbox"], "text")
                    boxes.append((s["bbox"], "CRITICAL"))
            elif s["size"] < 6.5 and figtext:
                add("MAJOR", P, "TEXT_SMALL", f"{s['size']:.1f}pt text '{s['text'][:30]}' - below 7pt journal minimum.", s["bbox"], "text")
                boxes.append((s["bbox"], "MAJOR"))

        # overlapping text spans (different lines, or same line double-struck)
        n = len(spans)
        reported = 0
        for i in range(n):
            for j in range(i + 1, n):
                a, b = spans[i]["bbox"], spans[j]["bbox"]
                ov = inter(a, b)
                if ov <= 0:
                    continue
                m = min(area(a), area(b))
                if m == 0:
                    continue
                frac = ov / m
                # ignore sub/superscripts (same line family, small overlap) -- flag only meaningful collisions
                if frac > 0.25 and abs(spans[i]["size"] - spans[j]["size"]) < 12:
                    same_baseline = abs(spans[i]["origin"][1] - spans[j]["origin"][1]) < 1.0
                    code = "TEXT_DUPLICATE" if same_baseline and frac > 0.8 else "TEXT_OVERLAP"
                    sev = "CRITICAL" if frac > 0.5 else "MAJOR"
                    u = a | b
                    add(sev, P, code, f"Text collision ({frac:.0%} overlap): '{spans[i]['text'][:25]}' x '{spans[j]['text'][:25]}'.", u, "text")
                    boxes.append((u, sev))
                    reported += 1
                    if reported > 60:
                        break
            if reported > 60:
                break

        # text vs raster image edges (label straddling the image boundary => partially hidden)
        for s in spans:
            for ir in img_rects:
                ov = inter(s["bbox"], ir)
                if 0.05 * area(s["bbox"]) < ov < 0.9 * area(s["bbox"]):
                    add("MINOR", P, "TEXT_ON_IMAGE_EDGE", f"Text '{s['text'][:25]}' straddles an image boundary - possible clipping/occlusion.", s["bbox"], "text")
                    break

        # text near / outside page margins
        for s in spans:
            r = s["bbox"]
            if r.x0 < pr.x0 - 1 or r.x1 > pr.x1 + 1 or r.y0 < pr.y0 - 1 or r.y1 > pr.y1 + 1:
                add("CRITICAL", P, "TEXT_OFFPAGE", f"Text '{s['text'][:25]}' extends outside page.", r, "text")
                boxes.append((r, "CRITICAL"))
            elif r.x0 < 18 or r.x1 > pr.x1 - 18:
                add("MAJOR", P, "TEXT_IN_MARGIN", f"Text '{s['text'][:25]}' sits in the outer margin (<0.25in).", r, "text")

        # text contrast (sample actual rendered background around each span)
        low_ct = 0
        for s in spans:
            r = s["bbox"]
            x0, y0, x1, y1 = [int(v * zoom) for v in r]
            x0, y0 = max(0, x0), max(0, y0)
            crop = rarr[y0:y1, x0:x1]
            if crop.size == 0 or crop.shape[0] < 3 or crop.shape[1] < 3:
                continue
            flat = crop.reshape(-1, 3)
            lum = flat @ np.array([0.299, 0.587, 0.114])
            bg = flat[lum >= np.percentile(lum, 70)]
            fg = flat[lum <= np.percentile(lum, 10)]
            bgc = np.median(bg, axis=0)
            fgc = np.median(fg, axis=0)
            # use declared span colour when text is not almost-black, else measured
            cr = contrast(tuple(fgc), tuple(bgc))
            if cr < 3.0 and (in_fig(r) or s["size"] < 10 or True) and (lum.max() - lum.min()) > 5 or cr < 2.0:
                if low_ct < 25:
                    sev = "CRITICAL" if cr < 2.0 else "MAJOR"
                    add(sev, P, "LOW_CONTRAST", f"Contrast {cr:.1f}:1 for '{s['text'][:25]}' (WCAG min 4.5, hard floor 3.0).", r, "text")
                    boxes.append((r, sev))
                low_ct += 1
            # light-coloured declared text on white (yellow/light grey labels)
            dc = s["color"]
            if rel_lum(dc) > 0.55 and cr < 3.0 and rel_lum(tuple(bgc)) > 0.8:
                add("MAJOR", P, "TEXT_LIGHT_ON_LIGHT", f"Pale text colour {dc} on light background: '{s['text'][:25]}'.", r, "text")

        # text overlapping vector shapes/lines (label struck through by an axis/arrow/line)
        line_rects = []
        for d in draws:
            for it in d["items"]:
                if it[0] == "l":
                    p1, p2 = it[1], it[2]
                    line_rects.append((p1, p2, d.get("width") or 0.5))
        strike = 0
        for s in spans:
            r = s["bbox"]
            shr = fitz.Rect(r.x0 + 0.5, r.y0 + r.height * 0.25, r.x1 - 0.5, r.y1 - r.height * 0.25)
            for p1, p2, w in line_rects:
                lr = fitz.Rect(min(p1.x, p2.x), min(p1.y, p2.y), max(p1.x, p2.x), max(p1.y, p2.y))
                # nearly-horizontal line crossing mid-height of text, or vertical line crossing mid-width
                horiz = abs(p1.y - p2.y) < 1 and lr.width > 4
                vert = abs(p1.x - p2.x) < 1 and lr.height > 4
                if horiz and shr.y0 < p1.y < shr.y1 and lr.x0 < shr.x1 and lr.x1 > shr.x0 and (min(lr.x1, shr.x1) - max(lr.x0, shr.x0)) > 0.4 * shr.width:
                    kind = "strikes through"
                elif vert and shr.x0 < p1.x < shr.x1 and lr.y0 < shr.y1 and lr.y1 > shr.y0 and (min(lr.y1, shr.y1) - max(lr.y0, shr.y0)) > 0.6 * shr.height:
                    kind = "slices through"
                else:
                    continue
                if strike < 40:
                    add("MAJOR", P, "LINE_THROUGH_TEXT", f"A line {kind} text '{s['text'][:25]}' (axis/arrow/gridline crossing label).", r, "vector")
                    boxes.append((r, "MAJOR"))
                strike += 1
                break

        # text on top of filled vector shape with a *different* z-order concern: text overlapping filled rect partially
        fills = [d for d in draws if d.get("fill") and d.get("rect") and 6 < d["rect"].width < 0.9 * pr.width and 6 < d["rect"].height < 0.9 * pr.height]
        pn = 0
        for s in spans:
            r = s["bbox"]
            for d in fills[:3000]:
                fr = fitz.Rect(d["rect"])
                ov = inter(r, fr)
                if 0.12 * area(r) < ov < 0.85 * area(r) and pn < 30:
                    add("MAJOR", P, "TEXT_CLIPPED_BY_SHAPE", f"Text '{s['text'][:25]}' only partly inside a filled box/node - overflows the box edge or is half-covered.", r, "vector")
                    boxes.append((r, "MAJOR"))
                    pn += 1
                    break

        # arrowhead sanity: lines that end in tiny filled triangles; flag dangling / zero-length
        tri = 0
        for d in draws:
            if d.get("fill") and len(d["items"]) in (3, 4) and d["rect"].width < 14 and d["rect"].height < 14:
                tri += 1
        lines_n = sum(1 for d in draws for it in d["items"] if it[0] == "l")
        if tri == 0 and lines_n > 15 and P in pages_with_figs and not img_rects:
            add("MINOR", P, "ARROWS_UNCHECKED", "Many lines but no arrowhead glyphs detected - verify directional edges visually (heads present? pointing correct way?).", None, "vector")

        # fonts
        for f in page.get_fonts(full=True):
            name, ftype, ext = f[3], f[2], f[1]
            if ftype == "Type3":
                add("MAJOR", P, "FONT_TYPE3", f"Type 3 font '{name}' - bitmap-like in many viewers (usually from matplotlib default); set pdf.fonttype=42.", None, "font")
            if not ext and ftype != "Type3":
                add("CRITICAL", P, "FONT_NOT_EMBEDDED", f"Font '{name}' not embedded - will substitute on other machines; arXiv/journal will reject.", None, "font")

        per_page_boxes[P] = boxes

        # ---- annotated page + crops
        if boxes:
            ann = render.copy()
            dr = ImageDraw.Draw(ann)
            col = {"CRITICAL": (255, 0, 0), "MAJOR": (255, 140, 0), "MINOR": (0, 120, 255)}
            for k, (r, sev) in enumerate(boxes):
                x0, y0, x1, y1 = [v * zoom for v in r]
                dr.rectangle([x0 - 2, y0 - 2, x1 + 2, y1 + 2], outline=col[sev], width=3)
            ann.save(f"{outdir}/flags/page_{P:03d}_flagged.png")
            seen = []
            for k, (r, sev) in enumerate(sorted(boxes, key=lambda t: -SEV[t[1]])[:12]):
                if any(inter(r, s) > 0.5 * area(r) for s in seen):
                    continue
                seen.append(r)
                pad = 18
                cr_ = fitz.Rect(r.x0 - pad, r.y0 - pad, r.x1 + pad, r.y1 + pad) & pr
                z = 4.0
                cp = page.get_pixmap(matrix=fitz.Matrix(z, z), clip=cr_, alpha=False)
                cp.save(f"{outdir}/crops/p{P:03d}_{sev.lower()}_{k:02d}.png")

        # ---- CVD sims for pages with figures
        if P in pages_with_figs:
            for nm, m in CVD.items():
                simulate(render, m).save(f"{outdir}/cvd/page_{P:03d}_{nm}.png")
            g = render.convert("L")
            g.save(f"{outdir}/cvd/page_{P:03d}_grayscale.png")

    # document-level: figure-reference cross check
    full = "\n".join(p.get_text() for p in doc)
    import re
    caps = set(int(x) for x in re.findall(r"(?m)^\s*(?:Figure|Fig\.)\s*(\d+)\s*[:.]", full))
    refs = set(int(x) for x in re.findall(r"(?:Figure|Fig\.|Figs?\.)\s*(\d+)", full))
    missing_caps = sorted(refs - caps)
    unreferenced = sorted(caps - refs)
    if caps:
        exp = set(range(1, max(caps) + 1))
        gaps = sorted(exp - caps)
        if gaps:
            add("MAJOR", 0, "FIG_NUMBERING_GAP", f"Figure captions found for {sorted(caps)} - missing numbers {gaps}.", None, "doc")
    if missing_caps:
        add("MAJOR", 0, "FIG_REF_NO_CAPTION", f"Text cites Figure(s) {missing_caps} but no caption found.", None, "doc")
    if unreferenced:
        add("MAJOR", 0, "FIG_NEVER_CITED", f"Figure(s) {unreferenced} have captions but are never referenced in the text.", None, "doc")
    return len(doc)


def write_reports(outdir):
    findings.sort(key=lambda f: (-SEV[f["severity"]], str(f["page"]).zfill(5)))
    with open(f"{outdir}/findings.json", "w") as fh:
        json.dump(findings, fh, indent=2)
    c = {k: sum(1 for f in findings if f["severity"] == k) for k in SEV}
    lines = ["# Automated figure audit (first pass only - visual review still required)\n",
             f"**CRITICAL: {c['CRITICAL']}  |  MAJOR: {c['MAJOR']}  |  MINOR: {c['MINOR']}**\n"]
    for sev in ("CRITICAL", "MAJOR", "MINOR"):
        items = [f for f in findings if f["severity"] == sev]
        if not items:
            continue
        lines.append(f"\n## {sev}\n")
        for f in items:
            loc = (f"p.{f['page']}" if isinstance(f["page"], int) else str(f["page"])) if f["page"] != 0 else "doc"
            bb = f" @ {f['bbox']}" if f["bbox"] else ""
            lines.append(f"- [{f['code']}] {loc}{bb}: {f['message']}")
    open(f"{outdir}/findings.md", "w").write("\n".join(lines))
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--out", default="audit_out")
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--pages", default="")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    sel = set(int(x) for x in a.pages.split(",") if x.strip().isdigit()) if a.pages else None
    for p in a.inputs:
        if p.lower().endswith(".pdf"):
            n = audit_pdf(p, a.out, a.dpi, sel)
            print(f"[audited {n} pages of {p}]", file=sys.stderr)
        else:
            audit_image_file(p, os.path.basename(p))
    write_reports(a.out)


if __name__ == "__main__":
    main()
