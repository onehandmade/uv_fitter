# UV texture fitter

## AI warning

This tool and its documentation were written with the help of an AI assistant (Claude, by Anthropic). AI can make mistakes, so please keep this in mind:

- It may contain bugs or behave differently on your browser, computer or files than it did in testing.
- It was tested in a headless browser with a few sample guides. Other guides may need different settings, and some may not work.
- The optional Python version was only tested in its command-line mode. Its window was not tested.
- Keep your original images and guides. The tool does not change them, but always keep backups of your work.
- Check the saved texture on your model before using it for anything important, and check that you have the right to use the images you put in it.

If something does not work, check the Troubleshooting section below.

Fits an image onto a UV guide (the flat template of a 3D model, such as a hoodie) and fills the rest of the UV pieces with a background: glitch noise, a solid color, or a tiled image. The result is a texture PNG you can use in a 3D tool or game.

It is a single file, `uv_fitter.html`, that runs in your browser. It needs no install and works offline.

## Quick start

1. Double-click `uv_fitter.html`. It opens in Chrome, Edge or Firefox.
2. Click **Load UV guide** and pick your guide PNG.
3. Click **Load image** and pick the picture to fit.
4. Drag the image in the preview to move it. Use the mouse wheel to resize it.
5. Click **Save texture PNG**.

Nothing is uploaded anywhere. Your files are only read inside the browser.

## What the guide must look like

The tool finds the UV pieces automatically in one of two ways:

- **Transparent pieces:** the pieces are transparent and the lines and background are opaque. This is the format of the guides this was tested with.
- **White pieces:** the pieces are white or bright on a dark background (no transparency).

A guide with black pieces on a white background is not supported. Invert it first.

## Controls

**Output size.** Match the guide, 512, 1024, 2048, 4096, or a custom width and height (up to 8192). The guide is stretched to the chosen size, so use a square size for a square guide. Your image placement scales with the size, so you can change the size without moving things.

**Image placement.** X, Y and width sliders, or drag and mouse wheel in the preview.
- *Smooth scaling:* off keeps pixels sharp (best for pixel and dither art). On gives smooth edges.
- *Black becomes transparent:* near-black pixels of the image show the background instead. *Black threshold* sets how dark counts as black.

**Background.**
- *Glitch noise:* neon pixel noise with a few glitch blocks. *Noise cell size* sets the pixel size, *density* how much of the surface is covered, and *seed* gives a different pattern. *Randomize noise* picks a new seed.
- *Solid color:* one flat color.
- *Tiled image:* repeats a picture you load with **Load tile image**.

**Edges.**
- *Padding past edges:* extends the texture a few pixels beyond each UV piece so no seams or black lines show on the model.
- *Close grid lines:* fills the thin lines of the guide's wireframe so pieces are solid. Raise it if you see holes or lines inside pieces.
- *Show guide lines in preview:* only affects the preview, not the saved file.
- *Transparent outside the UV pieces:* saves with transparency instead of black outside the pieces.

## Tips

- Guides have front and back sides in different places. If the picture lands on the wrong side of your model, move it to the other side of the torso piece.
- Large sizes take memory. 4096 is fine on most computers. 8192 may fail on weaker devices. If it fails, pick a smaller size.
- At 4096, changing padding or grid lines can take a few seconds.

## Troubleshooting

- **Nothing shows after loading a guide:** the guide may be in the unsupported black-on-white format. Invert it, or check that the pieces are transparent or white.
- **Holes or lines inside pieces:** raise *Close grid lines*.
- **Thin black seams on the 3D model:** raise *Padding past edges*.
- **Image looks blurry:** turn *Smooth scaling* off.

## Optional alternative: Python version

You do not need this. The HTML file does everything on its own. It is included only as an alternative for people who prefer a desktop window or want to run it from the command line.

The file is `optional/uv_fitter.py`. It needs Python 3 and `pip install pillow numpy`.

- Window: `python optional/uv_fitter.py`
- No window (batch use): `python optional/uv_fitter.py --guide guide.png --image face.jpg --x 704 --y 1100 --size 640 --out texture.png`

It has the same controls. The noise pattern for a given seed differs from the HTML version.

## About

Made for Dani, who is mozgássérült (mobility-impaired) and builds accessibility tools where game companies do not. Credit: Dani.
