"""Furniture details stay on the counter and out of the collision overlay."""

import numpy as np
import pytest
import trimesh

from forge.arch.furnishings import dress
from forge.compiler.csg import combine
from forge.ir import Room


def _kit(preset="cafe_table", *, program="cafe", detailed=True, origin=0, yaw=0):
    room = Room("room", (-20, -20, 20, 20), program)
    room.metadata.update(interior_fitout=detailed)
    dress(room, preset, origin, 3, -5, yaw)
    return room.elements


def _levels(item):
    return np.ptp(combine([item], union=False).vertices[:, 1])


@pytest.mark.parametrize("yaw", [0, 34, 90, 180, 270])
def test_ear_joins_the_cup_and_the_coffee_sits_below_a_hollow_lip(yaw):
    items = {v.name: v for v in _kit(yaw=yaw)}
    cup, ear = items["Demitasse"], items["Cup handle"]
    joined = combine([cup, ear], union=True)
    body = trimesh.Trimesh(joined.vertices, joined.faces, process=False)
    # The two joins of the ear produce one closed solid with a through-hole.
    assert body.is_volume and body.euler_number == 0
    vertices = combine([cup], union=False).vertices
    rim = vertices[np.isclose(vertices[:, 1], vertices[:, 1].max())]
    radii = np.linalg.norm((rim - cup.position)[:, ::2], axis=1)
    assert radii.min() > 0.2 and np.ptp(radii) > 0.025
    coffee = combine([items["Coffee"]], union=False).vertices
    assert 0.04 < rim[:, 1].max() - coffee[:, 1].max() < 0.09
    assert vertices[:, 1].min() == pytest.approx(6 + 0.044)
    for name in ("Menu", "Saucer", "Folded napkin"):
        mesh = combine([items[name]], union=False)
        assert mesh.vertices[:, 1].min() == pytest.approx(6)


def test_different_tables_vary_reproducibly_and_keep_the_same_proxies():
    tables = [_kit(origin=x) for x in range(5)]
    assert (
        len({next(v.color for v in table if v.name == "Menu") for table in tables}) > 1
    )
    assert tables[0] == _kit()
    assert all(v.role == "furniture" and v.instance_key for v in tables[0])
    plain = _kit(detailed=False)
    before, after = (
        {(v.name, v.position, v.size) for v in kit if v.collide}
        for kit in (plain, tables[0])
    )
    assert before == after and len(after) == 3
    assert not any(v.triangles for v in plain)
    names = {v.name for v in _kit(program="reading_room")}
    assert not {"Cup handle", "Saucer", "Menu", "Folded napkin"} & names
    assert {"Chair back", "Chair seat rail", "Pedestal"} <= names


def test_folio_sits_on_the_stone_and_mail_stays_inside_the_cubbies():
    kit = _kit("concierge")
    folio = next(v for v in kit if v.name == "Check-in folio")
    counter = next(v for v in kit if v.name == "Countertop")
    assert folio.position[1] - _levels(folio) / 2 == pytest.approx(
        counter.position[1] + _levels(counter) / 2
    )
    shelves = [v for v in kit if v.name == "Mail shelf"]
    mail = [v for v in kit if v.name == "Guest mail"]
    assert 0 < len(mail) < len(shelves)
    for letter in mail:
        assert any(
            abs(shelf.position[0] - letter.position[0]) < 0.03
            and abs(
                shelf.position[1]
                + shelf.size[1] / 2
                - letter.position[1]
                + letter.size[1] / 2
            )
            < 0.01
            for shelf in shelves
        )
