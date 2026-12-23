"""Render plugin scenes to compact PNGs with the desktop shaders and no Qt app."""

from dataclasses import dataclass
from io import BytesIO
from math import ceil, isfinite, sqrt
from threading import Lock
from types import SimpleNamespace

import moderngl
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .geometry import frame_guide
from .moods import MOODS, resolve
from .renderer import Renderer
from .view import prepare, street_pitch

EXTERIOR = ("hero", "street", "front", "back", "left", "right")
ANGLES = {
    "front": (0, 0),
    "back": (180, 0),
    "left": (-90, 0),
    "right": (90, 0),
    "top": (0, 90),
}
MAX_BYTES = 280_000
# ModernGL tracks the current context globally. Keep a complete request on one
# thread, sharing the shaders, textures and uploaded instances across its views.
_RENDER_LOCK = Lock()


@dataclass(frozen=True)
class RenderResult:
    png: bytes
    views: list[str]
    width: int
    height: int
    mood: str
    moods: list[str]
    cuts: list[float]


def _camera(value):
    if isinstance(value, str) and value in (
        *ANGLES,
        "hero",
        "street",
        "sunset",
        "night",
    ):
        return value
    if (
        isinstance(value, (tuple, list))
        and len(value) == 3
        and all(type(v) in (float, int) and isfinite(v) for v in value)
    ):
        yaw, pitch, zoom = value
        if -90 <= pitch <= 90 and 0.25 <= zoom <= 6:
            return (yaw, pitch, zoom)
    raise ValueError("Expected a camera name or (yaw, pitch -90..90, zoom 0.25..6)")


def _views(views):
    if views == "exterior_sheet" or views == ["exterior_sheet"]:
        return list(EXTERIOR)
    if isinstance(views, str):
        return [_camera(views)]
    if not isinstance(views, (tuple, list)) or not 1 <= len(views) <= 6:
        raise ValueError("Select one to six cameras")
    if isinstance(views[0], (int, float)):
        return [_camera(views)]
    return [_camera(v) for v in views]


def _orient(view, camera, mood, aspect, lo, hi, hero_guide):
    view.mood = mood
    view.evening = mood != MOODS[0]
    view.night = mood == MOODS[2]
    view.guide = hero_guide
    if camera == "street":
        view.yaw, view.pitch, view.zoom = 17, street_pitch(view, aspect), 1.04
    else:
        if isinstance(camera, tuple):
            view.yaw, view.pitch, view.zoom = camera
        elif camera in ANGLES:
            view.yaw, view.pitch = ANGLES[camera]
            view.zoom = 1.0
        elif view.cut_y > 0:
            view.yaw, view.pitch, view.zoom = 25, 58, 1.0
        else:
            view.yaw, view.pitch = view.default
            view.zoom = view.home_zoom
        if (view.yaw, view.pitch) != view.default or view.cut_y > 0:
            if view.cut_y > 0:
                # Frame just the visible geometry, keeping world and shadow coordinates intact.
                mask = lo[:, 1] <= view.cut_y
                if mask.any():
                    lo, hi = lo[mask], hi[mask].copy()
                    hi[:, 1] = np.minimum(hi[:, 1], view.cut_y)
            view.guide = frame_guide(lo, hi, view.center, (view.yaw, view.pitch))


