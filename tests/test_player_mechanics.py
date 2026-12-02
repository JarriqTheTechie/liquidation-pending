from unittest import TestCase

import engine
from engine.assets import TextureData
from engine.input import Controls, Key
from engine.player_mechanics import PlayerMechanics, PlayerMechanicsSpec
from engine.room_mechanics import RoomCombat, RoomCombatSpec


class PlayerMechanicsTests(TestCase):
    def test_room_shield_status_heal_and_pickup_affect_play(self) -> None:
        player_settings = {
            "shield": {"capacity": 2, "regeneration": 2, "rechargeDelay": 1},
            "healing": {"amount": 1},
            "damageResistance": .25,
            "effects": [{"id": "poisoned", "trigger": "hit", "duration": .5, "damagePerSecond": 2}],
            "powerUps": [{"id": "focus", "x": 150, "y": 100, "duration": 2, "damageMultiplier": 1.5}],
        }
        self.assertIsNotNone(RoomCombatSpec.read({"player": player_settings}))
        spec = RoomCombatSpec.read({"player": player_settings,
                                    "enemies": [{"id": "sentry", "x": 100, "y": 100, "speed": 0, "damage": 4}]})
        assert spec is not None
        scene = engine.Scene(collision2d=engine.CollisionWorld2D())
        player = engine.Sprite(TextureData(width=1, height=1, rgba=b"\xff"*4))
        collider = scene.add_collider(scene.add(player, name="player"), engine.Box2D(10, 10), layer=1, mask=2)
        assert scene.collision2d is not None
        body = engine.TopDownController2D(scene.collision2d, collider)
        spawn = engine.Vec2(100, 100)
        body.teleport(spawn)
        events: list[tuple[str, str]] = []
        power_up_enabled = False
        game = RoomCombat(spec, scene, player, "player", engine.Vec2(600, 300),
                          top_down=True, emit=lambda name, source="", **_fields: events.append((name, source)),
                          enabled=lambda name: name != "focus" or power_up_enabled,
                          visible=lambda name: name != "focus" or power_up_enabled)
        systems = game.player_systems
        assert systems is not None
        controls = Controls()

        def tick(seconds: float) -> None:
            game.step(seconds, controls, body, engine.Vec2(5, 5), facing="right", spawn=spawn)

        tick(1 / 64)
        self.assertEqual(game.health, 4.)
        self.assertEqual(systems.shield, 0.)
        self.assertIn("poisoned", systems.active)
        body.teleport(engine.Vec2(150, 100))
        tick(0)
        self.assertFalse(game.power_art["focus"].visible)
        self.assertNotIn("focus", systems.active)
        power_up_enabled = True
        engine.InputFrame(held=frozenset({Key.H})).apply(controls)
        tick(.25)
        self.assertEqual(events.count(("power_up.collected", "focus")), 1)
        self.assertEqual(game.health, 4.625)
        self.assertEqual(systems.active["focus"], 2.)
        self.assertFalse(game.power_art["focus"].visible)
        tick(.25)
        self.assertNotIn("poisoned", systems.active)
        self.assertEqual(game.health, 4.25)
        self.assertIn("Heal ", game.resources_hud.text)

    def test_stamina_and_inventory_equipment_modifiers_and_state_restore(self) -> None:
        spec = PlayerMechanicsSpec.read({
            "stamina": {"capacity": 3, "attackCost": 2, "regeneration": 2},
            "equipment": [{"id": "blade", "item": "steel", "slot": "weapon",
                           "damageMultiplier": 2, "durability": 1},
                          {"id": "coat", "item": "coat", "slot": "armor", "damageResistance": .5}],
            "effects": [{"id": "focus", "duration": 2, "damageMultiplier": 1.5}],
        })
        inventory = {"steel": 1, "coat": 1}.get
        resources = PlayerMechanics(spec, lambda name: inventory(name, 0))
        resources.cycle_equipment()
        resources.cycle_equipment()
        self.assertTrue(resources.allow_attack())
        self.assertFalse(resources.allow_attack())
        resources.apply_effect("focus")
        self.assertEqual(resources.attack_damage(2), 6)
        self.assertEqual(resources.attack_damage(2), 3)
        self.assertEqual(resources.protection(4), 2)
        resources.step(.5)
        self.assertTrue(resources.allow_attack())
        restored = PlayerMechanics(spec, lambda name: inventory(name, 0))
        restored.restore(resources.snapshot())
        self.assertEqual(restored.snapshot(), resources.snapshot())
