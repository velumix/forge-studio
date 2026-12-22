"""Run with uv run python -m tests.benchmark_v2. Never opens the user's project DB."""

import asyncio
import base64
import json
from collections import Counter
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import ImageContent
from PIL import Image

from forge import blueprint, core, server
from forge.qa import audit_scene

SHOWCASES = ("grand_meridian_hotel", "civic_library", "vice_downtown_block")


async def run(slug, destination):
    doc = blueprint.read_file(core.ROOT / "examples" / f"{slug}.forge.json")
    renders = destination / "renders"
    with (
        TemporaryDirectory() as temp,
        patch.object(core, "DB", Path(temp) / "projects.db"),
        patch.object(server, "notify_desktop"),
        patch.object(server, "RENDER_DIR", renders),
        patch.object(server, "EXPORT_DIR", destination / "exports"),
    ):
        async with create_connected_server_and_client_session(server.app) as client:

            async def call(tool, **args):
                result = await client.call_tool(tool, args)
                if result.isError:
                    raise ValueError(result.content[0].text)
                return result.structuredContent or result.content

            created = await call("forge_create_blueprint", blueprint=doc, focus=False)
            name = created["name"]
            start = perf_counter()
            audit = await call("forge_audit_scene", project=name)
            elapsed = round((perf_counter() - start) * 1000)
            if audit["errors"]:
                raise ValueError(audit["errors"][:5])
            start = perf_counter()
            report = await call("forge_compile_and_export", project=name)
            duration = round(perf_counter() - start, 2)
            sheets = {}
            for view in ("exterior", "interior", "material"):
                summary, png = await call(
                    "forge_render_views", project=name, views=view + "_sheet"
                )
                assert isinstance(png, ImageContent) and png.mimeType == "image/png"
                data = base64.b64decode(png.data, validate=True)
                meta = json.loads(summary.text)
                assert Path(meta["path"]).read_bytes() == data
                with Image.open(BytesIO(data)) as im:
                    assert im.format == "PNG" and im.size == (
                        meta["width"],
                        meta["height"],
                    )
                    assert (
                        im.convert("L").getextrema()[1]
                        - im.convert("L").getextrema()[0]
                        > 40
                    )
                    assert len(data) < 300_000
                (renders / f"{slug}-{view}.png").write_bytes(data)
                sheets[view] = len(data)
            post = audit_scene(blueprint.generator.generate(doc).graph, report)
            summary = {
                "project": name,
                "parts": created["parts"],
                "audit_ms_including_generation_and_mcp": elapsed,
                "compile_seconds": duration,
                "warnings": dict(Counter(w["code"] for w in post["warnings"])),
                "errors": post["errors"],
                "metrics": post["metrics"],
                "sheets_bytes": sheets,
                **{
                    k: report[k]
                    for k in (
                        "unique_meshes",
                        "mesh_nodes",
                        "max_file_bytes",
                        "watertight_chunks",
                        "pbr_material_sets",
                        "collision_primitives",
                        "manifest",
                    )
                },
            }
            return summary, report


async def main():
    destination = core.ROOT / "artifacts"
    summaries = []
    for slug in SHOWCASES:
        summary, _ = await run(slug, destination)
        print(json.dumps(summary), flush=True)
        summaries.append(summary)
    (destination / "exports" / "benchmark.json").write_text(
        json.dumps(summaries, indent=2), encoding="utf8"
    )
    if any(s["errors"] for s in summaries):
        raise SystemExit("Post-export audit failed")


if __name__ == "__main__":
    asyncio.run(main())
