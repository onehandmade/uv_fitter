#!/usr/bin/env python3
"""
UV Texture Fitter
-----------------
Fits an image onto a UV template (guide) and fills the rest of the UV islands
with a background (generated glitch noise, a solid color, or a tiled image).

Requirements:   pip install pillow numpy

GUI:            python uv_fitter.py
Command line:   python uv_fitter.py --guide guide.png --image face.jpg --out texture.png
                    [--x 704 --y 1100 --size 640] [--bg noise|solid|tile]
                    [--tile tile.png] [--color 0,0,0] [--cell 4] [--density 18]
                    [--seed 7] [--pad 8] [--black-transparent] [--smooth]
                    [--transparent-outside]

The guide can be either:
  * a PNG whose UV islands are transparent (lines/background opaque), or
  * an opaque PNG whose UV islands are white/bright and the background dark.
The output has the same size as the guide.
"""
import argparse
import sys

import numpy as np
from PIL import Image, ImageFilter

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, colorchooser
    from PIL import ImageTk
except Exception:  # GUI is optional; command line mode still works
    tk = None

PALETTE = [(255, 20, 147), (0, 229, 255), (57, 255, 20), (255, 255, 255),
           (255, 42, 42), (255, 230, 0), (40, 60, 255)]
PREVIEW = 760


# --------------------------------------------------------------------------
# Core functions (shared by GUI and command line)
# --------------------------------------------------------------------------
def island_mask(guide, closing=2, pad=8):
    """Return (mask, lines): mask = UV islands (L, 255 inside, padded by `pad`
    pixels so seams do not show), lines = the guide's wire lines inside islands."""
    a = np.array(guide.convert("RGBA"))
    alpha = a[:, :, 3]
    if (alpha < 128).mean() > 0.02:
        isl = alpha < 128
    else:
        isl = a[:, :, :3].mean(axis=2) > 128
    m = Image.fromarray((isl * 255).astype(np.uint8), "L")
    for _ in range(closing):
        m = m.filter(ImageFilter.MaxFilter(3))
    for _ in range(closing):
        m = m.filter(ImageFilter.MinFilter(3))
    closed = np.array(m) > 0
    lines = Image.fromarray(((closed & ~isl) * 255).astype(np.uint8), "L")
    for _ in range(pad):
        m = m.filter(ImageFilter.MaxFilter(3))
    return m, lines


