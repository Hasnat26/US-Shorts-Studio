"""Cut a sheet of painted figures into separate transparent PNGs.

Works on sheets drawn on a plain light background (paper, cream, white) with ink outlines,
the usual layout of a character pose sheet or a row of mouth shapes.

  python scripts/sheet_cut.py SHEET OUT_DIR --names a,b,c [options]

Each figure is found automatically (or by --grid ROWSxCOLS), in reading order: top row
first, left to right. --names gives one file name per figure; "-" skips a figure.

How the background is removed: the background colour is taken from the sheet's border.
Pixels close to it that are connected to the border become transparent. Gaps in the ink
outline narrower than about 2 x --seal pixels are bridged first, so light fur or paper-white
fill inside the outline stays opaque even when it is almost the background colour. Closed
background pockets (between an arm and the body) are removed only with --holes, because a pale
palm or a white patch inside the outline can look the same.
Edge pixels get a soft alpha from their distance to the background colour, and the background
tint is taken out of them, so the ink outline stays clean on any new background.

Options:
  --grid 2x3             split into equal cells instead of finding figures
  --tol 8                colour distance (0-441) still counted as background
  --seal 3               bridge outline gaps up to about twice this many pixels
  --margin 12            transparent margin kept around each trimmed figure
  --height 900           scale every figure to this trimmed height
  --max-height 1400      only shrink figures taller than this
  --match-height FILE    scale to the trimmed height of an existing cut PNG
                         (e.g. a large single head to the size of the heads on a face sheet)
  --holes                also clear closed background pockets inside a figure
  --check                also write OUT_DIR/<sheet>-check.png (figures on light, dark and checker)

Needs numpy, Pillow and scipy.
"""
import argparse
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

DISK = ndimage.generate_binary_structure(2, 1)


def background_colour(rgb):
    """Median colour of the outer 4-pixel border."""
    b = 4
    edge = np.concatenate([rgb[:b].reshape(-1, 3), rgb[-b:].reshape(-1, 3),
                           rgb[:, :b].reshape(-1, 3), rgb[:, -b:].reshape(-1, 3)])
    return np.median(edge, axis=0)


def alpha_matte(rgb, tol=8.0, seal=3, holes=False, bg=None):
    """Return (alpha 0..1, cleaned rgb, background colour) for a sheet on a plain background."""
    rgb = rgb.astype(np.float32)
    bg = background_colour(rgb) if bg is None else np.asarray(bg, np.float32)
    dist = np.sqrt(((rgb - bg) ** 2).sum(axis=2))
    # background-like: close to the paper colour, or lighter than it (the pale glow that
    # painted and generated art often leaves just outside an ink line)
    cand = (dist < tol) | (rgb >= bg - 3).all(axis=2)
    # bridge small outline gaps, then flood from the border
    sealed = cand & ~ndimage.binary_dilation(~cand, DISK, iterations=seal) if seal > 0 else cand
    labels, _ = ndimage.label(sealed, DISK)
    border = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    outside = np.isin(labels, border[border > 0])
    if seal > 0:  # grow back to the outline, but only through background-coloured pixels
        outside = ndimage.binary_dilation(outside, DISK, iterations=seal + 1) & cand
    bgmask = outside
    if holes:
        inner, n = ndimage.label(cand & ~outside, DISK)
        if n:
            area = ndimage.sum(np.ones_like(dist), inner, np.arange(1, n + 1))
            mean_d = ndimage.mean(dist, inner, np.arange(1, n + 1))
            # a real pocket of background: sizeable and very close to the background colour
            keep = (area > rgb.shape[0] * rgb.shape[1] * 2e-4) & (mean_d < tol * 0.5)
            bgmask = bgmask | np.isin(inner, np.flatnonzero(keep) + 1)
    alpha = (~bgmask).astype(np.float32)
    # soft edge: foreground pixels touching the background take alpha from their colour distance
    band = ~bgmask & ndimage.binary_dilation(bgmask, DISK, iterations=2)
    edge_ref = 70.0
    alpha[band] = np.clip((dist[band] - tol) / (edge_ref - tol), 0.0, 1.0)
    alpha = ndimage.gaussian_filter(alpha, 0.5)
    # choke the edge a little so no pale paper fringe shows on a dark background
    alpha = np.clip((alpha - 0.2) / 0.8, 0.0, 1.0)
    # take the background tint out of partly transparent pixels
    a = alpha[..., None]
    clean = np.where(a > 0.02, (rgb - (1 - a) * bg) / np.maximum(a, 0.02), rgb)
    return alpha, np.clip(clean, 0, 255), bg


