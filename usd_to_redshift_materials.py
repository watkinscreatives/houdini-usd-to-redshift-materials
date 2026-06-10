"""
USD -> Redshift Material Auto-Builder for Houdini
==================================================

Builds Redshift materials (with textures auto-connected) for unpacked USD
geometry, and inserts a wrangle that assigns them via shop_materialpath.
Originally written for KitBash3D kits, but works with any asset whose
textures follow a  <MaterialName>_<channel>.<ext>  naming convention
(basecolor / roughness / metallic / normal).

USAGE
-----
1. (Optional) Set TEXDIR below to your texture folder. If left empty, the
   script opens a folder picker when run -- no code editing required.
2. In Houdini, SELECT the SOP node(s) carrying the `usdmaterialpath`
   primitive attribute -- your unpacked USD file node(s), or a merge
   downstream of all of them (recommended: just select the merge).
3. Paste this whole file into  Windows > Python Source Editor  and click
   Apply. (Do NOT paste into the line-by-line Python Shell -- it will
   choke on the indentation.)
   Alternatively, save as a shelf tool: right-click a shelf > New Tool >
   Scripts tab > paste this code.

WHAT IT DOES
------------
- Collects unique material names from `usdmaterialpath` on the selection
  (duplicates across USD files collapse to a single material).
- For each name, creates an RS Material Builder in /mat containing a
  Standard Material with basecolor, roughness, metallic, and normal
  (via tangent-space Bump Map) textures connected. Roughness/metallic/
  normal are set to Raw colorspace where supported.
- Inserts an attribwrangle after each selected node that maps
  usdmaterialpath -> /mat/<name> on shop_materialpath, rewiring existing
  downstream connections and display/render flags.
- Prints a per-material report listing any textures it couldn't find.

SAFE TO RE-RUN: existing materials and wrangles are skipped, so you can
run it again after adding new assets and only the new stuff is created.

MANUAL FOLLOW-UPS
-----------------
- Glass materials import opaque: add refraction (weight ~1.0, IOR 1.5)
  inside the builder by hand.
- Emissive / height / opacity maps are not auto-connected; wire them up
  in the builder if needed.
"""

import glob
import os

# ---------------------------------------------------------------------------
# OPTIONAL: hardcode your texture folder here (searched recursively), e.g.
#   TEXDIR = r"D:\assets\MyKit\Textures\png4k"
# Leave empty ("") and the script will open a folder picker when run.
# ---------------------------------------------------------------------------
TEXDIR = ""

# Filename suffixes to try for each channel, in priority order.
SUFFIXES = {
    "basecolor": ["basecolor", "BaseColor", "albedo", "Albedo", "diffuse", "Diffuse"],
    "roughness": ["roughness", "Roughness", "rough", "Rough"],
    "metallic":  ["metallic", "Metallic", "metalness", "Metalness"],
    "normal":    ["normal", "Normal", "nrm", "NRM"],
}

VALID_EXT = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".exr")

WRANGLE_SNIPPET = (
    'if (s@usdmaterialpath != "")\n'
    '    s@shop_materialpath = "/mat/" + split(s@usdmaterialpath, "/")[-1];'
)


def find_tex(matname, suffixes):
    """Return the first texture file matching <matname>*<suffix>.<ext>."""
    for s in suffixes:
        pattern = os.path.join(TEXDIR, "**", matname + "*" + s + ".*")
        hits = [h for h in glob.glob(pattern, recursive=True)
                if h.lower().endswith(VALID_EXT)]
        if hits:
            return sorted(hits)[0].replace("\\", "/")
    return None


def add_sampler(builder, filepath, raw=True):
    """Create a TextureSampler in `builder` pointing at `filepath`."""
    tex = builder.createNode("redshift::TextureSampler")
    tex.parm("tex0").set(filepath)
    if raw:  # data textures (roughness/metallic/normal) must not be sRGB
        try:
            tex.parm("tex0_colorSpace").set("Raw")
        except Exception:
            pass  # parm name varies across RS versions; ignore if absent
    return tex


