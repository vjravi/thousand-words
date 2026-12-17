"""Build contact sheets from saved renders. Rows = styles, columns = (model config, demo hash).
python contact_sheet.py <out.png> <tag>:<label> [<tag>:<label> ...]   (tags = subfolders of /out/renders)"""
import os, re, sys
from PIL import Image, ImageDraw
from common import OUT, STYLES

T, PAD, HEAD, LEFT = 256, 6, 28, 120


def main(dst, specs):
    cols = []  # (label, {(style, demo): path})
    for spec in specs:
        tag, label = spec.split(":", 1)
        d = os.path.join(OUT, "renders", tag)
        files = {}
        for f in sorted(os.listdir(d)):
            m = re.match(r".*_(?P<style>[a-z-]+)_d(?P<n>\d+)\.png$", f)
            if m and m["style"] in STYLES:
                files[(m["style"], int(m["n"]))] = os.path.join(d, f)
        for n in sorted({k[1] for k in files}):
            cols.append((f"{label} / demo {n}", {s: files.get((s, n)) for s in STYLES}))
    styles = list(STYLES)
    W = LEFT + len(cols) * (T + PAD)
    H = HEAD + len(styles) * (T + PAD)
    sheet = Image.new("RGB", (W, H), "white")
    dr = ImageDraw.Draw(sheet)
    for ci, (label, m) in enumerate(cols):
        x = LEFT + ci * (T + PAD)
        dr.text((x + 4, 8), label, fill="black")
        for ri, s in enumerate(styles):
            y = HEAD + ri * (T + PAD)
            if ci == 0:
                dr.text((6, y + T // 2), s, fill="black")
            if m.get(s):
                sheet.paste(Image.open(m[s]).convert("RGB").resize((T, T), Image.LANCZOS), (x, y))
    sheet.save(dst)
    print("wrote", dst, sheet.size)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
