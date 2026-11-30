"""World artwork loads, validates and reloads independently of raster texture residency."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import engine
from engine.vector import VectorArtwork, parse_svg


class VectorTests(unittest.TestCase):
    def test_svg_uses_native_geometry_and_keeps_placement_on_reload(self) -> None:
        fmt = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
               '<g transform="translate(4 4)"><path id="hood" fill="{}" '
               'd="M0 24 Q20 -10 48 24 L42 52 L4 48Z"/></g></svg>')
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            file=root/"hood.svg"
            file.write_text(fmt.format("#112233"),encoding="utf-8")
            assets=engine.AssetDirectory(root)
            assets.preload("hood.svg")
            old=assets.artwork("hood.svg")
            self.assertIsInstance(old,VectorArtwork)
            assert isinstance(old,VectorArtwork)
            self.assertEqual((old.width,old.height),(64,64))
            self.assertGreater(len(old.triangles(4)),len(old.triangles(.5)))
            sprite=engine.Sprite("hood.svg",size=engine.Vec2(14,18),pivot=engine.Vec2(.5,1))
            scene=engine.Scene([sprite],art_profile="vector")
            scene._preflight(assets)
            file.write_text("<svg><filter id='blur'/></svg>",encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"blur.*unsupported"):
                assets.reload("hood.svg")
            self.assertIs(assets.artwork("hood.svg"),old)
            file.write_text(fmt.format("#aabbcc"),encoding="utf-8")
            assets.reload("hood.svg")
            new=assets.artwork("hood.svg")
            assert isinstance(new,VectorArtwork)
            self.assertNotEqual(new.triangles(4),old.triangles(4))
            self.assertEqual(sprite.size,engine.Vec2(14,18))
            self.assertEqual(sprite.pivot,engine.Vec2(.5,1))

    def test_curve_commands_and_tile_source_rectangles(self) -> None:
        doc=parse_svg('<svg width="96" height="24"><path fill="none" stroke="#989898" '
                      'stroke-width="2" stroke-linecap="round" stroke-linejoin="bevel" '
                      'd="M2 6c2 0 4 4 6 5s4 4 6 0q2 -4 6 -2t6 0a3 2 30 0 1 6 2"/>'
                      '<rect x="32" width="20" height="18" rx="2"/></svg>')
        self.assertTrue(doc.triangles(4))
        tiles=engine.TileSet("tiles.svg",16,16,[engine.Tile(engine.AtlasRegion(32,0,32,24))])
        tiles._check_texture(doc)
        bad=engine.TileSet("tiles.svg",16,16,[engine.Tile(engine.AtlasRegion(80,0,32,24))])
        with self.assertRaises(ValueError):
            bad._check_texture(doc)

    def test_named_diagnostics_for_unsupported_features(self) -> None:
        for element,pattern in [
            ('<image id="mask-photo" href="x.png"/>',"mask-photo"),
            ('<circle id="pearl" style="filter:blur(2)"/>',"pearl"),
            ('<path id="outline" d="M0 0L8"/>',"outline"),
            ('<rect id="dial" fill="url(#lost)"/>',"dial.*missing linear gradient"),
        ]:
            with self.subTest(element=element),self.assertRaisesRegex(ValueError,pattern):
                parse_svg('<svg viewBox="0 0 10 10">'+element+'</svg>')
