from dataclasses import replace
from unittest import TestCase

from engine.character2d import PlatformerController2D
from engine.collision2d import Box2D, CollisionWorld2D
from engine.combat2d import ArenaCombat, CombatEvent, CombatInput, Fighter, FighterSpec, MoveSpec
from engine.scene import Entity
from engine.world2d import Transform2D, Vec2


TICK = 1 / 64
NEUTRAL = CombatInput()


def _fighter(world: CollisionWorld2D, identity: str, position: Vec2, spec: FighterSpec) -> Fighter:
    collider = world.add(Entity(identity), Transform2D(position=position), Box2D(20, 30), layer=1, mask=2)
    return Fighter(identity, PlatformerController2D(world, collider), spec)


def _box(world: CollisionWorld2D, x: float, y: float, w: float, h: float) -> None:
    world.add(Entity(), Transform2D(position=Vec2(x, y)), Box2D(w, h), layer=2, mask=1)


def _arena(*, ai: bool = False, rival_x: float = 90., damage: float = 20.) -> ArenaCombat:
    world = CollisionWorld2D()
    _box(world, 180, 100, 360, 10)
    moves = {
        "strike": MoveSpec("strike", "Strike", damage=damage, startup=3 * TICK, active=4 * TICK,
                           recovery=4 * TICK, knockback=0., stun=0., clip="attack"),
        "follow": MoveSpec("follow", "Follow", damage=9., startup=TICK, knockback=0., stun=0.),
        "air": MoveSpec("air", "Air cut", startup=TICK, knockback=0., stun=0.),
        "throw": MoveSpec("throw", "Throw", "projectile", damage=15., startup=0., speed=10_000.,
                          height=6., knockback=0., stun=0.),
        "burst": MoveSpec("burst", "Burst", damage=30., startup=TICK, energy=60., knockback=0., stun=0.),
    }
    spec = FighterSpec("fighter", "Fighter", energy_regen=0., moves=moves, combo=("strike", "follow"),
                       air="air", projectile="throw", special="burst")
    player = _fighter(world, "hero", Vec2(50, 80), spec)
    rival = _fighter(world, "rival", Vec2(rival_x, 80), spec)
    return ArenaCombat(player, rival, world, ai=ai)


def _step(arena: ArenaCombat, ticks: int, *, player: CombatInput = NEUTRAL,
          rival: CombatInput | None = None) -> list[CombatEvent]:
    return [event for _ in range(ticks) for event in arena.step(TICK, player, rival)]