def _draw(
    scene,
    kind,
    cameras,
    moods,
    cuts,
    size,
    columns,
    rows,
    interior,
    wetness,
    weathering,
    focus_box=None,
):
    width, height = size
    w, h = width // columns, height // rows
    bar = min(28, h // 5) if len(cameras) > 1 or interior else 0
    sheet = Image.new("RGB", size, "#141a23")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=max(8, min(14, bar // 2, w // 22)))
    view = SimpleNamespace(
        grid=False, pan=np.zeros(2), wetness=wetness, weathering=weathering
    )
    lo, hi = prepare(view, scene, kind)
    if focus_box is not None:
        # Zoom straight onto a targeted room, wing, or QA problem spot instead of squinting at the whole block.
        fc, fs = focus_box
        pad = np.maximum(np.asarray(fs, dtype="f8") * 0.65, 4.0)
        fc_arr = np.asarray(fc, dtype="f8")
        lo = np.array([fc_arr - pad], dtype="f8")
        hi = np.array([fc_arr + pad], dtype="f8")
        view.center = fc_arr
        view.extent = pad * 2.0
        view.guide = frame_guide(lo, hi, view.center, view.default)
    hero_guide = view.guide
    floors = (
        [s for s in scene.graph.nodes() if hasattr(s, "slab")] if scene.graph else []
    )
    ctx = moderngl.create_context(standalone=True, require=330)
    try:
        renderer = Renderer(ctx)
        target = ctx.simple_framebuffer((w, h - bar), components=4)
        for i, camera in enumerate(cameras):
            view.cut_y = cuts[i]
            view.surroundings = view.cut_y <= 0
            focus = [s for s in floors if s.y <= view.cut_y < s.y + s.height]
            if focus:
                # Frame the sliced structures, excluding distant roads and street furniture.
                low = np.array(
                    [(s.bounds[0], s.y, s.bounds[1]) for s in focus], dtype=float
                )
                high = np.array(
                    [(s.bounds[2], view.cut_y, s.bounds[3]) for s in focus], dtype=float
                )
                view.center = (low.min(axis=0) + high.max(axis=0)) * 0.5
                view.extent = high.max(axis=0) - low.min(axis=0)
            else:
                low, high = lo, hi
            _orient(view, camera, moods[i], w / (h - bar), low, high, hero_guide)
            renderer.draw(view, target, w, h - bar, False)
            raw = target.read(components=3, alignment=1)
            tile = Image.frombytes("RGB", target.size, raw, "raw", "RGB", 0, -1)
            x, y = (i % columns) * w, (i // columns) * h
            sheet.paste(tile, (x, y + bar))
            if bar:
                name = "custom" if isinstance(camera, tuple) else camera
                name = "hero" if name in ("sunset", "night") else name
                title = f"LEVEL {i + 1:02}" if interior else name.upper()
                if interior and focus and not any(story.enterable for story in focus):
                    title += "    SHELL ONLY"
                height_note = f"    Y {view.cut_y:g}" if view.cut_y > 0 else ""
                label = f"{title}{height_note}    {moods[i].replace('_', ' ').title()}"
                if draw.textlength(label, font=font) > w - 16:
                    label = title + height_note
                draw.text(
                    (x + 10, y + bar / 2), label, font=font, fill="#f1f4f8", anchor="lm"
                )
                draw.rectangle((x, y + 4, x + 2, y + bar - 5), fill="#ff9664")
    finally:
        ctx.release()
    return sheet


def _encode(image):
    # Quantize without dithering so skies and flat surfaces compress cleanly.
    # Keep the requested dimensions even for especially busy, large sheets.
    method = Image.Quantize.FASTOCTREE
    for colors in (256, 128, 96, 64, 48, 32, 16, 8, 4, 2):
        indexed = image.quantize(colors, method=method, dither=Image.Dither.NONE)
        output = BytesIO()
        indexed.save(output, format="PNG", optimize=True)
        if output.tell() < MAX_BYTES:
            return output.getvalue()
    raise ValueError("Image exceeds the PNG budget. Use a smaller sheet.")


def render_views(
    scene,
    kind="apartment",
    views="exterior_sheet",
    *,
    lighting="day",
    mood=None,
    cut_y=0,
    show_collisions=False,
    show_qa=False,
    focus_node=None,
    wetness=None,
    weathering=None,
    width=None,
    height=None,
):
    """Render one camera or a labeled sheet. Width and height are final PNG dimensions."""
    if hasattr(scene, "to_scene"):
        scene = scene.to_scene()
    extra_parts = []
    if show_qa:
        from .ir import SceneGraph
        from .qa import audit_scene
        from .qa.overlay import qa_markers

        graph = scene.graph or SceneGraph.from_legacy_scene(scene)
        extra_parts = qa_markers(scene, audit_scene(graph))
    if show_collisions or extra_parts:
        from dataclasses import replace

        from .view import compose_preview_parts

        scene = replace(
            scene,
            parts=compose_preview_parts(
                scene, show_collisions=show_collisions, qa_parts=extra_parts
            ),
        )
    focus_box = None
    if focus_node:
        from .qa.overlay import _node_box

        focus_box = _node_box(scene, focus_node)
        if focus_box is None:
            raise ValueError(f"Could not locate focus_node {focus_node!r} in scene.")
    selected = resolve(mood, lighting)
    if type(cut_y) not in (float, int) or not isfinite(cut_y):
        raise ValueError("Cut height must be finite")
    for parameter in (wetness, weathering):
        if parameter is not None and not 0 <= parameter <= 1:
            raise ValueError("Wetness and weathering must be between zero and one")
    if views == "material_sheet" or views == ["material_sheet"]:
        from .textures.sheet import sheet

        w = width if width is not None else 1170
        h = height if height is not None else 740
        if not (128 <= w <= 2048 and 128 <= h <= 2048):
            raise ValueError("Invalid sheet dimensions")
        with _RENDER_LOCK:
            board = sheet(scene, (w, h), wetness=wetness, weathering=weathering)
        return RenderResult(
            _encode(board), ["material_sheet"], w, h, selected, [selected], [0]
        )
    interior = views == "interior_sheet" or views == ["interior_sheet"]
    if interior:
        levels = scene.floor_elevations or (0.0,)
        if len(levels) > 24:
            raise ValueError("Use single cutaways for scenes with over 24 levels")
        cameras = [(7 if scene.graph else 20, 70 if scene.graph else 67, 1.0)] * len(
            levels
        )
        cuts = [round(y + (cut_y if cut_y > 0 else 6.5), 4) for y in levels]
    else:
        cameras = _views(views)
        cuts = [max(0, cut_y)] * len(cameras)
    moods = [
        resolve(lighting=c) if c in ("sunset", "night") else selected for c in cameras
    ]
    if (
        (views == "exterior_sheet" or views == ["exterior_sheet"])
        and mood is None
        and lighting == "day"
    ):
        moods[0] = MOODS[1]
    columns = 3 if interior and len(cameras) == 3 else ceil(sqrt(len(cameras)))
    rows = (len(cameras) + columns - 1) // columns
    w = width if width is not None else (1260 if columns >= 3 else 960)
    h = (
        height
        if height is not None
        else (
            368
            if columns == 3 and rows == 1
            else max(840, rows * 256)
            if columns >= 3
            else 640
        )
    )
    if not all(type(v) is int and 128 <= v <= 2048 for v in (w, h)):
        raise ValueError("Width and height must be integers from 128 to 2048")
    with _RENDER_LOCK:
        image = _draw(
            scene,
            kind,
            cameras,
            moods,
            cuts,
            (w, h),
            columns,
            rows,
            interior,
            wetness,
            weathering,
            focus_box=focus_box,
        )
    labels = (
        [f"level_{i + 1}" for i in range(len(cameras))]
        if interior
        else [v if isinstance(v, str) else f"custom{v}" for v in cameras]
    )
    return RenderResult(_encode(image), labels, w, h, selected, moods, cuts)


def compare_views(
    before_scene,
    after_scene,
    *,
    before_kind="blueprint",
    after_kind="blueprint",
    before_label="BEFORE",
    after_label="AFTER",
    camera="hero",
    mood="vice_city_golden",
    cut_y=0,
    width=1200,
    height=520,
) -> RenderResult:
    """Render a side-by-side BEFORE | AFTER visual diff PNG so AI can judge edits with its own eyes."""
    half = width // 2
    left = render_views(
        before_scene,
        before_kind,
        camera,
        mood=mood,
        cut_y=cut_y,
        width=half,
        height=height - 28,
    )
    right = render_views(
        after_scene,
        after_kind,
        camera,
        mood=mood,
        cut_y=cut_y,
        width=width - half,
        height=height - 28,
    )
    board = Image.new("RGB", (width, height), "#141a23")
    draw = ImageDraw.Draw(board)
    font = ImageFont.load_default(size=13)
    with Image.open(BytesIO(left.png)) as img_a, Image.open(BytesIO(right.png)) as img_b:
        board.paste(img_a.convert("RGB"), (0, 28))
        board.paste(img_b.convert("RGB"), (half, 28))
    draw.rectangle((half - 1, 0, half + 1, height), fill="#ff8b52")
    draw.text((12, 14), before_label.upper(), font=font, fill="#cbd5e1", anchor="lm")
    draw.text((half + 12, 14), after_label.upper(), font=font, fill="#ff9a66", anchor="lm")
    return RenderResult(
        _encode(board),
        [before_label, after_label],
        width,
        height,
        left.mood,
        [left.mood, right.mood],
        [max(0, cut_y), max(0, cut_y)],
    )
