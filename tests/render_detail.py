"""Render unquantized eye-level geometry proofs with uv run python -m tests.render_detail."""

from argparse import ArgumentParser
from math import radians, tan
from types import SimpleNamespace
from unittest.mock import patch

import moderngl
import numpy as np
from PIL import Image

from forge import blueprint, core, renderer
from forge.view import prepare

# Each entry gives the lens position and aim in world studs, then vertical FOV.
CAMERAS = {
    "grand_meridian_hotel": {
        "counter": ((-1.7, 6.5, 13.4), (-8.2, 4, 6.1), 49),
        "edge": ((-2.5, 5.1, 9.3), (-6.2, 4.32, 7.2), 35),
        "lounge": ((-9.6, 5.6, 18.2), (-16.5, 3, 11.8), 44),
        "suite": ((-22.2, 23.1, -5.7), (-12.8, 21, -11.6), 46),
        "canopy": ((9, 6.3, 45), (0, 9.9, 25), 48),
        "vestibule": ((-3.2, 6.5, 33.5), (1.2, 6.35, 23), 57),
        "sconce": ((-2.6, 6, 29.2), (-6.1, 7, 24.3), 50),
        "planter": ((-5.7, 5.85, 31.64), (-8.7, 3.39, 26.28), 42),
        "palm": ((-84.8, 29, 50), (-58, 38.4, 30), 54),
        "indoor": ((-26.5, 5.92, 14), (-29.6, 4.10, 18.5), 57),
    },
    "civic_library": {
        "reading": ((-18.7, 6.1, -5.8), (-24.5, 3.2, -12.9), 50),
        "portico": ((-18.4, 6.4, 76), (-4, 20.3, 26), 51),
        "oak": ((-74, 10, 19), (-48, 12, 0), 51),
        "cypress": ((-38, 6.96, 55), (-31, 8, 38), 55),
    },
    "vice_downtown_block": {
        "bistro": ((-84.2, 5.9, 8.8), (-89, 3.2, 2.9), 52),
        "arcade": ((76.7, 6.3, 0.7), (81.6, 4.4, -12.8), 43),
    },
}


def _camera(view, aspect, eye, aim, fov):
    """Replace the orbit lens for one draw, retaining the scene's shadow volume."""
    eye = np.array(eye, dtype=float)
    back = eye - aim
    back /= np.linalg.norm(back)
    right = np.cross([0, 1, 0], back)
    right /= np.linalg.norm(right)
    rotation = np.array([right, np.cross(back, right), back])
    pose = np.eye(4)
    pose[:3, :3] = rotation
    pose[:3, 3] = -rotation @ eye
    near = 0.08
    slope = tan(radians(fov / 2)) * np.array([aspect, 1])
    projection = np.diag([1 / slope[0], 1 / slope[1], -1, 0])
    projection[2, 3], projection[3, 2] = -2 * near, -1
    radius = np.linalg.norm(view.extent) * 0.54
    return projection @ pose, rotation, eye, near, slope, radius, np.zeros(2)


def render(scene, cameras, prefix, size=(1920, 1080)):
    """Use the desktop shader path with no Qt window or project database."""
    view = SimpleNamespace(
        grid=False,
        surroundings=True,
        evening=False,
        yaw=0,
        pitch=0,
        zoom=1,
        pan=np.zeros(2),
    )
    prepare(view, scene, "blueprint")
    ctx = moderngl.create_context(standalone=True, require=330)
    try:
        engine = renderer.Renderer(ctx)
        target = ctx.simple_framebuffer(size, components=4)
        directory = core.ROOT / "artifacts" / "renders"
        directory.mkdir(parents=True, exist_ok=True)
        for name, camera in cameras.items():
            lens = _camera(view, size[0] / size[1], *camera)
            with patch.object(renderer, "frame", return_value=lens):
                engine.draw(view, target, *size, False)
            pixels = target.read(components=3, alignment=1)
            image = Image.frombytes("RGB", size, pixels, "raw", "RGB", 0, -1)
            path = directory / f"detail-{prefix}-{name}.png"
            image.save(path, compress_level=3)
            print(path, flush=True)
    finally:
        ctx.release()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--label", choices=("before", "after"), default="after")
    parser.add_argument(
        "--view",
        action="append",
        choices=[name for shots in CAMERAS.values() for name in shots],
        help="Render only this view. Repeat for multiple views.",
    )
    args = parser.parse_args()
    for slug, cameras in CAMERAS.items():
        if args.view:
            cameras = {
                name: lens for name, lens in cameras.items() if name in args.view
            }
            if not cameras:
                continue
        document = blueprint.read_file(core.ROOT / "examples" / f"{slug}.forge.json")
        render(blueprint.generator.generate(document), cameras, args.label)
