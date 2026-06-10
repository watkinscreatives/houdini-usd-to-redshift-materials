# USD to Redshift Materials (Houdini)

Render USD assets with the **Redshift ROP in Houdini's OBJ context — no Solaris required.**

USD assets typically ship with `UsdPreviewSurface` materials, which Redshift
does not translate. When you unpack USD geometry into SOPs, the material
*bindings* survive as a `usdmaterialpath` primitive attribute, but they point
at USD prim paths that Redshift ignores — so everything renders default gray.

This script closes that gap automatically:

1. **Scans** your unpacked USD geometry for unique `usdmaterialpath` values.
2. **Builds** one RS Material Builder per material in `/mat`, with basecolor,
   roughness, metallic, and normal textures found on disk and wired into an
   RS Standard Material (normal maps via a tangent-space Bump Map; data
   textures set to Raw colorspace).
3. **Assigns** them by inserting an attribute wrangle that remaps
   `usdmaterialpath` → `shop_materialpath`, rewiring your existing
   connections and display/render flags in place.

Written for [KitBash3D](https://kitbash3d.com/) kits, but works with any
asset whose textures follow a `<MaterialName>_<channel>.<ext>` naming
convention.

## Requirements

- Houdini (tested with unpacked USD geometry from File / USD Import / USD Unpack SOPs)
- Redshift for Houdini
- Textures on disk, named like `MyMaterial_basecolor.png`,
  `MyMaterial_roughness.png`, `MyMaterial_metallic.png`, `MyMaterial_normal.png`

## Usage

1. In Houdini, **select** the SOP node(s) carrying the `usdmaterialpath`
   primitive attribute. The easiest choice is a single merge node downstream
   of all your unpacked USD geometry — one run handles everything, and
   duplicate materials across multiple USD files collapse to a single
   Redshift material.

2. Open **Windows → Python Source Editor**, paste the script, and click
   **Apply**.

   > ⚠️ Do **not** paste into the line-by-line *Python Shell* — it cannot
   > handle multi-line pasted blocks and will spray `IndentationError`s.

3. When prompted, **pick your texture folder** (it is searched recursively).
   To skip the prompt — e.g. for a studio pipeline or repeated runs — set
   `TEXDIR` at the top of the script instead:

   ```python
   TEXDIR = r"D:\path\to\your\textures"
   ```

4. Read the console report. Each material prints either
   `-> all textures found` or a list of channels it could not locate.

5. Test render with your Redshift ROP. Done.

You can also install it as a one-click shelf tool: right-click a shelf →
**New Tool** → *Scripts* tab → paste the code.

## Safe to re-run

The script is idempotent:

- Materials that already exist in `/mat` are skipped.
- The assignment wrangle is not duplicated if one already exists.

So after adding new USD assets to your scene, just run it again — only the
new materials get created.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `Found 0 unique materials` | Selected node lacks the `usdmaterialpath` attribute. Check the geometry spreadsheet; make sure the attribute survives your unpack settings. |
| Materials exist but render gray | Something downstream is overwriting `shop_materialpath` — a leftover **Material SOP** after the wrangle is the classic culprit. The last node to touch `shop_materialpath` wins, so the wrangle must be the final word before the render flag. |
| Surfaces look plasticky / too uniform | Roughness or metallic textures are being color-managed. Check that their TextureSampler colorspace is `Raw` (the parm name varies across Redshift versions, so the script may not have been able to set it automatically). |
| Shading looks faceted or warped | Normal map issue — confirm the Bump Map node is set to **Tangent-Space Normal**. |
| Glass renders opaque | Expected. Open the glass material's builder and add refraction by hand (weight ~1.0, IOR 1.5). |

## Limitations

- Emissive, height/displacement, and opacity maps are detected by no channel
  and must be wired manually if you need them.
- Texture matching relies on filename suffixes (configurable in `SUFFIXES`
  at the top of the script).
- Geometry must be unpacked polygons; packed USD prims are not handled.

## License

MIT — see [LICENSE](LICENSE).