PAPER = (250, 244, 231)


def defringe(img, reach=4, tol=30.0):
    """Take the pale paper rim off a cut figure: clear paper-like pixels within `reach` of its edge
    (the ink outline stops it, so pale fur inside stays), then pull the edge in by a pixel."""
    a = np.asarray(img.convert("RGBA")).copy()
    rgb = a[..., :3].astype(np.float32)
    paper = (np.sqrt(((rgb - PAPER) ** 2).sum(axis=2)) < tol) | (rgb >= np.array(PAPER) - 4).all(axis=2)
    clear = a[..., 3] < 128
    for _ in range(reach):
        clear |= ndimage.binary_dilation(clear, DISK) & paper
    alpha = ndimage.minimum_filter(np.where(clear, 0, a[..., 3]).astype(np.float32), 3)
    a[..., 3] = ndimage.gaussian_filter(alpha, 0.5).round()
    return Image.fromarray(a, "RGBA")


def find_figures(alpha, join=8, min_part=0.002):
    """Bounding boxes and label masks of separate figures, in reading order."""
    solid = alpha > 0.5
    grown = ndimage.binary_dilation(solid, DISK, iterations=join)
    labels, n = ndimage.label(grown, DISK)
    if n == 0:
        return []
    areas = ndimage.sum(solid, labels, np.arange(1, n + 1))
    big = [i + 1 for i in range(n) if areas[i] >= areas.max() * 0.05]
    boxes = {i: ndimage.find_objects((labels == i).astype(int))[0] for i in big}
    owner = {i: i for i in big}
    # small separate marks (a loose fur stroke) join the nearest figure if close, else are dropped
    for i in range(1, n + 1):
        if i in owner or areas[i - 1] < areas.max() * min_part * 0.01:
            continue
        sl = ndimage.find_objects((labels == i).astype(int))[0]
        cy, cx = (sl[0].start + sl[0].stop) / 2, (sl[1].start + sl[1].stop) / 2
        best, gap = None, 1e9
        for j, b in boxes.items():
            dy = max(b[0].start - cy, 0, cy - b[0].stop)
            dx = max(b[1].start - cx, 0, cx - b[1].stop)
            if max(dx, dy) < gap:
                best, gap = j, max(dx, dy)
        if best is not None and gap <= 4 * join:
            owner[i] = best
    figs = []
    for i in big:
        mask = np.isin(labels, [k for k, v in owner.items() if v == i])
        ys, xs = np.nonzero(mask & (alpha > 0.02))
        figs.append({"mask": mask, "box": (ys.min(), xs.min(), ys.max() + 1, xs.max() + 1)})
    return reading_order(figs)


def reading_order(figs):
    """Group figures into rows (vertical overlap) and sort each row left to right."""
    figs = sorted(figs, key=lambda f: f["box"][0])
    rows = []
    for f in figs:
        top, bottom = f["box"][0], f["box"][2]
        for row in rows:
            rt, rb = row[0]["box"][0], row[0]["box"][2]
            overlap = min(bottom, rb) - max(top, rt)
            if overlap > 0.5 * min(bottom - top, rb - rt):
                row.append(f)
                break
        else:
            rows.append([f])
    rows.sort(key=lambda r: min(f["box"][0] for f in r))
    return [f for row in rows for f in sorted(row, key=lambda f: f["box"][1])]


