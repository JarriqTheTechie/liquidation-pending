import {useEffect, useState} from "react";
import {Icon} from "./Icon";
import type {HollowmereStarter} from "./data";
import type {BuildGuide} from "./hollowmereTutorials";
import type {Workflow} from "./WorkflowShell";
import "./build-tutorial.css";

type Progress = { lesson: number; completed: number[] };

function readProgress(key: string, lessons: number): Progress {
  try {
    const saved = JSON.parse(localStorage.getItem(key) ?? "null");
    if (saved && Number.isInteger(saved.lesson) && saved.lesson >= 0 && saved.lesson < lessons &&
        Array.isArray(saved.completed)) {
      return {lesson: saved.lesson, completed: [...new Set<number>(saved.completed.filter(
        (item: number) => Number.isInteger(item) && item >= 0 && item < lessons,
      ))]};
    }
  } catch { /* Fall back to the first lesson. */ }
  return {lesson: 0, completed: []};
}

export function BuildTutorial({guide, tutorialId, path, close, openWorkflow}: {
  guide: BuildGuide; tutorialId: HollowmereStarter; path: string; close: () => void; openWorkflow: (workflow: Workflow) => void;
}) {
  const count = guide.lessons.length;
  const storageKey = "studio.tutorial:" + tutorialId + ":" + path.replaceAll("\\", "/").toLowerCase();
  const [progress, setProgress] = useState(() => readProgress(storageKey, count));
  const lesson = guide.lessons[progress.lesson];
  const completed = progress.completed.includes(progress.lesson);
  function selectLesson(lesson: number) {
    setProgress(current => ({...current, lesson}));
  }
  function toggleCompleted() {
    setProgress(current => ({...current, completed: completed
      ? current.completed.filter(index => index !== current.lesson)
      : [...current.completed, current.lesson]}));
  }
  useEffect(() => {
    try { localStorage.setItem(storageKey, JSON.stringify(progress)); } catch { /* Session progress stays available. */ }
  }, [storageKey, progress]);

  return <section className="build-tutorial" aria-label="Build tutorial">
    <header>
      <h2>Build tutorial</h2>
      <button type="button" className="iconbtn" aria-label="Close build tutorial" title="Close tutorial" onClick={close}>
        <Icon name="close" size={15}/>
      </button>
    </header>
    <div className="build-tutorial-body">
      <strong>{guide.title}</strong>
      <p>{guide.intro}</p>
      <div className="build-tutorial-progress">
        <progress value={progress.completed.length} max={count} aria-label="Tutorial progress"/>
        <span>{progress.completed.length} of {count} completed</span>
      </div>
      <label className="build-tutorial-lesson">
        <span>Lesson</span>
        <select value={progress.lesson} onChange={event => selectLesson(Number(event.currentTarget.value))}>
          {guide.lessons.map((item, index) => <option key={item.title} value={index}>{item.title}</option>)}
        </select>
      </label>
      <ol>
        {lesson.steps.map(step => <li key={step}>{step}</li>)}
      </ol>
      <button type="button" onClick={() => openWorkflow(lesson.workflow)}>
        Open {lesson.workflow === "Build" ? (tutorialId === "hollowmere-ledger" ? "World" : "Room") : lesson.workflow}
      </button>
      <div className="build-tutorial-check">
        <h3>Check your work</h3>
        <p>{lesson.check}</p>
      </div>
      {lesson.exercise && <details><summary>Optional exercise</summary><p>{lesson.exercise}</p></details>}
      <label className="build-tutorial-done">
        <input type="checkbox" checked={completed} onChange={toggleCompleted}/> Lesson complete
      </label>
      <nav aria-label="Tutorial lessons">
        <button type="button" disabled={progress.lesson === 0} onClick={() => selectLesson(progress.lesson - 1)}>Previous</button>
        <button type="button" disabled={progress.lesson === count - 1} onClick={() => selectLesson(progress.lesson + 1)}>Next</button>
      </nav>
    </div>
  </section>;
}
