"""A compact, raking-light material contact sheet based on the active scene."""

from collections import Counter

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..ir import InteractiveInstance
from . import canopy, materials, resolve, signage, sprays


def _swatch(maps, tint=None):
    normal = np.asarray(maps.normal, dtype="f4") / 127.5 - 1
    color = np.asarray(maps.color, dtype="f4")[:, :, :3] / 255
    if tint is not None:
        # The canopy map stores neutral leaves. Use the mesh palette and
        # the same sRGB substrate as the viewport's tint-mask shader.
        color *= np.frombuffer(bytes.fromhex(tint), dtype="u1") / 200
    ao, rough, metal = np.moveaxis(np.asarray(maps.orm, dtype="f4") / 255, -1, 0)
    y, x = np.indices(ao.shape, dtype="f4") / ao.shape[0]
    light = np.dstack((-0.85 + x * 0.45, 0.76 - y * 0.6, 0.44 + np.zeros_like(x)))
    light /= np.linalg.norm(light, axis=2, keepdims=True)
    half = light + (0, 0, 1)
    half /= np.linalg.norm(half, axis=2, keepdims=True)
    facing = (normal * light).sum(axis=-1).clip(0, 1)
    shine = (normal * half).sum(axis=-1).clip(0, 1) ** (5 + 60 * (1 - rough))
    diffuse = (0.42 + 0.95 * facing) * ao
    specular = (0.16 + 0.72 * metal) * (1 - rough) * shine
    rgb = (
        color * diffuse[:, :, None]
        + specular[:, :, None]
        + np.asarray(maps.emissive, dtype="f4") / 340
    )
    return Image.fromarray(np.clip(rgb * 255, 0, 255).astype("u1"))


def sheet(scene, size, *, wetness=None, weathering=None):
    graph = scene.graph
    settings = graph.metadata.get("realism", {}) if graph else {}
    wetness = settings.get("wetness", 0) if wetness is None else wetness
    weathering = settings.get("weathering", 0.35) if weathering is None else weathering
    counts = Counter(resolve(p.material_id or p.material) for p in scene.parts)
    labels = [
        key
        for key in (graph.metadata.get("materials", {}).values() if graph else [])
        if key in counts
    ]
    labels.extend(
        key
        for key in ("running_brick", "fluted_stucco", "cast_concrete", "asphalt_road")
        if key in counts
    )
    labels.extend(key for key, _ in counts.most_common() if key)
    labels = list(dict.fromkeys(labels))[:6]
    sign = (
        next(
            (
                s
                for s in graph.walk()
                if isinstance(s, InteractiveInstance)
                and s.kind == "SurfaceGui"
                and s.properties.get("text")
            ),
            None,
        )
        if graph
        else None
    )
    if sign:
        labels = labels[:5] + ["signage"]
    if not labels:
        raise ValueError("No architectural materials in this scene")
    width, height = size
    columns = min(3, len(labels))
    rows = (len(labels) + columns - 1) // columns
    w, h = width // columns, height // rows
    bar = max(12, min(36, h // 6))
    out = Image.new("RGB", size, "#141A23")
    draw = ImageDraw.Draw(out)
    font = ImageFont.load_default(size=max(8, min(16, w // 21)))
    for i, key in enumerate(labels):
        x, y = (i % columns) * w, (i // columns) * h
        tint = None
        if key == "signage":
            text = sign.properties["text"]
            maps = signage.bake(
                text, 512, aspect=w / (h - bar), neon=sign.properties.get("neon", True)
            )
            label = "Marquee"
        elif key == "leaf_canopy":
            maps = canopy.bake(512, graph.seed if graph else 42)
            colors = Counter(
                p.color
                for p in scene.parts
                if resolve(p.material_id or p.material) == key
            )
            tint = colors.most_common(1)[0][0]
            label = "Leaf Canopy"
        elif key == "print_atlas":
            from .print_atlas import for_scene

            maps = for_scene(scene.parts, 512)
            label = "Interior details"
        elif key == "spray_atlas":
            maps = sprays.bake(512, graph.seed if graph else 42)
            label = "Leaf sprays"
        elif key == "tree_bark":
            maps = canopy.bark(512, graph.seed if graph else 42)
            tint = "896849"
            label = "Tree bark"
        else:
            maps = materials.bake(
                key,
                512,
                seed=graph.seed if graph else 42,
                weathering=weathering,
                wetness=wetness,
            )
            label = key.replace("_", " ").title()
        sample = _swatch(maps, tint).resize((w - 2, h - bar), Image.Resampling.LANCZOS)
        mask = (
            maps.color.getchannel("A").resize(sample.size)
            if key == "spray_atlas"
            else None
        )
        out.paste(sample, (x, y + bar), mask)
        draw.text((x + 10, y + bar / 2), label, anchor="lm", fill="#F5E9DC", font=font)
        draw.rectangle((x, y + 3, x + 2, y + bar - 3), fill="#FF9664")
    return out