def strip_figure(alpha, cell):
    """The figure inside one cell: its sizeable parts only, so stray specks don't stretch the box."""
    solid = (alpha > 0.5) & cell
    labels, n = ndimage.label(ndimage.binary_dilation(solid, DISK, iterations=3), DISK)
    if n == 0:
        return None
    areas = ndimage.sum(solid, labels, np.arange(1, n + 1))
    keep = np.isin(labels, np.flatnonzero(areas >= areas.max() * 0.05) + 1) & cell
    ys, xs = np.nonzero(keep & (alpha > 0.02))
    return {"mask": keep, "box": (ys.min(), xs.min(), ys.max() + 1, xs.max() + 1)}


def valley_figures(alpha, n):
    """Split one row of n figures that touch (ear tip to ear tip) at the n-1 thinnest columns."""
    solid = alpha > 0.5
    rows = np.flatnonzero(solid.any(axis=1))
    if len(rows) == 0 or n < 2:
        return []
    col = ndimage.uniform_filter1d(solid.sum(axis=0).astype(float), 9)
    xs = np.flatnonzero(col > 0)
    x0, x1 = xs.min(), xs.max() + 1
    step = (x1 - x0) / n
    cuts = []
    for k in range(1, n):  # thinnest column near each expected boundary
        lo, hi = int(x0 + (k - 0.4) * step), int(x0 + (k + 0.4) * step)
        cuts.append(lo + int(np.argmin(col[lo:hi])))
    edges = [0] + cuts + [alpha.shape[1]]
    figs = []
    for a, b in zip(edges, edges[1:]):
        cell = np.zeros_like(solid)
        cell[:, a:b] = True
        figs.append(strip_figure(alpha, cell))
    return figs


def one_row(alpha):
    """True when every figure sits in one horizontal band."""
    rows = (alpha > 0.5).any(axis=1)
    edges = np.flatnonzero(np.diff(rows.astype(int)))
    return len(edges) <= 2


def grid_figures(alpha, rows, cols):
    h, w = alpha.shape
    figs = []
    for r in range(rows):
        for c in range(cols):
            cell = np.zeros_like(alpha, dtype=bool)
            cell[r * h // rows:(r + 1) * h // rows, c * w // cols:(c + 1) * w // cols] = True
            figs.append(strip_figure(alpha, cell))
    return figs


def crop_figure(rgb, alpha, fig, margin):
    y0, x0, y1, x1 = fig["box"]
    a = np.where(fig["mask"], alpha, 0.0)[y0:y1, x0:x1]
    rgba = np.dstack([rgb[y0:y1, x0:x1], a * 255]).round().astype(np.uint8)
    img = Image.fromarray(rgba, "RGBA")
    out = Image.new("RGBA", (img.width + 2 * margin, img.height + 2 * margin), (0, 0, 0, 0))
    out.paste(img, (margin, margin))
    return out


def trimmed_height(img):
    box = img.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    return 0 if box is None else box[3] - box[1]


def resize_to(img, height, margin):
    inner = img.height - 2 * margin
    if inner <= 0 or inner == height:
        return img
    k = height / inner
    return img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)