def build_material(mat_net, name):
    """Create one RS Material Builder with textures connected."""
    b = mat_net.createNode("redshift_vopnet", name)
    out = b.node("redshift_material1")
    std = b.createNode("redshift::StandardMaterial")
    out.setInput(0, std)

    missing = []

    f = find_tex(name, SUFFIXES["basecolor"])
    if f:
        std.setNamedInput("base_color", add_sampler(b, f, raw=False), 0)
    else:
        missing.append("basecolor")

    f = find_tex(name, SUFFIXES["roughness"])
    if f:
        std.setNamedInput("refl_roughness", add_sampler(b, f), 0)
    else:
        missing.append("roughness")

    f = find_tex(name, SUFFIXES["metallic"])
    if f:
        std.setNamedInput("metalness", add_sampler(b, f), 0)
    else:
        missing.append("metallic")

    f = find_tex(name, SUFFIXES["normal"])
    if f:
        bump = b.createNode("redshift::BumpMap")
        bump.parm("inputType").set("1")  # tangent-space normal
        bump.setNamedInput("input", add_sampler(b, f), 0)
        std.setNamedInput("bump_input", bump, 0)
    else:
        missing.append("normal")

    b.layoutChildren()
    if missing:
        print("%s -> MISSING: %s" % (name, ", ".join(missing)))
    else:
        print("%s -> all textures found" % name)


def insert_wrangle(node):
    """Insert the material-assignment wrangle after `node`."""
    parent = node.parent()
    wname = node.name() + "_assign_rs_mats"
    if parent.node(wname):
        print("Wrangle already exists after %s, skipped" % node.path())
        return
    w = parent.createNode("attribwrangle", wname)
    w.parm("class").set(1)  # run over primitives
    w.parm("snippet").set(WRANGLE_SNIPPET)
    for c in node.outputConnections():
        c.outputNode().setInput(c.inputIndex(), w)
    w.setInput(0, node)
    w.moveToGoodPosition()
    if node.isDisplayFlagSet():
        w.setDisplayFlag(True)
        w.setRenderFlag(True)
    print("Inserted wrangle after %s" % node.path())


def main():
    global TEXDIR

    # Resolve the texture folder: use the hardcoded TEXDIR if valid,
    # otherwise prompt the user with Houdini's folder picker.
    if not TEXDIR or not os.path.isdir(TEXDIR):
        picked = hou.ui.selectFile(
            title="Select your texture folder (searched recursively)",
            file_type=hou.fileType.Directory,
        )
        if not picked:
            raise hou.Error("No texture folder selected. Aborting.")
        TEXDIR = os.path.normpath(hou.expandString(picked))
        if not os.path.isdir(TEXDIR):
            raise hou.Error("Not a valid folder: %s" % TEXDIR)
    print("Texture folder: %s\n" % TEXDIR)

    sel = hou.selectedNodes()
    if not sel:
        raise hou.Error("Select your unpacked USD node(s) or a merge "
                        "downstream of them, then re-run.")

    mat_net = hou.node("/mat")

    # Gather unique material names from all selected nodes
    names = set()
    for n in sel:
        geo = n.geometry()
        if geo and geo.findPrimAttrib("usdmaterialpath"):
            names |= {p.rstrip("/").split("/")[-1]
                      for p in geo.primStringAttribValues("usdmaterialpath")
                      if p}
    names = sorted(names)
    print("Found %d unique materials: %s\n" % (len(names), ", ".join(names)))

    if not names:
        raise hou.Error("No 'usdmaterialpath' primitive attribute found on "
                        "the selected node(s). Check the geometry "
                        "spreadsheet and selection.")

    for name in names:
        if mat_net.node(name):
            print("%s -> already exists, skipped" % name)
            continue
        build_material(mat_net, name)

    mat_net.layoutChildren()

    for n in sel:
        insert_wrangle(n)

    print("\nDone. Check the report above for any MISSING textures.")


main()
