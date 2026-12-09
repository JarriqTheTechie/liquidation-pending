"""Tests for custom font atlases, GameUiConfig, ProjectHudRuntime, MenuScreenOverlay, and Sideview UI integration."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import struct
from tempfile import TemporaryDirectory
from unittest import TestCase
import wave

import engine
from engine.example.sideview.main import ROOT as SIDEVIEW_ROOT
from engine.game_ui import (
    AudioSettingsConfig,
    AudioTrackConfig,
    ControlsScreenOverlay,
    GameUiConfig,
    GameUiPauseMenu,
    MenuScreenOverlay,
    ProjectHudRuntime,
    anchored_layout,
    bake_font_atlas,
    child_in_box_layout,
    discover_starter_system_fonts,
    load_font_atlas,
    parse_hex_color,
)
from engine.input import Controls, GamepadButton, Key
from engine.project import create_project, project_manifest
from engine.sideview_game import Sideview


def _write_png(path: Path, width: int = 8, height: int = 8, rgba: tuple[int, int, int, int] = (200, 160, 80, 255)) -> None:
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (width, height), rgba).save(path, format="PNG")


def _write_wav(path: Path, frames: int = 640) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(22050)
        wav.writeframes(struct.pack("<" + "h" * frames, *([0] * frames)))


class GameUiTests(TestCase):
    @staticmethod
    def _starter_ttf() -> Path:
        fonts = discover_starter_system_fonts()
        assert fonts, "Expected at least one starter system TTF font"
        return Path(fonts[0]["ttfPath"])

    def test_discover_starter_system_fonts(self) -> None:
        fonts = discover_starter_system_fonts()
        self.assertGreaterEqual(len(fonts), 3)
        ids = {f["id"] for f in fonts}
        self.assertIn("clean-sans", ids)
        self.assertIn("editorial-serif", ids)
        for entry in fonts:
            self.assertTrue(Path(entry["ttfPath"]).is_file(), entry)
            for key in ("id", "name", "description", "ttfPath", "defaultSize", "defaultOutline", "defaultShadow"):
                self.assertIn(key, entry)

    def test_bake_and_load_font_atlas_and_label_shape(self) -> None:
        ttf = self._starter_ttf()
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            meta = bake_font_atlas(
                ttf,
                root,
                "serif-title",
                "Editorial Serif",
                size=32,
                scale=2,
                outline=1,
                outline_color="#141412",
                shadow=True,
            )
            self.assertEqual(meta["id"], "serif-title")
            self.assertEqual(meta["file"], "fonts/serif-title.font.json")
            self.assertEqual(meta["texture"], "fonts/serif-title.png")
            self.assertEqual(meta["size"], 32)
            self.assertEqual(meta["outline"], 1)
            self.assertTrue(meta["shadow"])

            font_json_path = root / "fonts/serif-title.font.json"
            font_png_path = root / "fonts/serif-title.png"
            self.assertTrue(font_json_path.is_file())
            self.assertTrue(font_png_path.is_file())

            doc = json.loads(font_json_path.read_text(encoding="utf-8"))
            self.assertEqual(doc["version"], 1)
            self.assertEqual(doc["scale"], 2)
            self.assertEqual(doc["texture"], "fonts/serif-title.png")
            self.assertEqual(len(doc["glyphs"]), 95)
            for code in range(32, 127):
                ch = chr(code)
                self.assertIn(ch, doc["glyphs"])
                g = doc["glyphs"][ch]
                self.assertGreater(g["w"], 0)
                self.assertGreater(g["h"], 0)
                self.assertEqual(g["w"] % 2, 0)
                self.assertEqual(g["h"] % 2, 0)

            atlas = load_font_atlas(root, "fonts/serif-title.font.json")
            self.assertIsInstance(atlas, engine.FontAtlas)
            self.assertEqual(atlas.scale, 2)
            # Cached load returns identical FontAtlas object.
            self.assertIs(atlas, load_font_atlas(root, "fonts/serif-title.font.json"))

            label = engine.Label("Hello, Orisha!\nLine Two", font=atlas, wrap_width=240)
            label._shape()
            self.assertGreater(label._size[0], 0)
            self.assertGreater(label._size[1], 0)
            self.assertTrue(label._meshes)

    def test_nine_point_anchors_across_aspect_ratios(self) -> None:
        ref_h = 1080.0
        for vw, vh in ((1920, 1080), (1280, 720), (2560, 1080)):
            s = vh / ref_h
            tc = anchored_layout("top-center", 10.0, 20.0, width=200.0, height=40.0, ref_height=ref_h)
            x, y, w, h = tc.rectangle(vw, vh, (1, 1))
            self.assertAlmostEqual(x, (vw - 200 * s) * 0.5 + 10 * s, places=3)
            self.assertAlmostEqual(y, 20 * s, places=3)
            self.assertAlmostEqual(w, 200 * s, places=3)
            self.assertAlmostEqual(h, 40 * s, places=3)

            bc = anchored_layout("bottom-center", 0.0, 30.0, width=300.0, height=50.0, ref_height=ref_h)
            x, y, w, h = bc.rectangle(vw, vh, (1, 1))
            self.assertAlmostEqual(x, (vw - 300 * s) * 0.5, places=3)
            self.assertAlmostEqual(y, vh - 50 * s - 30 * s, places=3)

            cl = anchored_layout("center-left", 24.0, -10.0, width=100.0, height=60.0, ref_height=ref_h)
            x, y, w, h = cl.rectangle(vw, vh, (1, 1))
            self.assertAlmostEqual(x, 24 * s, places=3)
            self.assertAlmostEqual(y, (vh - 60 * s) * 0.5 - 10 * s, places=3)

            cr = anchored_layout("center-right", 24.0, 15.0, width=100.0, height=60.0, ref_height=ref_h)
            x, y, w, h = cr.rectangle(vw, vh, (1, 1))
            self.assertAlmostEqual(x, vw - 100 * s - 24 * s, places=3)
            self.assertAlmostEqual(y, (vh - 60 * s) * 0.5 + 15 * s, places=3)

            # Right-anchored child fill stays left-aligned inside parent bar as fill shrinks.
            parent = anchored_layout("top-right", 40.0, 20.0, width=200.0, height=30.0, ref_height=ref_h)
            px, py, _, _ = parent.rectangle(vw, vh, (1, 1))
            child = child_in_box_layout("top-right", 40.0, 20.0, 200.0, 30.0, 2.0, 2.0, 98.0, 26.0, ref_height=ref_h)
            cx, cy, cw, ch = child.rectangle(vw, vh, (1, 1))
            self.assertAlmostEqual(cx, px + 2 * s, places=3)
            self.assertAlmostEqual(cy, py + 2 * s, places=3)
            self.assertAlmostEqual(cw, 98 * s, places=3)
            self.assertAlmostEqual(ch, 26 * s, places=3)

    def test_config_load_dependencies_and_project_manifest(self) -> None:
        ttf = self._starter_ttf()
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            create_project(root)
            self.assertIsNone(GameUiConfig.load(root))

            bake_font_atlas(ttf, root, "ui-sans", "UI Sans", size=24, scale=2)
            _write_png(root / "ui/bar-frame.png")
            _write_png(root / "ui/pip-full.png")
            _write_png(root / "ui/pip-empty.png")
            _write_png(root / "ui/crest.png")
            _write_png(root / "ui/dialogue-bg.png")
            _write_png(root / "ui/title-bg.png")
            _write_png(root / "ui/logo.png")
            _write_png(root / "ui/cursor.png")
            _write_wav(root / "audio/title.wav")

            ui_doc = {
                "version": 1,
                "referenceHeight": 1080,
                "fonts": [{"id": "ui-sans", "name": "UI Sans", "file": "fonts/ui-sans.font.json", "size": 24}],
                "theme": {
                    "displayFont": "ui-sans",
                    "uiFont": "ui-sans",
                    "dialogueFont": "ui-sans",
                    "accentColor": "#e6b85c",
                    "panelColor": "#141821",
                    "panelOpacity": 0.9,
                    "borderColor": "#3a4354",
                    "textColor": "#f4f1ea",
                    "mutedColor": "#a6adb8",
                    "dialogueBox": {
                        "anchor": "bottom-center",
                        "height": 220,
                        "margin": 32,
                        "backgroundTexture": "ui/dialogue-bg.png",
                        "speakerColor": "#f0c060",
                    },
                },
                "hud": {
                    "enabled": True,
                    "roomOverrides": {"intro": "hidden"},
                    "widgets": [
                        {
                            "id": "hp-bar", "kind": "bar", "name": "Health",
                            "binding": "health", "anchor": "top-left", "position": {"x": 32, "y": 32},
                            "width": 260, "height": 28, "fillColor": "#d94f4f", "backColor": "#1c1f29",
                            "frameTexture": "ui/bar-frame.png", "showText": True, "label": "HP",
                        },
                        {
                            "id": "hearts", "kind": "pips", "name": "Hearts",
                            "binding": "health", "maxCount": 5, "anchor": "top-left", "position": {"x": 32, "y": 72},
                            "pipSize": 24, "gap": 6, "fullTexture": "ui/pip-full.png", "emptyTexture": "ui/pip-empty.png",
                            "fullColor": "#e6b85c", "emptyColor": "#323746",
                        },
                        {
                            "id": "crest", "kind": "graphic", "name": "Crest",
                            "texture": "ui/crest.png", "anchor": "top-right", "position": {"x": 32, "y": 32},
                            "width": 64, "height": 64,
                        },
                    ],
                },
                "screens": {
                    "start": {
                        "enabled": True, "title": "My Game", "subtitle": "A Tale",
                        "logoTexture": "ui/logo.png", "backgroundTexture": "ui/title-bg.png",
                        "backgroundMode": "image", "backgroundColor": "#0e1118",
                        "vignetteOpacity": 0.4, "alignment": "center", "buttonStyle": "solid",
                        "cursorTexture": "ui/cursor.png", "music": "audio/title.wav",
                        "buttons": [{"id": "new", "label": "New Game", "action": "new-game", "enabled": True}],
                    },
                    "pause": {"enabled": False, "title": "Paused", "buttons": []},
                    "victory": {"enabled": False, "title": "Victory", "buttons": []},
                    "gameover": {"enabled": False, "title": "Game Over", "buttons": []},
                },
            }
            (root / "ui.json").write_text(json.dumps(ui_doc, indent=2), encoding="utf-8")

            ui = GameUiConfig.load(root)
            self.assertIsNotNone(ui)
            assert ui is not None
            self.assertEqual(ui.hud_mode_for_room("intro"), "hidden")
            self.assertEqual(ui.hud_mode_for_room("hub"), "project")

            deps = ui.dependencies(root)
            expected = {
                "ui.json",
                "fonts/ui-sans.font.json",
                "fonts/ui-sans.png",
                "ui/bar-frame.png",
                "ui/pip-full.png",
                "ui/pip-empty.png",
                "ui/crest.png",
                "ui/dialogue-bg.png",
                "ui/title-bg.png",
                "ui/logo.png",
                "ui/cursor.png",
                "audio/title.wav",
            }
            self.assertEqual(deps, expected)

            manifest = project_manifest(root)
            self.assertTrue(manifest.complete, manifest.describe(root))
            manifest_paths = {item.path.relative_to(root).as_posix() for item in manifest.files}
            self.assertTrue(expected <= manifest_paths)

            # Removing a referenced asset marks manifest incomplete.
            (root / "audio/title.wav").unlink()
            incomplete = project_manifest(root)
            self.assertFalse(incomplete.complete)

    def test_project_hud_runtime_updates_and_visibility(self) -> None:
        ui = GameUiConfig.from_dict({
            "version": 1,
            "referenceHeight": 1080,
            "hud": {
                "enabled": True,
                "widgets": [
                    {
                        "id": "hp", "kind": "bar", "name": "HP", "binding": "health",
                        "anchor": "top-left", "position": {"x": 20, "y": 20},
                        "width": 200, "height": 24, "fillColor": "#cc3333", "backColor": "#111111",
                        "showText": True, "label": "HP",
                    },
                    {
                        "id": "en", "kind": "bar", "name": "Energy", "binding": "energy",
                        "anchor": "top-right", "position": {"x": 20, "y": 20},
                        "width": 160, "height": 20, "fillColor": "#33aaee", "backColor": "#111111",
                    },
                    {
                        "id": "orbs", "kind": "pips", "name": "Orbs", "binding": "variable",
                        "variable": "orbs", "maxCount": 4, "anchor": "top-left", "position": {"x": 20, "y": 60},
                        "pipSize": 20, "gap": 6, "fullColor": "#ffd166", "emptyColor": "#333333",
                    },
                    {
                        "id": "room", "kind": "label", "name": "Room", "binding": "room",
                        "text": "Area: ", "anchor": "bottom-center", "position": {"x": 0, "y": 24},
                        "height": 28, "color": "#ffffff",
                    },
                    {
                        "id": "gold", "kind": "label", "name": "Gold", "binding": "variable",
                        "variable": "coins", "text": "Coins: {value}", "anchor": "top-center",
                        "position": {"x": 0, "y": 20}, "height": 24, "color": "#ffd166",
                    },
                ],
            },
        })
        scene = engine.Scene()
        hud = ProjectHudRuntime(ui, scene)

        hud.update(health=50, max_health=100, energy=25, max_energy=100, variables={"orbs": 3, "coins": 42}, room_name="Harbor")
        hp_bar = hud.widgets["hp"]
        en_bar = hud.widgets["en"]
        orbs_pips = hud.widgets["orbs"]
        room_lbl = hud.widgets["room"]
        gold_lbl = hud.widgets["gold"]

        self.assertAlmostEqual(hp_bar.fill.layout.width, 100.0)  # type: ignore[union-attr]
        self.assertTrue(hp_bar.fill.layout.visible)  # type: ignore[union-attr]
        self.assertEqual(hp_bar.text_label.text, "HP 50/100")  # type: ignore[union-attr]
        self.assertAlmostEqual(en_bar.fill.layout.width, 40.0)  # type: ignore[union-attr]

        full_vis = [item.layout.visible for item in orbs_pips.full_items]  # type: ignore[union-attr]
        empty_vis = [item.layout.visible for item in orbs_pips.empty_items]  # type: ignore[union-attr]
        self.assertEqual(full_vis, [True, True, True, False])
        self.assertEqual(empty_vis, [False, False, False, True])
        self.assertEqual(room_lbl.label.text, "Area: Harbor")  # type: ignore[union-attr]
        self.assertEqual(gold_lbl.label.text, "Coins: 42")  # type: ignore[union-attr]

        # Zero health hides fill rect cleanly.
        hud.update(health=0, max_health=100, variables={"orbs": 0})
        self.assertFalse(hp_bar.fill.layout.visible)  # type: ignore[union-attr]
        self.assertEqual([item.layout.visible for item in orbs_pips.full_items], [False] * 4)  # type: ignore[union-attr]

        # set_visible(False) hides all overlays; set_visible(True) restores current state.
        hud.set_visible(False)
        self.assertFalse(hud.visible)
        self.assertFalse(hp_bar.back.layout.visible)  # type: ignore[union-attr]
        self.assertFalse(room_lbl.label.layout.visible)  # type: ignore[union-attr]
        hud.set_visible(True)
        self.assertTrue(hp_bar.back.layout.visible)  # type: ignore[union-attr]
        self.assertFalse(hp_bar.fill.layout.visible)  # still 0 health!  # type: ignore[union-attr]
        self.assertTrue(room_lbl.label.layout.visible)  # type: ignore[union-attr]

    def test_menu_screen_overlay_focus_and_activation(self) -> None:
        ui = GameUiConfig.from_dict({
            "version": 1,
            "referenceHeight": 1080,
            "screens": {
                "start": {
                    "enabled": True,
                    "title": "Orisha's Rebellion",
                    "subtitle": "Press Enter",
                    "backgroundMode": "solid",
                    "backgroundColor": "#101218",
                    "alignment": "center",
                    "buttonStyle": "solid",
                    "buttons": [
                        {"id": "cont", "label": "Continue", "action": "continue", "enabled": True},
                        {"id": "new", "label": "New Game", "action": "new-game", "enabled": True},
                        {"id": "quit", "label": "Quit", "action": "quit", "enabled": True},
                    ],
                },
            },
        })
        scene = engine.Scene()
        overlay = MenuScreenOverlay(ui.screens.start, ui, scene)
        overlay.set_visible(True, has_save=False)
        # Continue is disabled without a save, so focus starts on new-game.
        self.assertEqual(overlay.focused_action, "new-game")

        controls = Controls()
        activated: list[str] = []

        # Move focus down to quit.
        engine.InputFrame(held=frozenset({Key.DOWN})).apply(controls)
        overlay.frame(controls, activated.append, has_save=False)
        self.assertEqual(overlay.focused_action, "quit")
        self.assertEqual(activated, [])

        # Confirm quit.
        engine.InputFrame(held=frozenset()).apply(controls)
        overlay.frame(controls, activated.append, has_save=False)
        engine.InputFrame(held=frozenset({Key.ENTER})).apply(controls)
        action = overlay.frame(controls, activated.append, has_save=False)
        self.assertEqual(action, "quit")
        self.assertEqual(activated, ["quit"])

        # With save present, Continue is enabled and focusable.
        overlay.set_visible(True, has_save=True)
        self.assertEqual(overlay.focused_action, "continue")
        overlay.set_visible(False)
        self.assertFalse(overlay.visible)

    def test_sideview_integration_start_menu_hud_dialogue_and_pause(self) -> None:
        ttf = self._starter_ttf()
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "game"
            save_dir = Path(tmp) / "save"
            shutil.copytree(SIDEVIEW_ROOT, root)
            bake_font_atlas(ttf, root, "dialogue-serif", "Dialogue Serif", size=24, scale=2, outline=1, shadow=True)

            ui_doc = {
                "version": 1,
                "referenceHeight": 1080,
                "fonts": [
                    {"id": "dialogue-serif", "name": "Dialogue Serif", "file": "fonts/dialogue-serif.font.json", "size": 24},
                ],
                "theme": {
                    "displayFont": "dialogue-serif",
                    "uiFont": "dialogue-serif",
                    "dialogueFont": "dialogue-serif",
                    "accentColor": "#f0c05a",
                    "panelColor": "#18141c",
                    "panelOpacity": 0.88,
                    "borderColor": "#5c4d6b",
                    "textColor": "#f7f3eb",
                    "mutedColor": "#b8b0be",
                    "dialogueBox": {"anchor": "bottom-center", "height": 220, "margin": 32, "speakerColor": "#f5c45e"},
                },
                "hud": {
                    "enabled": True,
                    "roomOverrides": {"waiting": "hidden"},
                    "widgets": [
                        {
                            "id": "room-label", "kind": "label", "name": "Room", "binding": "room",
                            "text": "", "anchor": "top-left", "position": {"x": 28, "y": 24},
                            "height": 28, "color": "#f7f3eb",
                        },
                        {
                            "id": "hp-bar", "kind": "bar", "name": "Health", "binding": "health",
                            "anchor": "top-left", "position": {"x": 28, "y": 64},
                            "width": 220, "height": 24, "fillColor": "#d94f4f", "backColor": "#1c1f29",
                        },
                    ],
                },
                "screens": {
                    "start": {
                        "enabled": True, "title": "The Last Crossing", "subtitle": "Press Enter",
                        "backgroundMode": "room", "backgroundColor": "#0d0f14",
                        "vignetteOpacity": 0.5, "alignment": "center", "buttonStyle": "solid",
                        "buttons": [
                            {"id": "cont", "label": "Continue", "action": "continue", "enabled": True},
                            {"id": "new", "label": "New Game", "action": "new-game", "enabled": True},
                            {"id": "quit", "label": "Quit", "action": "quit", "enabled": True},
                        ],
                    },
                    "pause": {
                        "enabled": True, "title": "Paused",
                        "backgroundMode": "room", "backgroundColor": "#0d0f14",
                        "vignetteOpacity": 0.5, "alignment": "center", "buttonStyle": "outline",
                        "buttons": [
                            {"id": "res", "label": "Resume", "action": "resume", "enabled": True},
                            {"id": "quit", "label": "Quit", "action": "quit", "enabled": True},
                        ],
                    },
                },
            }
            (root / "ui.json").write_text(json.dumps(ui_doc, indent=2), encoding="utf-8")

            game = Sideview(root, save_directory=save_dir, resume=False)
            self.assertIsNotNone(game.game_ui)
            self.assertIsInstance(game.rules.menu, GameUiPauseMenu)
            # Full game launch opens Start Menu and hides HUD.
            self.assertTrue(game._start_menu_active)
            self.assertIsNotNone(game.start_menu)
            self.assertIsNotNone(game.hud_runtime)
            assert game.hud_runtime is not None
            self.assertFalse(game.hud_runtime.visible)

            # Dialogue theme & custom font applied to StoryPlayer.
            self.assertIsNotNone(game.story_player._body.font)
            self.assertEqual(game.story_player._panel.layout.tint, parse_hex_color("#18141c"))
            self.assertAlmostEqual(game.story_player._panel.layout.opacity, 0.88)
            self.assertEqual(game.story_player._speaker.layout.tint, parse_hex_color("#f5c45e"))

            def tick(ticks: int, *buttons: Key | GamepadButton) -> None:
                frame = engine.InputFrame(held=frozenset(buttons))
                engine.run_headless(scene=game.manager, controls=game.controls, ticks=ticks, inputs=lambda _: frame,
                                    fixed_step=engine.FixedStep(hz=64))

            # Activate "new-game" from Start Menu with Enter.
            tick(1)
            tick(1, Key.ENTER)
            self.assertFalse(game._start_menu_active)
            self.assertTrue(game.hud_runtime.visible)
            self.assertEqual(game.hud_runtime.widgets["room-label"].label.text, game.room.name)  # type: ignore[union-attr]

            # Test Pause Menu open/resume via GameUiPauseMenu.
            engine.InputFrame(held=frozenset()).apply(game.controls)
            engine.InputFrame(held=frozenset({Key.P})).apply(game.controls)
            game.rules.menu.frame(game.controls, game.rules.sources, game.rules.abandon, game.rules.actor_id)
            self.assertTrue(game.rules.menu.opened)
            self.assertTrue(game.rules.simulation.paused)
            # Confirm Resume (first button).
            engine.InputFrame(held=frozenset()).apply(game.controls)
            engine.InputFrame(held=frozenset({Key.ENTER})).apply(game.controls)
            game.rules.menu.frame(game.controls, game.rules.sources, game.rules.abandon, game.rules.actor_id)
            self.assertFalse(game.rules.menu.opened)
            self.assertFalse(game.rules.simulation.paused)

            # Entering "waiting" room respects roomOverrides["waiting"] == "hidden".
            game.controller.teleport(engine.Vec2(881, 206))
            tick(1)
            tick(1, Key.E)
            self.assertEqual(game.room.id, "waiting")
            self.assertIsNone(game.hud_runtime)

            # Open dialogue in waiting room to confirm custom baked FontAtlas shapes cleanly inside StoryPlayer._present().
            game.controller.teleport(engine.Vec2(359, 206))
            tick(1)
            tick(1, Key.E)
            self.assertTrue(game.story_player.blocked)
            self.assertTrue(game.story_player._panel.layout.visible)
            self.assertTrue(game.story_player._body._meshes)
            # Advance and close conversation.
            tick(1)
            tick(1, Key.ENTER)
            tick(1)
            tick(1, Key.ENTER)
            self.assertFalse(game.story_player.blocked)

            # Manifest bundles ui.json and baked font files cleanly.
            manifest = project_manifest(root)
            self.assertTrue(manifest.complete, manifest.describe(root))
            paths = {item.path.relative_to(root).as_posix() for item in manifest.files}
            self.assertTrue({"ui.json", "fonts/dialogue-serif.font.json", "fonts/dialogue-serif.png"} <= paths)

    def test_audio_settings_config_room_music_and_dependencies(self) -> None:
        # Omitting "audio" produces clean backwards-compatible defaults.
        minimal = GameUiConfig.from_dict({"version": 1})
        self.assertIsInstance(minimal.audio, AudioSettingsConfig)
        self.assertAlmostEqual(minimal.audio.music_volume, 0.8)
        self.assertAlmostEqual(minimal.audio.sfx_volume, 1.0)
        self.assertEqual(minimal.audio.room_music, {})
        self.assertEqual(minimal.audio.tracks, ())
        self.assertIsNone(minimal.room_music_for("any-room"))

        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "audio-proj"
            create_project(root)
            _write_wav(root / "sounds/theme.wav")
            _write_wav(root / "sounds/cave.wav")
            _write_wav(root / "sounds/hit.wav")

            ui_doc = {
                "version": 1,
                "referenceHeight": 1080,
                "audio": {
                    "musicVolume": 0.8,
                    "sfxVolume": 0.65,
                    "roomMusic": {
                        "harbor": "sounds/theme.wav",
                        "cavern": "sounds/cave.wav",
                    },
                    "tracks": [
                        {"file": "sounds/theme.wav", "label": "Theme", "category": "music", "volume": 0.5, "loop": True},
                        {"file": "sounds/hit.wav", "label": "Hit", "category": "sfx", "volume": 0.9, "loop": False},
                    ],
                },
            }
            (root / "ui.json").write_text(json.dumps(ui_doc, indent=2), encoding="utf-8")

            ui = GameUiConfig.load(root)
            assert ui is not None
            self.assertAlmostEqual(ui.audio.music_volume, 0.8)
            self.assertAlmostEqual(ui.audio.sfx_volume, 0.65)
            self.assertEqual(len(ui.audio.tracks), 2)
            self.assertIsInstance(ui.audio.tracks[0], AudioTrackConfig)

            # Room with track metadata scales volume by track.volume and respects loop flag.
            harbor = ui.room_music_for("harbor")
            self.assertIsNotNone(harbor)
            assert harbor is not None
            self.assertEqual(harbor[0], "sounds/theme.wav")
            self.assertAlmostEqual(harbor[1], 0.4)
            self.assertTrue(harbor[2])

            # Room without explicit track entry defaults to track volume 1.0 and loop True.
            cavern = ui.room_music_for("cavern")
            self.assertIsNotNone(cavern)
            assert cavern is not None
            self.assertEqual(cavern[0], "sounds/cave.wav")
            self.assertAlmostEqual(cavern[1], 0.8)
            self.assertTrue(cavern[2])

            self.assertIsNone(ui.room_music_for("unassigned"))

            # dependencies() and project_manifest() include all roomMusic and tracks WAVs.
            deps = ui.dependencies(root)
            expected = {"ui.json", "sounds/theme.wav", "sounds/cave.wav", "sounds/hit.wav"}
            self.assertEqual(deps, expected)
            manifest = project_manifest(root)
            self.assertTrue(manifest.complete, manifest.describe(root))
            manifest_paths = {item.path.relative_to(root).as_posix() for item in manifest.files}
            self.assertTrue(expected <= manifest_paths)

    def test_controls_screen_overlay_bindings_visibility_and_back(self) -> None:
        ui = GameUiConfig.from_dict({"version": 1, "referenceHeight": 1080})
        scene = engine.Scene()
        overlay = ControlsScreenOverlay(ui, scene)
        self.assertFalse(overlay.visible)
        self.assertEqual(len(overlay.rows), 7)
        row_names = [name for name, _ in overlay.rows]
        self.assertEqual(row_names, ["Move", "Jump", "Attack", "Special", "Dodge", "Interact", "Pause"])

        # All drawables hidden initially.
        self.assertTrue(all(not item.layout.visible for item in overlay._overlays))

        controls = Controls()
        overlay.set_visible(True, controls=controls)
        self.assertTrue(overlay.visible)
        self.assertTrue(all(item.layout.visible for item in overlay._overlays))
        # Dynamic bindings populated from Controls (e.g. Jump has Space and A).
        bindings_map = dict(overlay.rows)
        self.assertIn("Space", bindings_map["Jump"])
        self.assertIn("E", bindings_map["Interact"])

        # Escape triggers on_back.
        back_calls: list[str] = []
        engine.InputFrame(held=frozenset({Key.ESCAPE})).apply(controls)
        triggered = overlay.frame(controls, lambda: back_calls.append("esc"))
        controls._finish_frame()
        self.assertTrue(triggered)
        self.assertEqual(back_calls, ["esc"])

        # Confirming focused "Back" button with Enter triggers on_back.
        engine.InputFrame(held=frozenset()).apply(controls)
        overlay.frame(controls, lambda: back_calls.append("none"))
        controls._finish_frame()
        engine.InputFrame(held=frozenset({Key.ENTER})).apply(controls)
        triggered = overlay.frame(controls, lambda: back_calls.append("enter"))
        controls._finish_frame()
        self.assertTrue(triggered)
        self.assertEqual(back_calls, ["esc", "enter"])

        overlay.set_visible(False)
        self.assertFalse(overlay.visible)
        self.assertTrue(all(not item.layout.visible for item in overlay._overlays))

    def test_sideview_controls_overlay_and_room_music(self) -> None:
        class _FakeBus:
            def __init__(self, name: str) -> None:
                self.name = name
                self.volume = 1.0
                self.muted = False

        class _FakeAudio:
            def __init__(self) -> None:
                self._buses: dict[str, _FakeBus] = {}
                self.played: list[tuple[str, bool, str, float]] = []
                self.stopped: list[str] = []

            def bus(self, name: str) -> _FakeBus:
                if name not in self._buses:
                    self._buses[name] = _FakeBus(name)
                return self._buses[name]

            def play(self, filename: str | Path, *, loop: bool = False, channel: str = "default",
                     bus: str | _FakeBus = "default") -> None:
                resolved = self.bus(bus) if isinstance(bus, str) else bus
                self.played.append((str(filename), loop, channel, resolved.volume))

            def stop(self, *, channel: str = "default") -> None:
                self.stopped.append(channel)

        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "game"
            save_dir = Path(tmp) / "save"
            shutil.copytree(SIDEVIEW_ROOT, root)
            _write_wav(root / "sounds/platform.wav")
            _write_wav(root / "sounds/waiting.wav")

            ui_doc = {
                "version": 1,
                "referenceHeight": 1080,
                "audio": {
                    "musicVolume": 0.8,
                    "sfxVolume": 0.75,
                    "roomMusic": {
                        "platform": "sounds/platform.wav",
                        "waiting": "sounds/waiting.wav",
                    },
                    "tracks": [
                        {"file": "sounds/platform.wav", "label": "Platform", "category": "music", "volume": 0.5, "loop": True},
                        {"file": "sounds/waiting.wav", "label": "Waiting", "category": "music", "volume": 1.0, "loop": True},
                    ],
                },
                "screens": {
                    "start": {
                        "enabled": True, "title": "The Last Crossing",
                        "backgroundMode": "solid", "backgroundColor": "#0d0f14",
                        "alignment": "center", "buttonStyle": "solid",
                        "buttons": [
                            {"id": "controls", "label": "Controls", "action": "controls", "enabled": True},
                            {"id": "new", "label": "New Game", "action": "new-game", "enabled": True},
                        ],
                    },
                    "pause": {
                        "enabled": True, "title": "Paused",
                        "backgroundMode": "room", "backgroundColor": "#0d0f14",
                        "alignment": "center", "buttonStyle": "outline",
                        "buttons": [
                            {"id": "controls", "label": "Controls", "action": "controls", "enabled": True},
                            {"id": "res", "label": "Resume", "action": "resume", "enabled": True},
                        ],
                    },
                },
            }
            (root / "ui.json").write_text(json.dumps(ui_doc, indent=2), encoding="utf-8")

            fake_audio = _FakeAudio()
            game = Sideview(root, save_directory=save_dir, resume=False, audio=fake_audio)  # type: ignore[arg-type]

            # Initial mixer volumes applied; room music waits until Start Menu is dismissed.
            self.assertAlmostEqual(fake_audio.bus("default").volume, 0.75)
            self.assertAlmostEqual(fake_audio.bus("music").volume, 0.8)
            self.assertEqual(fake_audio.played, [])
            self.assertTrue(game._start_menu_active)
            assert game.start_menu is not None and game.controls_menu is not None
            self.assertTrue(game.start_menu.visible)
            self.assertFalse(game.controls_menu.visible)

            def tick(ticks: int, *buttons: Key | GamepadButton) -> None:
                frame = engine.InputFrame(held=frozenset(buttons))
                engine.run_headless(scene=game.manager, controls=game.controls, ticks=ticks, inputs=lambda _: frame,
                                    fixed_step=engine.FixedStep(hz=64))

            # 1. Start Menu -> Controls -> Back -> Start Menu
            tick(1)
            tick(1, Key.ENTER)  # First button is "controls"
            self.assertTrue(game._start_menu_active)
            self.assertTrue(game._controls_menu_active)
            self.assertFalse(game.start_menu.visible)
            self.assertTrue(game.controls_menu.visible)

            tick(1)
            tick(1, Key.ESCAPE)  # Back returns to Start Menu
            self.assertTrue(game._start_menu_active)
            self.assertFalse(game._controls_menu_active)
            self.assertTrue(game.start_menu.visible)
            self.assertFalse(game.controls_menu.visible)

            # 2. Move down to "New Game" and start -> platform room music starts at 0.8 * 0.5 = 0.4!
            tick(1)
            tick(1, Key.DOWN)
            tick(1)
            tick(1, Key.ENTER)
            self.assertFalse(game._start_menu_active)
            self.assertEqual(len(fake_audio.played), 1)
            self.assertEqual(fake_audio.played[0][0], "sounds/platform.wav")
            self.assertTrue(fake_audio.played[0][1])
            self.assertAlmostEqual(fake_audio.played[0][3], 0.4)

            # 3. Pause Menu -> Controls -> Back -> Pause Menu
            assert isinstance(game.rules.menu, GameUiPauseMenu)
            engine.InputFrame(held=frozenset()).apply(game.controls)
            engine.InputFrame(held=frozenset({Key.P})).apply(game.controls)
            game.rules.menu.frame(game.controls, game.rules.sources, game.rules.abandon, game.rules.actor_id)
            self.assertTrue(game.rules.menu.opened)
            self.assertTrue(game.rules.menu.overlay.visible)
            self.assertFalse(game.rules.menu.controls_overlay.visible)

            # Activate first pause button ("controls")
            engine.InputFrame(held=frozenset()).apply(game.controls)
            engine.InputFrame(held=frozenset({Key.ENTER})).apply(game.controls)
            game.rules.menu.frame(game.controls, game.rules.sources, game.rules.abandon, game.rules.actor_id)
            self.assertTrue(game.rules.menu.opened)
            self.assertFalse(game.rules.menu.overlay.visible)
            self.assertTrue(game.rules.menu.controls_overlay.visible)

            # Escape from Controls returns to Pause Menu (stays paused!)
            engine.InputFrame(held=frozenset()).apply(game.controls)
            engine.InputFrame(held=frozenset({Key.ESCAPE})).apply(game.controls)
            game.rules.menu.frame(game.controls, game.rules.sources, game.rules.abandon, game.rules.actor_id)
            self.assertTrue(game.rules.menu.opened)
            self.assertTrue(game.rules.menu.overlay.visible)
            self.assertFalse(game.rules.menu.controls_overlay.visible)

            # Escape from Pause Menu resumes gameplay
            engine.InputFrame(held=frozenset()).apply(game.controls)
            engine.InputFrame(held=frozenset({Key.ESCAPE})).apply(game.controls)
            game.rules.menu.frame(game.controls, game.rules.sources, game.rules.abandon, game.rules.actor_id)
            self.assertFalse(game.rules.menu.opened)

            # 4. Re-syncing same room keeps track playing without restarting.
            game._sync_room_music(game.room.id)
            self.assertEqual(len(fake_audio.played), 1)
            self.assertEqual(fake_audio.stopped, [])

            # 5. Entering "waiting" room stops dock.wav and plays waiting.wav at 0.8!
            game.controller.teleport(engine.Vec2(881, 206))
            tick(1)
            tick(1, Key.E)
            self.assertEqual(game.room.id, "waiting")
            self.assertEqual(len(fake_audio.stopped), 1)
            self.assertEqual(len(fake_audio.played), 2)
            self.assertEqual(fake_audio.played[1][0], "sounds/waiting.wav")
            self.assertTrue(fake_audio.played[1][1])
            self.assertAlmostEqual(fake_audio.played[1][3], 0.8)