def check_sheet(images):
    """Each cut figure on a checkerboard, a dark green and a sky blue tile, one row per figure."""
    tile_h = 260
    rows = []
    for img in images:
        k = tile_h / img.height
        im = img.resize((max(1, round(img.width * k)), tile_h), Image.LANCZOS)
        cb = Image.new("RGB", im.size, (255, 255, 255))
        cbp = np.asarray(cb).copy()
        yy, xx = np.mgrid[0:im.height, 0:im.width]
        cbp[((yy // 12 + xx // 12) % 2) == 1] = (200, 200, 200)
        tiles = [Image.fromarray(cbp), Image.new("RGB", im.size, (40, 70, 45)), Image.new("RGB", im.size, (170, 210, 240))]
        for t in tiles:
            t.paste(im, (0, 0), im)
        row = Image.new("RGB", (im.width * 3 + 20, tile_h), (255, 255, 255))
        for i, t in enumerate(tiles):
            row.paste(t, (i * (im.width + 10), 0))
        rows.append(row)
    sheet = Image.new("RGB", (max(r.width for r in rows), sum(r.height + 10 for r in rows)), (255, 255, 255))
    y = 0
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.height + 10
    return sheet


def parse_grid(text):
    try:
        r, c = (int(v) for v in text.lower().split("x"))
    except ValueError:
        raise ValueError("--grid must look like 2x3 (rows x columns).")
    if not (1 <= r <= 20 and 1 <= c <= 20):
        raise ValueError("--grid rows and columns must be 1 to 20.")
    return r, c


def cut(sheet, out_dir, names, grid=None, tol=8.0, seal=3, margin=12, height=None,
        max_height=None, match_height=None, holes=False, check=False):
    rgb = np.asarray(Image.open(sheet).convert("RGB"))
    alpha, clean, _ = alpha_matte(rgb, tol=tol, seal=seal, holes=holes)
    if grid:
        figs = grid_figures(alpha, *grid)
    else:  # figures drawn close together (ear tip to ear tip) need a smaller join distance
        for join in (8, 5, 3, 1):
            figs = find_figures(alpha, join=join)
            if len(figs) >= len(names):
                break
        if len(figs) < len(names) and one_row(alpha):
            figs = valley_figures(alpha, len(names))
    if len(figs) != len(names):
        raise ValueError(f"Found {len(figs)} figure(s) on {Path(sheet).name} but got {len(names)} name(s). "
                         "Give one name per figure in reading order, '-' to skip one, or use --grid.")
    if match_height:
        height = trimmed_height(Image.open(match_height).convert("RGBA"))
        if not height:
            raise ValueError("--match-height image has no visible pixels.")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, fig in zip(names, figs):
        if name == "-":
            continue
        if fig is None:
            raise ValueError(f"Grid cell for {name} is empty.")
        img = crop_figure(clean, alpha, fig, margin)
        if height:
            img = resize_to(img, height, margin)
        elif max_height and img.height - 2 * margin > max_height:
            img = resize_to(img, max_height, margin)
        path = out_dir / f"{name}.png"
        img.save(path)
        written.append((path, img))
    if check and written:
        check_sheet([img for _, img in written]).save(out_dir / f"{Path(sheet).stem}-check.png")
    return [p for p, _ in written]


def main(argv=None):
    p = argparse.ArgumentParser(description="Cut a sheet of painted figures into transparent PNGs.")
    p.add_argument("sheet")
    p.add_argument("out_dir")
    p.add_argument("--names", required=True, help="comma-separated file names in reading order; '-' skips")
    p.add_argument("--grid")
    p.add_argument("--tol", type=float, default=8.0)
    p.add_argument("--seal", type=int, default=3)
    p.add_argument("--margin", type=int, default=12)
    p.add_argument("--height", type=int)
    p.add_argument("--max-height", type=int)
    p.add_argument("--match-height")
    p.add_argument("--holes", action="store_true")
    p.add_argument("--check", action="store_true")
    a = p.parse_args(argv)
    try:
        names = [n.strip() for n in a.names.split(",")]
        for n in names:
            if n != "-" and not all(ch.isalnum() or ch in "-_" for ch in n):
                raise ValueError(f"Invalid name {n!r}: use letters, digits, - and _.")
        if not 0 < a.tol < 200 or not 0 <= a.seal <= 20 or not 0 <= a.margin <= 200:
            raise ValueError("--tol must be 0-200, --seal 0-20, --margin 0-200.")
        paths = cut(a.sheet, a.out_dir, names, grid=parse_grid(a.grid) if a.grid else None, tol=a.tol,
                    seal=a.seal, margin=a.margin, height=a.height, max_height=a.max_height,
                    match_height=a.match_height, holes=a.holes, check=a.check)
    except (ValueError, OSError) as e:
        print("sheet_cut stopped:", e, file=sys.stderr)
        return 1
    for path in paths:
        print("wrote", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
