"""Measure both omitted source ink and spurious vector ink."""

import cv2
import numpy as np
import pymupdf as fitz


def render(data, w, h):
    with fitz.open(stream=data, filetype="svg") as doc:
        page = doc[0]
        matrix = fitz.Matrix(w / page.rect.width, h / page.rect.height)
        image = page.get_pixmap(matrix=matrix, colorspace=fitz.csGRAY)
        return np.frombuffer(image.samples, np.uint8).reshape(image.height, image.width)[:h, :w]


def compare(reference, actual, threshold=190, tolerance=2):
    if reference.shape != actual.shape:
        raise ValueError((reference.shape, actual.shape))
    original = (reference < threshold).astype(np.uint8)
    rendered = (actual < threshold).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * tolerance + 1,) * 2)

    def covered(a, b):
        size = int(a.sum())
        if not size:
            return 100.0 if not b.any() else 0.0
        miss = a & (1 - cv2.dilate(b, kernel))
        return round(100 - 100 * int(miss.sum()) / size, 3)

    return [covered(original, rendered), covered(rendered, original)]
