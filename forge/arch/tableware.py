"""Stoneware and place settings in the local frame of a café table."""

from dataclasses import replace
from functools import lru_cache
from math import cos, sin, tau
from random import Random

from ..solids import _volume, sweep

CHINA = "F5EFE3"
GOLD = "D6AE69"


@lru_cache(maxsize=2)
def _porcelain(detailed):
    """Turn through the lip and back down the inside of each hollow vessel."""
    from manifold3d import CrossSection

    def turn(name, section):
        segments = 24 if detailed else 12
        mesh = CrossSection([section]).revolve(segments).rotate((-90, 0, 0)).to_mesh64()
        return _volume(
            name,
            mesh.vert_properties[mesh.tri_verts, :3],
            CHINA,
            "SmoothPlastic",
            "Revolved",
            material_id="porcelain" if detailed else "SmoothPlastic",
            role="furniture",
            instance_key=name,
        )

    saucer = turn(
        "Saucer",
        (
            (0, 0),
            (0.212, 0),
            (0.44, 0.071),
            (0.434, 0.097),
            (0.19, 0.044),
            (0, 0.044),
        ),
    )
    # The narrow foot rests on the saucer well. Spend two extra profile
    # rings on the foot and rolled lip where the player sits at the table.
    section = (
        (0, 0.044),
        (0.131, 0.044),
        (0.134, 0.074),
        (0.19, 0.102),
        (0.23, 0.184),
        (0.268, 0.406),
        (0.262, 0.42),
        (0.235, 0.42),
        (0.22, 0.285),
        (0.165, 0.129),
        (0, 0.129),
    )
    if not detailed:
        section = tuple(p for i, p in enumerate(section) if i not in (2, 5))
    cup = turn("Demitasse", section)
    # Lay out the ear flat before standing it up in the cup's vertical plane.
    sides = 10 if detailed else 6
    arc = (
        (0.244, 0.343),
        (0.315, 0.368),
        (0.373, 0.354),
        (0.408, 0.307),
        (0.403, 0.248),
        (0.364, 0.194),
        (0.302, 0.159),
        (0.198, 0.148),
    )
    handle = sweep(
        "Cup handle",
        [
            (0.025 * cos(i * tau / sides), 0.027 * sin(i * tau / sides))
            for i in range(sides)
        ],
        [(x, 0, -y) for i, (x, y) in enumerate(arc) if detailed or i not in (2, 6)],
        CHINA,
        "SmoothPlastic",
        material_id=cup.material_id,
        role="furniture",
        instance_key="Cup handle",
    )
    return saucer, cup, handle


def espresso(k):
    indoor = k.role == "furniture"
    finish = {} if indoor else {"role": k.role, "merge_group": "Exterior"}
    saucer, cup, handle = _porcelain(indoor)
    for item in (saucer, cup):
        k.node.add(
            replace(
                item, position=k.point(*item.position), rotation=(0, k.yaw, 0), **finish
            )
        )
    x, depth, z = handle.position
    k.node.add(
        replace(
            handle, position=k.point(x, -z, depth), rotation=(90, 0, -k.yaw), **finish
        )
    )
    # The compiled cylinder has twelve sides. Sink its perimeter into the
    # inner wall so the liquid meets the rim even between radial samples.
    k.round(
        "Coffee",
        0,
        0.333,
        0,
        0.476,
        0.049,
        "68321B",
        "Plastic" if indoor else "SmoothPlastic",
    )


def _menu(k, edition):
    tint = "FFFFFF" if edition % 2 else "FFF3DB"
    cover = k.box(
        "Menu",
        0,
        0.025,
        0,
        0.78,
        0.05,
        1.08,
        tint,
        "Plastic",
        material_id="print_atlas",
    )
    cover.print_cell = 16 + edition // 2


@lru_cache(maxsize=1)
def _flatware():
    from .botany import _loft

    # Fold the hem back over the lower ply. The return is visible from the
    # short ends, and the top surface supports the spoon at y=0.05.
    napkin = sweep(
        "Folded napkin",
        [
            (-0.23, 0),
            (0.224, 0),
            (0.24, 0.016),
            (0.24, 0.034),
            (0.224, 0.05),
            (-0.144, 0.05),
            (-0.151, 0.028),
            (-0.23, 0.028),
            (-0.24, 0.014),
        ],
        [(-0.5, 0, 0), (0.5, 0, 0)],
        "F6EAD7",
        "Plastic",
        role="furniture",
        instance_key="Folded napkin",
    )
    # Across the spoon, lift the edges of each section above its center
    # line. The profile reverses from a crowned stem to a concave bowl.
    rings = []
    for x, y, width, rise in (
        (-0.39, 0.061, 0.034, -0.002),
        (-0.326, 0.061, 0.038, -0.002),
        (0.117, 0.091, 0.016, -0.003),
        (0.191, 0.073, 0.058, 0.018),
        (0.263, 0.058, 0.087, 0.033),
        (0.344, 0.067, 0.079, 0.026),
        (0.39, 0.084, 0.047, 0.012),
    ):
        rings.append(
            [
                (x, y, 0),
                (x, y + rise, -width),
                (x, y + rise - 0.008, -width),
                (x, y - 0.008, 0),
                (x, y + rise - 0.008, width),
                (x, y + rise, width),
            ]
        )
    spoon = _volume(
        "Teaspoon",
        list(_loft((-0.413, 0.055, 0), rings, (0.41, 0.094, 0))),
        GOLD,
        "Metal",
        "SweptProfile",
        role="furniture",
        instance_key="Teaspoon",
    )
    return napkin, spoon


def place_setting(k):
    """A rotated cover and a folded napkin with a teaspoon beside the cup."""
    rng = Random(f"{k.x:.2f}:{k.y:.2f}:{k.z:.2f}")
    if rng.choice((False, True)):
        k = k.at(0, 0, 0, 180)
    cover = rng.randrange(4)
    _menu(k.at(0.64, 0, rng.uniform(-0.18, 0.27), rng.uniform(-18, 18)), cover)
    espresso(k.at(-0.68, 0, rng.uniform(0.17, 0.4), rng.uniform(-44, 36)))
    napkin = k.at(-0.66, 0, -0.69, rng.uniform(-9, 9))
    for item in _flatware():
        napkin.node.add(
            replace(
                item, position=napkin.point(*item.position), rotation=(0, napkin.yaw, 0)
            )
        )
