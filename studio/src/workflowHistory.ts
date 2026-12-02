import {useEffect, useLayoutEffect, useRef, useState} from "react";

type BackAction = {label: string; run: () => void | Promise<void>};
type Overlay = {label: string; dismiss: () => void};

/** The key describes a navigation step. The stored route also holds its current editing context. */
export function useWorkflowHistory<T extends {label: string}>(
  route: T, keyOf: (view: T) => string, project: string,
  restore: (view: T) => void | Promise<void>, overlay: Overlay | null,
  notify: (message: string) => void, blocked: boolean, fallback?: BackAction,
) {
  const history = useRef<T[]>([]);
  const current = useRef({project, route, key: keyOf(route)});
  const restoring = useRef<string | null>(null);
  const [previous, setPrevious] = useState("");
  useLayoutEffect(() => {
    const key = keyOf(route);
    if (project !== current.current.project) {
      history.current = [];
      restoring.current = null;
    } else if (restoring.current !== null) {
      if (restoring.current !== key) return;
      restoring.current = null;
    } else if (key !== current.current.key) {
      history.current.push(current.current.route);
      if (history.current.length > 100) history.current.shift();
    }
    current.current = {project, route, key};
    setPrevious(history.current.at(-1)?.label ?? "");
  });
  const label = blocked ? "" : overlay?.label || previous || fallback?.label || "";
  async function back() {
    if (blocked || restoring.current !== null) return;
    if (overlay) { overlay.dismiss(); return; }
    const target = history.current.pop();
    try {
      if (!target) { await fallback?.run(); return; }
      restoring.current = keyOf(target);
      await restore(target);
      setPrevious(history.current.at(-1)?.label ?? "");
    } catch (error) {
      if (target) history.current.push(target);
      restoring.current = null;
      notify(String(error));
    }
  }
  const latest = useRef({back, label, overlay});
  latest.current = {back, label, overlay};
  useEffect(() => {
    function guard() {
      if (!window.history.state?.studioBack)
        window.history.pushState({studioBack: true}, "", window.location.href);
    }
    function perform() {
      if (!latest.current.label) return;
      if (document.querySelector("[data-studio-overlay]")) {
        window.dispatchEvent(new Event("studio-dismiss-overlay"));
      } else void latest.current.back();
    }
    function pop() { guard(); perform(); }
    function key(event: KeyboardEvent) {
      if (event.defaultPrevented || event.repeat || !latest.current.label ||
          document.querySelector("[data-studio-overlay]")) return;
      if (event.key === "Escape" && document.querySelector(":popover-open")) return;
      const editing = event.target instanceof HTMLElement &&
        (event.target.matches("input,textarea,select") || event.target.isContentEditable);
      if (event.key === "BrowserBack" || (event.altKey && event.key === "ArrowLeft") ||
          (event.key === "Escape" && (latest.current.overlay || !editing))) {
        event.preventDefault();
        event.stopImmediatePropagation();
        perform();
      }
    }
    function mouse(event: MouseEvent) {
      if (event.button === 3 && latest.current.label) { event.preventDefault(); perform(); }
    }
    guard();
    window.addEventListener("popstate", pop);
    window.addEventListener("keydown", key, true);
    window.addEventListener("auxclick", mouse);
    return () => {
      window.removeEventListener("popstate", pop);
      window.removeEventListener("keydown", key, true);
      window.removeEventListener("auxclick", mouse);
    };
  }, []);
  return {label, back};
}
