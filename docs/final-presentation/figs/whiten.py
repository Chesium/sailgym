"""White-background, tightly cropped copies of report figures for the deck.

No re-plotting: pixels whose channels are all >= 245 (the figures' off-white
and pale-blue fills) become pure white, matching the slide, then the image is
cropped to its content. Run from this folder: python whiten.py
"""

import numpy as np
from PIL import Image

# output name: (source, rows to drop from the top before cropping)
FIGS = {
    "u_tracks_white.png": ("../../intermediate-presentation/figs/u_tracks.png", 0),
}
PAD = 6

for out, (src, top) in FIGS.items():
    a = np.asarray(Image.open(src).convert("RGB"))[top:].copy()
    a[(a >= 245).all(axis=2)] = 255
    ink = np.argwhere((a < 255).any(axis=2))
    (y0, x0), (y1, x1) = ink.min(0), ink.max(0)
    a = a[max(y0 - PAD, 0) : y1 + PAD + 1, max(x0 - PAD, 0) : x1 + PAD + 1]
    assert (a[0] == 255).all() and (a[-1] == 255).all(), out
    Image.fromarray(a).save(out)
    print(out, a.shape[1], "x", a.shape[0])
