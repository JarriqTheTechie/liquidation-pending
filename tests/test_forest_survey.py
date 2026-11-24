import wave
from math import atan2, degrees, hypot
from pathlib import Path
from unittest import TestCase

from engine.example.forest import forest_audio
from engine.example.forest.forest_audio import STATION_SECONDS
from engine.example.forest.landmarks import landmark_obstacles
from engine.example.forest.layout import SPAWN, STATIONS, TRAIL
from engine.example.forest.survey import Command, Survey
from engine.example.forest.terrain import height_at
from engine.example.forest.vegetation import trunk_obstacles


class SurveyTests(TestCase):
    def test_entire_trail_is_playable_and_replayable(self) -> None:
        survey = Survey((*trunk_obstacles(), *landmark_obstacles()))
        for x, z in TRAIL[1:]:
            for _ in range(220):
                dx, dz = x - survey.x, z - survey.z
                if hypot(dx, dz) < 0.18:
                    break
                turn = degrees(atan2(dx, dz)) - survey.yaw
                survey.update(1 / 30, Command(forward=1, turn=turn, run=True))
            self.assertLess(hypot(survey.x - x, survey.z - z), 0.18)
            self.assertAlmostEqual(survey.ground, height_at(survey.x, survey.z))
            target = survey.target
            if target and (x, z) == (target.x, target.z):
                # Releasing the button cancels the take. A finished take registers once.
                survey.update(0.1, Command(record=True))
                survey.update(0.1, Command())
                self.assertEqual(survey.recorded_seconds, 0.0)
                commits = sum(
                    survey.update(0.1, Command(record=True)) for _ in range(30)
                )
                self.assertEqual(commits, 1)
        self.assertEqual(survey.logged, len(STATIONS))
        self.assertIsNone(survey.target)
        survey.restart()
        self.assertEqual((survey.x, survey.z), SPAWN)
        self.assertEqual(survey.target, STATIONS[0])

    def test_trunk_stops_a_sprinter_after_frame_stall(self) -> None:
        x, z = SPAWN
        survey = Survey(((x, z + 1.5, 0.45),))
        survey.yaw = 0
        for _ in range(20):
            survey.update(2.0, Command(forward=1.0, run=True, record=True))
        self.assertGreater(survey.z, z)
        self.assertLessEqual(survey.z, z + 1.5 - 0.45 - 0.31 + 1e-7)
        self.assertEqual(survey.logged, 0)
        self.assertEqual(survey.recorded_seconds, 0)

    def test_recording_is_scoped_to_current_site_and_range(self) -> None:
        survey = Survey()
        for site in (STATIONS[2], STATIONS[0]):
            survey.x, survey.z = site.x, site.z
            survey.ground = height_at(site.x, site.z)
            survey.update(0.1, Command(record=True))
            self.assertEqual(
                survey.recorded_seconds, 0.1 if site == STATIONS[0] else 0.0
            )
        survey.x += 4.0
        survey.update(0.1, Command(record=True))
        self.assertEqual(survey.recorded_seconds, 0.0)
        self.assertEqual(len(STATION_SECONDS), len(STATIONS))

    def test_packaged_recordings_match_the_game_timers(self) -> None:
        directory = Path(forest_audio.__file__).with_name("assets")
        durations = {
            "woods.wav": forest_audio.WOODS_SECONDS,
            "recorder.wav": forest_audio.RECORDER_SECONDS,
        }
        durations.update(
            {f"station{i}.wav": seconds for i, seconds in enumerate(STATION_SECONDS, 1)}
        )
        for filename, seconds in durations.items():
            with (
                self.subTest(filename=filename),
                wave.open(str(directory / filename), "rb") as sound,
            ):
                self.assertAlmostEqual(
                    sound.getnframes() / sound.getframerate(), seconds
                )
                self.assertEqual(sound.getnchannels(), 2)
