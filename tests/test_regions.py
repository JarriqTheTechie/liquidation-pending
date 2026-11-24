from collections.abc import Callable
from concurrent.futures import Executor, Future
from unittest import TestCase
from unittest.mock import Mock

import engine
from engine.collision import Bounds

from engine.example.region_workshop import RegionCourse
from engine.geometry import Position
from engine.scene import SceneObject


class Controlled(Executor):
    def __init__(self) -> None:
        self.work: list[Callable[[], None]] = []

    def submit[T, **P](self, fn: Callable[P, T], /, *args: P.args, **kwargs: P.kwargs) -> Future[T]:
        future: Future[T] = Future()
        future.set_running_or_notify_cancel()

        def complete() -> None:
            try:
                future.set_result(fn(*args, **kwargs))
            except Exception as error:
                future.set_exception(error)
        self.work.append(complete)
        return future

    def finish(self) -> None:
        while self.work:
            self.work.pop(0)()


class RegionTests(TestCase):
    def test_upload_budget_and_emitter_rollback(self) -> None:
        executor = Controlled()
        course = RegionCourse(executor)
        audio = Mock(spec=engine.Audio)
        first, second = Mock(spec=engine.SpatialVoice), Mock(spec=engine.SpatialVoice)
        audio.play_at.side_effect = [first, ValueError("bad WAV"), first, second]
        platform = course.platform()
        draw = platform.placements[0].drawable
        data = engine.RegionData(tuple(engine.RegionPlacement(str(i), draw) for i in range(3)),
                                 platform.colliders, (engine.RegionEmitter("one.wav", Position()),
                                                      engine.RegionEmitter("two.wav", Position())))
        region = engine.Region(name="audio", center=Position(), bounds=Bounds(width=2,height=2,depth=2), source=lambda: data)
        stream = engine.RegionStreamer(course.level, [region], enter_distance=1, leave_distance=2,
                                       uploads_per_tick=1, executor=executor, audio=audio)
        self.addCleanup(stream.close)
        uploaded = Mock()
        course.level.assets._stage_draw = uploaded
        stream.update(Position())
        executor.finish()
        for expected in (1, 2, 3):
            stream.update(Position())
            self.assertEqual(uploaded.call_count, expected)
            self.assertEqual(course.level.scene.entities, ())
        first.stop.assert_called_once()
        self.assertEqual(course.level.collision.registrations, ())
        stream.retry("audio")
        stream.update(Position())
        executor.finish()
        for _ in range(3):
            stream.update(Position())
        self.assertEqual(len(course.level.scene.entities), 3)
        self.assertEqual(len(course.level.collision.registrations), 1)
        course.level.scene.remove(course.level.scene.entities[0])
        course.level.collision.remove(course.level.collision.registrations[0])
        stream.update(Position(x=20))
        second.stop.assert_called_once()
        self.assertEqual(course.level.scene.entities, ())
        self.assertEqual(course.level.collision.registrations, ())

    def test_stale_completion_failure_retry_and_saved_gate(self) -> None:
        executor = Controlled()
        course = RegionCourse(executor)
        stream = course.streamer
        self.addCleanup(stream.close)
        origin, yard = Position(), Position(x=14)
        stream.update(origin)
        stream.update(yard)
        executor.finish()
        stream.update(yard)
        self.assertEqual(stream.loaded, ("yard",))
        self.assertEqual(len(course.level.collision.registrations), 1)

        def reject(group: object) -> None:
            raise ValueError("failed to initialize gate")

        stream.on_load = reject
        stream.update(origin)
        executor.finish()
        stream.update(origin)
        self.assertIn("entry", stream.errors)
        self.assertEqual(course.level.scene.entities, ())
        self.assertEqual(course.level.collision.registrations, ())
        stream.on_load = course.restore
        stream.retry("entry")
        stream.update(origin)
        executor.finish()
        stream.update(origin)
        course.raise_gate()
        stream.update(yard)
        stream.update(origin)
        executor.finish()
        stream.update(origin)
        obj = course.level.scene.get(course.level.scene.entity("entry/gate"))
        assert isinstance(obj, SceneObject) and obj.transform is not None
        self.assertEqual(obj.transform.position.y, 3)
        self.assertEqual(len(course.level.collision.registrations), 1)
