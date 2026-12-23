"""Common texture contract. All maps share an exact pixel grid."""

from dataclasses import dataclass

from PIL import Image


@dataclass(frozen=True)
class TextureSet:
    color: Image.Image
    normal: Image.Image
    orm: Image.Image
    emissive: Image.Image

    def __post_init__(self):
        if any(
            img.size != self.color.size or img.mode != "RGB"
            for img in (self.normal, self.orm, self.emissive)
        ):
            raise ValueError(
                "Normal, ORM and emissive maps must use the color map's pixel grid and RGB mode"
            )
        if self.color.mode not in ("RGB", "RGBA"):
            raise ValueError("Expected an RGB or RGBA color map")

    @property
    def roughness(self):
        return self.orm.getchannel("G")

    @property
    def metalness(self):
        return self.orm.getchannel("B")

    def maps(self):
        return {
            "Color": self.color,
            "Normal": self.normal,
            "ORM": self.orm,
            "Emissive": self.emissive,
            "Metalness": self.metalness,
            "Roughness": self.roughness,
        }


DEFAULTS = {
    "Concrete": "cast_concrete",
    "Metal": "champagne_aluminum",
    "Glass": "architectural_glass",
    "Wood": "hardwood_oak",
    "WoodPlanks": "hardwood_oak",
    "CorrodedMetal": "patina_copper",
    "Brick": "running_brick",
    "Pavement": "limestone_paver",
    "Asphalt": "asphalt_road",
    "Marble": "veined_marble",
    "Limestone": "ashlar_limestone",
    "Sandstone": "travertine",
    "CeramicTiles": "glazed_ceramic_tile",
    "Fabric": "woven_carpet",
}


def resolve(material_id):
    from .materials import CATALOG

    if (
        material_id in ("leaf_canopy", "spray_atlas", "tree_bark", "print_atlas")
        or material_id in CATALOG
    ):
        return material_id
    return DEFAULTS.get(material_id)
