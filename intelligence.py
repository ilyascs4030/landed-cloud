"""Image inference on the app server. No remote inference."""

import io
import re
import threading

import numpy as np
from PIL import Image, ImageOps

from get_models import ROOT


def photo(raw):
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if (
                im.format not in ("PNG", "JPEG", "WEBP")
                or im.width * im.height > 8000000
            ):
                raise ValueError
            im = ImageOps.exif_transpose(im).convert("RGBA")
            blank = Image.new("RGB", im.size, "white")
            blank.paste(im, mask=im.getchannel("A"))
            blank.thumbnail((768, 768))
            return blank
    except Exception:
        raise ValueError(
            "Use a valid JPG, PNG or WebP of at most 8 megapixels."
        ) from None


def norm(z):
    return z / np.maximum(np.linalg.norm(z, axis=-1, keepdims=True), 1e-9)


class Clip:
    def __init__(self):
        import onnxruntime as ort
        ort.disable_telemetry_events()

        self.lock = threading.Lock()
        cfg = ort.SessionOptions()
        cfg.intra_op_num_threads = 1
        cfg.inter_op_num_threads = 1
        cfg.enable_cpu_mem_arena = False
        cfg.enable_mem_pattern = False
        cfg.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        self.vis = ort.InferenceSession(
            str(ROOT / "vision_model_quantized.onnx"),
            cfg,
            providers=["CPUExecutionProvider"],
        )

    def image(self, im):
        im = ImageOps.pad(
            im, (224, 224), method=Image.Resampling.BICUBIC, color="white"
        )
        x = np.asarray(im) / 255.0
        x = (x - [0.48145466, 0.4578275, 0.40821073]) / [
            0.26862954,
            0.26130258,
            0.27577711,
        ]
        with self.lock:
            return norm(
                self.vis.run(
                    None, {"pixel_values": x.transpose(2, 0, 1)[None].astype("float32")}
                )[0][0]
            )


def words(t):
    return {
        s.rstrip("s")
        for s in re.findall(r"[a-z0-9]+", t.lower())
        if s
        not in {
            "a",
            "of",
            "for",
            "the",
            "i",
            "need",
            "please",
            "want",
            "any",
            "to",
            "in",
            "with",
        }
    }


def search(offers, q="", im=None, clip=None, extra=""):
    products = {o["product_id"]: o for o in offers}
    query = words(q)
    # A text index has no thumbnail evidence. Never substitute text results for a photo.
    # Landed routes photo inputs through visual.rank instead.
    if im is not None:
        return []
    hits = []
    for pid, o in products.items():
        import taxonomy as tx

        if tx.reason(q, o["product"], o["specification"], pid):
            continue
        name = o["product"] + " " + o["specification"]
        tokens = words(name + " " + pid)
        overlap = len(tokens & query) / max(1, len(query))
        if q and q.casefold() == pid.casefold():
            overlap = 2.0
        if extra:
            overlap += 0.25 * len(words(extra) & tokens) / max(1, len(words(extra)))
        score = max(overlap, 0.5 if tx.cat(q) else 0)
        if not q or score > 0:
            hits.append((score, pid))
    return [pid for _, pid in sorted(hits, key=lambda x: -x[0])]
