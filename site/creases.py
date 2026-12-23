"""Draw the light creases laid over the white paper used for the reader's spreadsheet. Only needed to change the texture.

Usage: uv run --no-project --with numpy --with pillow --with scipy python creases.py
"""

from pathlib import Path

import numpy as np
from PIL import Image
from scipy.interpolate import LinearNDInterpolator
from scipy.ndimage import gaussian_filter, zoom

rng, W, H = np.random.default_rng(3), 1500, 900
y, x = np.mgrid[0:H, 0:W].astype(np.float32)


def noise(size, amount):
    k = max(1, int(size // 6))
    n = zoom(gaussian_filter(rng.normal(size=(H // k + 3, W // k + 3)), size / k), k, order=1)[:H, :W]
    return n / n.std() * amount


X = x + noise(60, 16) + noise(16, 3) + noise(5, 0.8)
Y = y + noise(60, 16) + noise(16, 3) + noise(5, 0.8)
height = np.zeros((H, W))
for cell, amount in ((430, 30), (240, 15), (120, 4.5), (55, 1)):  # a few broad folds, then slighter ones
    n = int((W + 500) * (H + 500) / cell**2)
    points = np.r_[np.c_[rng.uniform(-250, W + 250, n), rng.uniform(-250, H + 250, n)], [[-400, -400], [W + 400, -400], [-400, H + 400], [W + 400, H + 400]]]
    height += np.nan_to_num(LinearNDInterpolator(points, rng.normal(size=len(points)) * amount)(X, Y))
height += noise(26, 1.6)


def lit(surface, depth):
    """Light from the top left."""
    gy, gx = np.gradient(surface)
    light = np.array([-0.55, -0.6, 0.58]) / np.linalg.norm([-0.55, -0.6, 0.58])
    return (-depth * gx * light[0] - depth * gy * light[1] + light[2]) / np.sqrt(1 + (depth * gx) ** 2 + (depth * gy) ** 2)


shade = 0.8 * lit(gaussian_filter(height, 0.8), 1.5) + 0.2 * lit(gaussian_filter(height, 5), 2.2)
shade = (shade - np.median(shade)) / shade.std()
hollow = gaussian_filter(height, 14) - height
hollow = np.clip(hollow / hollow.std(), 0, 3)
grain = gaussian_filter(rng.normal(size=(H, W)), 0.7)
value = 252 + np.where(shade > 0, np.tanh(shade * 0.75) * 4, np.tanh(shade * 0.62) * 11) - hollow * 0.5 + grain / grain.std() * 0.5
sheet = np.stack([value - 0.6, value, value + 0.4], -1)
Image.fromarray(np.clip(sheet, 0, 255).astype(np.uint8)).save(Path(__file__).with_name("paper.webp"), quality=72, method=6)