def make_noise(w, h, cell=4, density=0.18, seed=7):
    """Dithered neon RGB noise with a few glitch blocks, on a black base."""
    rng = np.random.default_rng(seed)
    gw, gh = -(-w // cell), -(-h // cell)
    pal = np.array(PALETTE, np.uint8)
    a = np.zeros((gh, gw, 3), np.uint8)
    hit = rng.random((gh, gw)) < density
    a[hit] = pal[rng.integers(0, len(pal), int(hit.sum()))]
    for _ in range(max(10, (gw * gh) // 1500)):
        bw = int(rng.integers(3, 13))
        bh = int(rng.integers(2, 9))
        x, y = int(rng.integers(0, gw)), int(rng.integers(0, gh))
        a[y:y + bh, x:x + bw] = pal[int(rng.integers(0, len(pal)))]
    im = Image.fromarray(a).resize((gw * cell, gh * cell), Image.NEAREST)
    return im.crop((0, 0, w, h))


def make_background(size, mode="noise", color=(0, 0, 0), tile=None,
                    cell=4, density=0.18, seed=7):
    w, h = size
    if mode == "solid":
        return Image.new("RGB", size, color)
    if mode == "tile" and tile is not None:
        tile = tile.convert("RGB")
        bg = Image.new("RGB", size)
        for x in range(0, w, tile.width):
            for y in range(0, h, tile.height):
                bg.paste(tile, (x, y))
        return bg
    return make_noise(w, h, cell, density, seed)


def prepare_image(img, black_transparent=False, threshold=20):
    """RGBA copy of the image; optionally turn near-black pixels transparent."""
    rgba = img.convert("RGBA")
    if black_transparent:
        arr = np.array(rgba)
        arr[:, :, 3] = np.where(arr[:, :, :3].max(axis=2) > threshold, 255, 0)
        rgba = Image.fromarray(arr, "RGBA")
    return rgba


def compose(bg, mask, char_rgba, x, y, w, smooth=False,
            transparent_outside=False, k=1.0):
    """Paste the image (position/size given in full-texture pixels, scaled by k
    for previews) on the background and cut everything outside the UV islands."""
    base = bg.copy()
    if char_rgba is not None:
        cw = max(1, int(w * k))
        ch = max(1, int(cw * char_rgba.height / char_rgba.width))
        res = Image.LANCZOS if smooth else Image.NEAREST
        c = char_rgba.resize((cw, ch), res)
        base.paste(c, (int(x * k), int(y * k)), c)
    if transparent_outside:
        out = base.convert("RGBA")
        out.putalpha(mask)
        return out
    return Image.composite(base, Image.new("RGB", base.size, (0, 0, 0)), mask)


# --------------------------------------------------------------------------
# GUI
# --------------------------------------------------------------------------
class App:
    def __init__(self, root):
        self.root = root
        root.title("UV Texture Fitter")
        self.guide = self.img = self.img_rgba = self.tile = None
        self.size = (2048, 2048)
        self.mask = self.lines = self.bg = None
        self.mask_s = self.lines_s = self.bg_s = None
        self.pk = 1.0
        self.color = (0, 0, 0)
        self.drag = None
        self.tkimg = None

        v = lambda cls, val: cls(value=val)
        self.x, self.y, self.w = v(tk.IntVar, 0), v(tk.IntVar, 0), v(tk.IntVar, 600)
        self.mode = v(tk.StringVar, "noise")
        self.cell, self.dens = v(tk.IntVar, 4), v(tk.IntVar, 18)
        self.seed = v(tk.IntVar, 7)
        self.pad, self.closing = v(tk.IntVar, 8), v(tk.IntVar, 2)
        self.blk, self.thr = v(tk.BooleanVar, False), v(tk.IntVar, 20)
        self.smooth = v(tk.BooleanVar, False)
        self.grid, self.transp = v(tk.BooleanVar, True), v(tk.BooleanVar, False)

        left = ttk.Frame(root, padding=8)
        left.grid(row=0, column=0, sticky="ns")
        self.canvas = tk.Canvas(root, width=PREVIEW, height=PREVIEW,
                                bg="#202020", highlightthickness=0)
        self.canvas.grid(row=0, column=1, padx=8, pady=8)
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_move)
        self.canvas.bind("<MouseWheel>", self.on_wheel)
        self.canvas.bind("<Button-4>", lambda e: self.zoom(1.05))
        self.canvas.bind("<Button-5>", lambda e: self.zoom(0.95))

        def btn(text, cmd):
            ttk.Button(left, text=text, command=cmd).pack(fill="x", pady=2)

        def scale(label, var, lo, hi, release=None):
            ttk.Label(left, text=label).pack(anchor="w")
            s = tk.Scale(left, from_=lo, to=hi, orient="horizontal", variable=var,
                         length=260, command=lambda _v: self.refresh())
            s.pack(fill="x")
            if release:
                s.bind("<ButtonRelease-1>", lambda e: release())
            return s

        btn("1. Load UV guide...", self.load_guide)
        btn("2. Load image...", self.load_image)
        self.lbl = ttk.Label(left, text="No guide / image loaded", wraplength=260)
        self.lbl.pack(anchor="w", pady=2)

        ttk.Label(left, text="Background").pack(anchor="w", pady=(8, 0))
        for text, val in (("Glitch noise", "noise"), ("Solid color", "solid"),
                          ("Tiled image", "tile")):
            ttk.Radiobutton(left, text=text, value=val, variable=self.mode,
                            command=self.rebuild_bg).pack(anchor="w")
        btn("Pick solid color...", self.pick_color)
        btn("Load tile image...", self.load_tile)
        scale("Noise cell size (px)", self.cell, 2, 16, self.rebuild_bg)
        scale("Noise density (%)", self.dens, 1, 60, self.rebuild_bg)
        row = ttk.Frame(left)
        row.pack(fill="x")
        ttk.Label(row, text="Seed").pack(side="left")
        ttk.Spinbox(row, from_=0, to=99999, textvariable=self.seed, width=8,
                    command=self.rebuild_bg).pack(side="left", padx=4)
        ttk.Button(row, text="Randomize", command=self.randomize).pack(side="left")

        self.sx = scale("Image X", self.x, 0, 2048)
        self.sy = scale("Image Y", self.y, 0, 2048)
        self.sw = scale("Image size (width)", self.w, 16, 4096)
        ttk.Checkbutton(left, text="Smooth scaling (default: pixel-sharp)",
                        variable=self.smooth, command=self.refresh).pack(anchor="w")
        ttk.Checkbutton(left, text="Treat black as transparent",
                        variable=self.blk, command=self.update_rgba).pack(anchor="w")
        scale("Black threshold", self.thr, 0, 80, self.update_rgba)
        scale("Edge padding (px)", self.pad, 0, 32, self.rebuild_mask)
        scale("Close grid lines (0-4)", self.closing, 0, 4, self.rebuild_mask)
        ttk.Checkbutton(left, text="Show guide lines in preview",
                        variable=self.grid, command=self.refresh).pack(anchor="w")
        ttk.Checkbutton(left, text="Transparent outside UV islands (export)",
                        variable=self.transp).pack(anchor="w")
        btn("Save texture PNG...", self.save)
        self.status = ttk.Label(left, text="Drag the image in the preview, "
                                "mouse wheel resizes.", wraplength=260)
        self.status.pack(anchor="w", pady=4)

    # ---- loading ----------------------------------------------------------
    def load_guide(self):
        p = filedialog.askopenfilename(title="UV guide",
                                       filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.tga *.webp")])
        if not p:
            return
        try:
            self.guide = Image.open(p).convert("RGBA")
        except Exception as e:
            messagebox.showerror("Error", str(e))
            return
        self.size = self.guide.size
        for s in (self.sx, self.sy):
            s.config(to=self.size[0])
        self.sw.config(to=self.size[0] * 2)
        self.pk = PREVIEW / max(self.size)
        self.rebuild_mask()
        self.rebuild_bg()
        self.say(f"Guide loaded: {self.size[0]}x{self.size[1]}")

    def load_image(self):
        p = filedialog.askopenfilename(title="Image to fit",
                                       filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.webp")])
        if not p:
            return
        try:
            self.img = Image.open(p)
            self.img.load()
        except Exception as e:
            messagebox.showerror("Error", str(e))
            return
        self.w.set(int(self.size[0] * 0.3))
        self.x.set((self.size[0] - self.w.get()) // 2)
        self.y.set(int(self.size[1] * 0.55))
        self.update_rgba()
        self.say(f"Image loaded: {self.img.width}x{self.img.height}")

    def load_tile(self):
        p = filedialog.askopenfilename(title="Tile image")
        if p:
            try:
                self.tile = Image.open(p)
                self.tile.load()
            except Exception as e:
                messagebox.showerror("Error", str(e))
                return
            self.mode.set("tile")
            self.rebuild_bg()

    def pick_color(self):
        c = colorchooser.askcolor(color="#%02x%02x%02x" % self.color)
        if c and c[0]:
            self.color = tuple(int(v) for v in c[0])
            self.mode.set("solid")
            self.rebuild_bg()

    def randomize(self):
        self.seed.set(int(np.random.randint(0, 99999)))
        self.rebuild_bg()

    # ---- rebuilding caches ------------------------------------------------
    def rebuild_mask(self):
        if self.guide is None:
            return
        self.mask, self.lines = island_mask(self.guide, self.closing.get(), self.pad.get())
        ss = self.small()
        self.mask_s = self.mask.resize(ss, Image.BILINEAR)
        self.lines_s = self.lines.resize(ss, Image.BOX).point(lambda p: min(255, p * 4))
        self.refresh()

    def rebuild_bg(self):
        if self.guide is None:
            return
        self.bg = make_background(self.size, self.mode.get(), self.color, self.tile,
                                  self.cell.get(), self.dens.get() / 100.0, self.seed.get())
        self.bg_s = self.bg.resize(self.small(), Image.BOX)
        self.refresh()

    def update_rgba(self):
        if self.img is not None:
            self.img_rgba = prepare_image(self.img, self.blk.get(), self.thr.get())
        self.refresh()

    def small(self):
        return (max(1, round(self.size[0] * self.pk)), max(1, round(self.size[1] * self.pk)))

    # ---- preview ----------------------------------------------------------
    def refresh(self):
        if self.bg_s is None or self.mask_s is None:
            return
        out = compose(self.bg_s, self.mask_s, self.img_rgba, self.x.get(), self.y.get(),
                      self.w.get(), self.smooth.get(), False, self.pk)
        if self.grid.get():
            out.paste((220, 220, 220), mask=self.lines_s)
        self.tkimg = ImageTk.PhotoImage(out)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self.tkimg)

    def on_press(self, e):
        self.drag = (e.x / self.pk - self.x.get(), e.y / self.pk - self.y.get())

    def on_move(self, e):
        if self.drag:
            self.x.set(int(e.x / self.pk - self.drag[0]))
            self.y.set(int(e.y / self.pk - self.drag[1]))
            self.refresh()

    def on_wheel(self, e):
        self.zoom(1.05 if e.delta > 0 else 0.95)

    def zoom(self, f):
        self.w.set(max(16, int(self.w.get() * f)))
        self.refresh()

    # ---- saving -----------------------------------------------------------
    def save(self):
        if self.bg is None:
            messagebox.showinfo("UV Texture Fitter", "Load a UV guide first.")
            return
        p = filedialog.asksaveasfilename(defaultextension=".png",
                                         filetypes=[("PNG", "*.png")],
                                         initialfile="texture_out.png")
        if not p:
            return
        out = compose(self.bg, self.mask, self.img_rgba, self.x.get(), self.y.get(),
                      self.w.get(), self.smooth.get(), self.transp.get(), 1.0)
        out.save(p)
        self.say("Saved: " + p)

    def say(self, text):
        self.status.config(text=text)
        if self.guide is not None:
            self.lbl.config(text=f"Guide {self.size[0]}x{self.size[1]}"
                                 + ("  |  image loaded" if self.img is not None else ""))


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def run_cli(a):
    guide = Image.open(a.guide).convert("RGBA")
    mask, _ = island_mask(guide, a.closing, a.pad)
    tile = Image.open(a.tile) if a.tile else None
    color = tuple(int(c) for c in a.color.split(","))
    bg = make_background(guide.size, a.bg, color, tile, a.cell, a.density / 100.0, a.seed)
    char = None
    if a.image:
        char = prepare_image(Image.open(a.image), a.black_transparent, a.threshold)
        size = a.size or int(guide.width * 0.3)
        x = a.x if a.x is not None else (guide.width - size) // 2
        y = a.y if a.y is not None else int(guide.height * 0.55)
    else:
        x = y = size = 0
    out = compose(bg, mask, char, x, y, size, a.smooth, a.transparent_outside)
    out.save(a.out)
    print("Saved", a.out)


def main():
    ap = argparse.ArgumentParser(description="Fit an image onto a UV guide.")
    ap.add_argument("--guide")
    ap.add_argument("--image")
    ap.add_argument("--out", default="texture_out.png")
    ap.add_argument("--x", type=int)
    ap.add_argument("--y", type=int)
    ap.add_argument("--size", type=int, help="image width in texture pixels")
    ap.add_argument("--bg", choices=["noise", "solid", "tile"], default="noise")
    ap.add_argument("--tile")
    ap.add_argument("--color", default="0,0,0")
    ap.add_argument("--cell", type=int, default=4)
    ap.add_argument("--density", type=float, default=18)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--pad", type=int, default=8)
    ap.add_argument("--closing", type=int, default=2)
    ap.add_argument("--threshold", type=int, default=20)
    ap.add_argument("--black-transparent", action="store_true")
    ap.add_argument("--smooth", action="store_true")
    ap.add_argument("--transparent-outside", action="store_true")
    a = ap.parse_args()
    if a.guide:
        run_cli(a)
        return
    if tk is None:
        sys.exit("tkinter is not available. Install it or use the command line mode.")
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