class TestCombat2D(TestCase):
    def test_grounded_combo_buffers_and_does_one_hit_per_move(self) -> None:
        arena = _arena()
        events = _step(arena, 1, player=CombatInput(attack=True))
        self.assertEqual(arena.player.clip, "attack")
        self.assertIsNone(arena.player.active_hitbox)
        self.assertEqual(arena.rival.health, 100.)
        events.extend(_step(arena, 1, player=CombatInput(attack=True)))
        events.extend(_step(arena, 1))
        self.assertIsNotNone(arena.player.active_hitbox)
        events.extend(_step(arena, 40))
        self.assertEqual([event.move for event in events if event.name == "attack.started"], ["strike", "follow"])
        self.assertEqual([event.amount for event in events if event.name == "damage.dealt"], [20., 9.])
        self.assertEqual(arena.rival.health, 71.)

    def test_air_attack_and_energy_cost(self) -> None:
        arena = _arena()
        _step(arena, 1, player=CombatInput(jump_pressed=True, jump_held=True))
        self.assertFalse(arena.player.controller.grounded)
        self.assertTrue(any(event.move == "air" and event.name == "attack.started"
                            for event in _step(arena, 1, player=CombatInput(attack=True))))
        _step(arena, 80)
        self.assertTrue(arena.player.controller.grounded)
        _step(arena, 1, player=CombatInput(special=True))
        self.assertEqual(arena.player.energy, 40.)
        _step(arena, 40)
        self.assertEqual(_step(arena, 1, player=CombatInput(special=True)), [])

    def test_guard_chips_and_timed_evade_counters(self) -> None:
        guarded = _arena()
        _step(guarded, 1, player=CombatInput(attack=True), rival=CombatInput(guard=True))
        events = _step(guarded, 6, rival=CombatInput(guard=True))
        self.assertEqual(guarded.rival.health, 96.)
        self.assertTrue(any(event.name == "damage.blocked" and event.source == "rival" for event in events))
        escaped = _arena()
        _step(escaped, 1, player=CombatInput(attack=True))
        _step(escaped, 1)
        events = _step(escaped, 1, rival=CombatInput(horizontal=-1., evade=True))
        self.assertEqual(escaped.rival.health, 100.)
        self.assertGreater(escaped.player.stunned, 0.)
        self.assertIn("damage.parried", {event.name for event in events})
        self.assertIn("attack.interrupted", {event.name for event in events})

    def test_fast_shot_resolves_first_contact(self) -> None:
        open_arena = _arena(rival_x=130.)
        events = _step(open_arena, 1, player=CombatInput(projectile=True))
        self.assertEqual(open_arena.rival.health, 85.)
        shot = next(event for event in events if event.name == "projectile.hit")
        self.assertGreater(shot.projectile, 0)
        self.assertLess(shot.position.x, open_arena.rival.position.x)
        self.assertEqual(open_arena.projectiles, [])
        blocked = _arena(rival_x=130.)
        _box(blocked.world, 98., 65., 8., 55.)
        events = _step(blocked, 1, player=CombatInput(projectile=True))
        self.assertIn("projectile.expired", {event.name for event in events})
        self.assertNotIn("projectile.hit", {event.name for event in events})
        self.assertEqual(blocked.rival.health, 100.)

    def test_duel_resolves_trade_and_freezes_at_defeat(self) -> None:
        arena = _arena(damage=200.)
        attack = CombatInput(attack=True)
        _step(arena, 1, player=attack, rival=attack)
        events = _step(arena, 2)
        self.assertEqual(arena.winner, "draw")
        self.assertEqual({event.source for event in events if event.name == "actor.defeated"}, {"hero", "rival"})
        self.assertEqual(arena.step(TICK, attack, attack), ())

    def test_ai_closes_distance_and_attacks(self) -> None:
        arena = _arena(ai=True, rival_x=190.)
        _step(arena, 160)
        self.assertLess(arena.rival.position.x, 190.)
        self.assertLess(arena.player.health, 100.)

    def test_schema_validates_links_and_optional_defaults(self) -> None:
        fighter = FighterSpec.read("duelist", {"name": "Duelist", "moves": {"cut": {"damage": 8.5}}, "combo": ["cut"]})
        self.assertEqual(fighter.moves["cut"].damage, 8.5)
        self.assertEqual(fighter.moves["cut"].kind, "melee")
        with self.assertRaisesRegex(ValueError, "unknown move"):
            FighterSpec.read("duelist", {"combo": ["absent"]})
        with self.assertRaisesRegex(ValueError, "must launch"):
            FighterSpec.read("duelist", {"moves": {"cut": {}}, "projectile": "cut"})
        with self.assertRaisesRegex(ValueError, "evadeCooldown"):
            FighterSpec.read("duelist", {"evadeCooldown": .01})

    def test_explicit_heavy_link_launches_without_horizontal_push(self) -> None:
        arena = _arena()
        spec = arena.player.spec
        launcher = MoveSpec("lift", "Lift", startup=0., knockback=0., launch_y=220., stun=.12)
        light = replace(spec.moves["strike"], links={"heavy": "lift"})
        arena.player.spec = replace(spec, moves={**spec.moves, "lift": launcher, "strike": light}, heavy="lift")

        events = _step(arena, 1, player=CombatInput(attack=True))
        events.extend(_step(arena, 1, player=CombatInput(heavy=True)))
        events.extend(_step(arena, 26))

        self.assertEqual([event.move for event in events if event.name == "attack.started"], ["strike", "lift"])
        self.assertIn("actor.launched", {event.name for event in events})
        self.assertEqual(arena.rival.position.x, 90.)
        self.assertLess(arena.rival.position.y, 80.)

    def test_three_air_followups_cap_juggle_until_landing_recovery(self) -> None:
        arena = _arena()
        spec = arena.player.spec
        launcher = MoveSpec("lift", "Lift", startup=0., active=TICK, recovery=0., knockback=0., launch_y=220.)
        followup = MoveSpec("air", "Air", startup=0., active=TICK, recovery=0., knockback=0., height=160.)
        arena.player.spec = replace(spec, moves={**spec.moves, "lift": launcher, "air": followup}, heavy="lift")

        _step(arena, 1, player=CombatInput(heavy=True))
        _step(arena, 1, player=CombatInput(jump_pressed=True, jump_held=True))
        events = _step(arena, 4, player=CombatInput(attack=True, jump_held=True))
        self.assertEqual([event.name for event in events].count("damage.dealt"), 3)
        self.assertEqual([event.name for event in events].count("juggle.denied"), 1)
        self.assertEqual(arena.rival.juggle_hits, 3)
        self.assertEqual(arena.player.combo_hits, 4)

        for _ in range(64):
            _step(arena, 1)
            if arena.rival.landing_recovery:
                break
        self.assertTrue(arena.rival.controller.grounded)
        self.assertIsNone(arena.rival.juggle_hits)
        self.assertGreater(arena.rival.landing_recovery, 0.)
        _step(arena, 32)
        self.assertEqual(arena.rival.landing_recovery, 0.)
