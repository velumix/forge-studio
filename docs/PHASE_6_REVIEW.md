# Forge Studio 2.0 release review

## Local benchmark

Run `uv run python -m tests.benchmark_v2` from the checkout. It creates temporary projects through a local MCP client, checks each saved blueprint, compiles the GLB and Luau files, generates three labeled PNG sheets, and audits again using the export manifest. It disables desktop notifications for these temporary projects. The summary is in `artifacts/exports/benchmark.json` and the sheets are in `artifacts/renders/`.

| Showcase | Reachable rooms | Preview parts | Mesh nodes | Estimated draws | Max triangles per mesh | GLB in MB | Estimated textures in MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Grand Meridian Hotel](gallery/grand_meridian_hotel.png) | 18/18 | 6,607 | 27 | 27 | 16,792 | 17.84 | 18.00 |
| [Civic Library](gallery/civic_library.png) | 8/8 | 3,220 | 25 | 25 | 12,716 | 16.72 | 21.33 |
| [Vice Downtown Block](gallery/vice_downtown_block.png) | 4/4 | 6,813 | 110 | 41 | 17,928 | 17.85 | 22.67 |

Each showcase had zero errors and zero warnings in the release audit. For stairs the checker uses the [AI extension specification](AI_EXTENSION_SPEC.md) minimum tread of 1.1 studs and warns below the roadmap recommendation of 1.2 studs. The compiler verified closed oriented source solids in all 93 mesh definitions, with one material per definition. The binary checks cover matching reverse edges, triangle area, indices, UVs, normals and tangents. Independent solids may touch along edges. Welding all coincident positions across different solids can create non-manifold joins.

A local run after project creation took 129, 89 and 139 ms respectively for the MCP audit, and 6.25, 4.53 and 11.56 seconds for compilation with a warm material cache. The MCP server retains the last blueprint preview by document content. A cold request also pays the cost of generation. The texture estimates assume four compressed 8 bpp maps with mips. The loose source maps retain their own resolutions.

## Visual findings

- Reviewed all nine exterior, interior and material sheets. The largest was 267,418 bytes. The PNG budget can produce visible sky gradients with discrete color bands. The full-color gallery renders above use the same renderer.
- The hotel has a stepped crown, a vertical sign, projecting horizontal bands, a terrazzo floor and two connected wings. The design draws on the Miami Design Preservation League's [Art Deco overview](https://mdpl.org/miami-design-styles/what-is-art-deco/) and [Colony Hotel survey](https://mdpl.org/building/colony-hotel/). The cutaway shows the stair connecting all four floors. Adjustments to coping, trim, jambs and service alleys cleared overlapping-face warnings. Fourteen fill lights remain.
- The library cutaway shows the central stair and furnished reading rooms on both levels. The district has four occupied ground floors. Its upper floors are labeled **SHELL ONLY**. The night view shows lit windows and signs. The exported district keeps the main facade and the shared window atlas at 1024 pixels, and five signs at 512 pixels.
- Nine Windows IPC trials with Hotel Azura, Ocean Drive and Cedar Heights took 4.87–7.73 ms from the saved edit to viewport preparation and 17.50–38.63 ms to frame swap. Earlier runs included swaps above 50 ms. Frame time depends on the driver and desktop load. A separate 1024-pixel material bake measured about 2–3 ms on the GPU and 10–20 ms including CPU readback, above the 3–8 ms target for the full path.

## Public documentation and independent review

The project review compared the artifacts against [Roblox mesh specifications](https://create.roblox.com/docs/art/modeling/specifications) and the [Assets API guide](https://create.roblox.com/docs/cloud/guides/usage-assets). Forge aims for at most 18,000 triangles and 1,024 studs per mesh and 18 MB per GLB, leaving room below the documented 20,000-triangle and 20 MB upload limits.

Antigravity independently searched public Creator Hub documentation. Its recommendations were checked against the primary sources and applied to the workflow.

- **Instancing.** The [performance guide](https://create.roblox.com/docs/performance-optimization/improve) explains how differing mesh or texture IDs prevent batching. The overlay warns about repeated kits imported with different mesh IDs. Check the actual texture bindings and Render Stats too. The 41 draws assume one pass per distinct mesh.
- **Materials.** Check the OpenGL tangent-space normals, tint mask, roughness, metalness and emissive appearance in Studio against [Roblox PBR guidance](https://create.roblox.com/docs/art/modeling/surface-appearance). Preview lighting and texture downsampling can change the appearance.
- **Streaming.** The overlay requests SLIM for the exterior. [SLIM](https://create.roblox.com/docs/workspace/streaming/slim) depends on cloud transcoding, a saved online place and Team Create. Verify streamed interiors and collision alignment in an authorized test place.

The local tests use OpenGL, the actual MCP protocol, local Luau execution with test objects and simulated cloud responses. No Studio place was modified or published. Actual R15 movement, imported shading, device memory, FPS, streaming and cloud delivery still require an in-engine check. A room graph proves structural connectivity only. An elevator shaft needs a separate moving platform or controller for gameplay.
