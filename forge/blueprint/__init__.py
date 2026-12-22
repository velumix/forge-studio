"""Project adapter for the Blueprint v2 authoring format."""

import json
from pathlib import Path

MAX_DOCUMENT = 2_000_000


def parse(source):
    """Accept a mapping or a single JSON/YAML document without object tags or aliases."""
    from .schema import Blueprint

    if isinstance(source, str):
        if len(source) > MAX_DOCUMENT:
            raise ValueError("Blueprint exceeds the 2 MB document limit")
        try:
            source = json.loads(source)
        except json.JSONDecodeError:
            import yaml

            if any(isinstance(t, yaml.tokens.AliasToken) for t in yaml.scan(source)):
                raise ValueError("YAML aliases are not supported")
            source = yaml.safe_load(source)
    if (
        not isinstance(source, dict)
        or len(json.dumps(source, allow_nan=False)) > MAX_DOCUMENT
    ):
        raise ValueError("Expected a single blueprint object under 2 MB")
    return Blueprint.model_validate(source).model_dump(
        mode="json", by_alias=True, exclude_unset=True
    )


def read_file(path):
    path = Path(path)
    if path.stat().st_size > MAX_DOCUMENT:
        raise ValueError("File exceeds the 2 MB document limit")
    return parse(path.read_text(encoding="utf-8-sig"))


def write_file(path, data):
    path = Path(path)
    if not path.name.lower().endswith(".forge.json"):
        path = path.with_name(path.name + ".forge.json")
    path.write_text(
        json.dumps(parse(data), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return path


class BlueprintGenerator:
    title = "Blueprint"
    icon = "blueprint"
    validated = staticmethod(parse)

    @staticmethod
    def defaults():
        return {
            "schema_version": "2.0",
            "name": "New building",
            "style": "art_deco",
            "buildings": [
                {
                    "id": "building",
                    "wings": [
                        {
                            "id": "main",
                            "footprint": {"shape": "rect", "width": 60, "depth": 44},
                            "stories": [
                                {"id": "ground", "height": 16, "enterable": True}
                            ],
                        }
                    ],
                }
            ],
        }

    @staticmethod
    def generate(settings):
        from .compiler import compile_blueprint

        return compile_blueprint(settings).to_scene()


generator = BlueprintGenerator()
