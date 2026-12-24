"""Reproducible stress variants of a rendered RGB page, never originals."""

import cv2
import numpy as np
from PIL import Image

EFFECTS = ("blur", "skew", "jpeg", "glare", "crop", "fade")


def apply(image, effect, level):
    if effect not in EFFECTS or level not in (1, 2, 3):
        raise ValueError("unknown degradation")
    a = np.array(image.convert("RGB"))
    h, w = a.shape[:2]
    i = level - 1
    if effect == "blur":
        out = cv2.GaussianBlur(a, (0, 0), (0.7, 1.3, 2.2)[i])
    elif effect == "skew":
        transform = cv2.getRotationMatrix2D((w / 2, h / 2), (1.2, 3, 6)[i], 1)
        out = cv2.warpAffine(a, transform, (w, h), borderValue=(255, 255, 255))
    elif effect == "jpeg":
        ok, jpeg = cv2.imencode(".jpg", a[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, (70, 35, 10)[i]])
        if not ok:
            raise ValueError("jpeg")
        out = cv2.imdecode(jpeg, 1)[:, :, ::-1]
    elif effect == "glare":
        y, x = np.ogrid[:h, :w]
        strength = (0.55, 0.8, 1)[i] * np.exp(-((x / w - 0.78) ** 2 + (y / h - 0.32) ** 2) / 0.02)
        out = a + (255.0 - a) * strength[:, :, None]
    elif effect == "crop":
        out = a[:, : max(1, int(w * (0.96, 0.86, 0.70)[i]))]
    else:
        out = a + (255.0 - a) * (0.32, 0.62, 0.85)[i]
    return Image.fromarray(out.astype(np.uint8))
