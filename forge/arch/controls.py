"""Coin-operated cabinet fittings, in the local frame of the deck and door."""

from ..bevel import Bevel


def control_panel(k, accent):
    # The fascia wraps the sloping, inset metal panel. Its underside stays
    # flat against the base while the control surface falls towards the player.
    k.box(
        "Control deck",
        0,
        0.10,
        0,
        3.10,
        0.20,
        0.94,
        accent,
        "Plastic",
        bevel=Bevel(0.16, "y", rim=0.044, segments=2),
    )
    plate = k.box(
        "Control panel",
        0,
        0.25,
        0.06,
        2.58,
        0.10,
        0.68,
        "374359",
        "Plastic",
        bevel=Bevel(0.078, "y", segments=1),
    )
    slope = 0.06 if plate.triangles else 0
    if slope:
        plate.triangles = tuple(
            (x, y - (y + 0.5) * (z + 0.5) * slope / plate.size[1], z)
            for x, y, z in plate.triangles
        )

    def surface(z):
        return 0.30 - slope * (z + 0.28) / plate.size[2]

    _switches(k, surface, bool(slope))


def upright_controls(k, deck, accent):
    """Fit the metal switch plate between the two side cheeks."""
    deck.face(
        "Control panel",
        0,
        0,
        2.688,
        deck.height,
        0.08,
        "2D3643",
        bevel=Bevel(0.055, "z", rim=0.018, segments=1),
    )
    deck.face("Deck pinstripe", -0.49, 0.08, 2.55, 0.026, 0.005, accent)
    k.box("Deck nosing", 0, 3.14, 1.53, 2.68, 0.12, 0.04, "71777C", "Metal")
    # Assemble on a flat local datum, then mount the whole set normal to the
    # panel. The control shafts and collars follow the same inclination.
    first = len(k.node.elements)
    bank = type(k)(k.node, 0, 0, 0.094, role=k.role)
    _switches(bank, lambda _: 0, True, upright=True)
    for x in (-0.19, 0.055):
        bank.round(
            "Start button",
            x,
            0.03,
            -0.26,
            0.145,
            0.06,
            "F6DA99",
            "Plastic",
        )
    for part in k.node.elements[first:]:
        deck.seat(part, 0.08)


def _switches(k, surface, detailed, upright=False):
    # Keep the stick clear of the lower centre of the display. A flat rubber
    # dust washer seats the polished shaft and the cap sits over its end.
    x, z = -0.81, 0.045
    y = surface(z)
    washer = 0.03 if upright else 0.048
    k.round(
        "Dust washer", x, y + 0.03 - washer / 2, z, 0.39, washer, "101723", "Plastic"
    )
    k.round("Joystick", x, y + 0.115, z, 0.079, 0.17, "C7CED0")
    if detailed:
        k.node.revolve(
            "Stick grip",
            k.point(x, y + (0.20 if upright else 0.19), z),
            ((0.054, 0), (0.115, 0.049), (0.137, 0.125), (0.115, 0.201), (0.054, 0.25)),
            "E84136",
            "Plastic",
            segments=12,
            role=k.role,
            instance_key="Stick grip",
        )
    else:
        k.box(
            "Stick grip",
            x,
            y + 0.315,
            z,
            0.27,
            0.27,
            0.27,
            "E84136",
            "Plastic",
            shape="Ball",
        )

    # Three fingers fall in a shallow arc, with the centre switch further away.
    for x, z, color in (
        (0.17, 0.12, "FA5249"),
        (0.49, 0.031, "FFD562"),
        (0.81, 0.07, "4DE4CE"),
    ):
        y = surface(z)
        base = 0.0185 if upright else 0.012
        k.round(
            "Button well", x, y + base, z, 0.25, 2 * (0.037 - base), "0D1422", "Plastic"
        )
        if detailed:
            k.node.revolve(
                "Player button",
                k.point(x, y + 0.037, z),
                ((0.094, 0), (0.078, 0.041)),
                color,
                "Plastic",
                segments=12,
                role=k.role,
                instance_key="Player button",
            )
        else:
            k.round("Player button", x, y + 0.058, z, 0.18, 0.042, color, "Plastic")


def coin_door(k, *, twin=False):
    """Stamped metal surround with an illuminated reject switch and catch tray."""
    width = 1.36 if twin else 0.89
    k.box(
        "Coin door",
        0,
        0,
        0.031,
        width,
        1.12,
        0.062,
        "85919D",
        "Metal",
        bevel=Bevel(0.064, "z", segments=1),
    )
    k.box(
        "Coin door inset",
        0,
        0,
        0.076,
        width - 0.10,
        1.02,
        0.028,
        "30353D" if twin else "38404D",
        "Plastic",
    )
    for x in (-0.315, 0.315) if twin else (-0.11,):
        if twin:
            k.box(
                "Escutcheon", x, 0.255, 0.108, 0.395, 0.404, 0.036, "0C1017", "Plastic"
            )
        mount = 0.126 if twin else 0.09
        k.box(
            "Reject switch",
            x,
            0.255,
            mount + 0.036,
            0.28,
            0.31,
            0.072,
            "FB412B",
            "Neon",
            bevel=Bevel(0.036, "z", segments=1),
        )
        k.box(
            "Coin slot",
            x,
            0.255,
            mount + 0.076,
            0.044,
            0.205,
            0.008,
            "0B0D12",
            "Plastic",
        )
    lock = 0 if twin else 0.198
    k.box(
        "Lock plate",
        lock,
        0.255,
        0.104,
        0.028,
        0.176,
        0.176,
        "B7BCBF",
        "Metal",
        shape="Cylinder",
        rotation=(0, 90, 0),
    )
    k.box("Keyway", lock, 0.255, 0.123, 0.03, 0.095, 0.01, "10131B", "Plastic")
    for x in (-0.315, 0.315) if twin else (0,):
        k.box("Coin return", x, -0.224, 0.101, 0.46, 0.316, 0.022, "0B0D12", "Plastic")
        k.box("Return hood", x, -0.041, 0.155, 0.514, 0.05, 0.13, "8B919D", "Metal")
        k.box("Catch tray", x, -0.422, 0.175, 0.514, 0.08, 0.17, "8993A2", "Metal")
        if twin:
            for cheek in (-0.24, 0.24):
                k.box(
                    "Chute edge",
                    x + cheek,
                    -0.224,
                    0.155,
                    0.034,
                    0.316,
                    0.086,
                    "414950",
                    "Metal",
                )
