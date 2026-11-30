import {useLayoutEffect, useRef, type ReactNode} from "react";

/** A native disclosure whose view preference is local to the Studio profile. */
export function TaskDisclosure({scope, name, summary, children, defaultOpen = false, className, id}: {
  scope: string; name: string; summary?: ReactNode; children: ReactNode;
  defaultOpen?: boolean; className?: string; id?: string;
}) {
  const ref = useRef<HTMLDetailsElement>(null);
  useLayoutEffect(() => {
    const details = ref.current!;
    const format = details.closest(".app.adventure") ? "adventure" : "classic";
    const key = "studio.disclosure.v1:" + JSON.stringify([format, scope, name]);
    let stored: string | null = null;
    try { stored = localStorage.getItem(key); } catch { /* The disclosure still works without storage. */ }
    details.open = stored === null ? defaultOpen : stored === "open";
    function remember() {
      try { localStorage.setItem(key, details.open ? "open" : "closed"); } catch { /* Local preference only. */ }
    }
    details.addEventListener("toggle", remember);
    return () => details.removeEventListener("toggle", remember);
  }, [scope, name, defaultOpen]);
  return <details ref={ref} id={id} className={["task-disclosure", className].filter(Boolean).join(" ")}
    data-task-section={name}>
    <summary aria-label={name} aria-description={typeof summary==="string" || typeof summary==="number" ? String(summary) : undefined}>
      {name}{summary != null && <small>{summary}</small>}</summary>
    {children}
  </details>;
}

/** Reveal the original editable control. Opening a section does not invoke its edit handler. */
export function revealControl(element: HTMLElement | null | undefined) {
  if (!element?.isConnected) return;
  for (let parent = element.parentElement; parent; parent = parent.parentElement) {
    if (parent instanceof HTMLDetailsElement) parent.open = true;
  }
  element.focus({preventScroll:true});
  element.scrollIntoView({block:"nearest", inline:"nearest"});
}

/** A finder command can change tabs before its destination mounts or loads. */
export function revealAfterNavigation(resolve: () => HTMLElement | null | undefined) {
  const stop = new AbortController();
  const cancel = () => stop.abort();
  window.addEventListener("pointerdown", cancel, {capture:true, signal:stop.signal});
  window.addEventListener("keydown", cancel, {capture:true, signal:stop.signal});
  const deadline = performance.now() + 3000;
  function focusWhenReady() {
    if (stop.signal.aborted) return;
    const target = resolve();
    if (target?.isConnected && !target.closest("[hidden],[inert]")) {
      revealControl(target);
      stop.abort();
    } else if (performance.now() < deadline) requestAnimationFrame(focusWhenReady);
    else stop.abort();
  }
  requestAnimationFrame(focusWhenReady);
}

type TaskControl = HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement | HTMLButtonElement;

function caption(field: TaskControl) {
  const explicit = field.getAttribute("aria-label");
  if (explicit) return explicit;
  if (field instanceof HTMLButtonElement) return field.textContent?.trim() || field.title;
  const label = field.labels?.[0]?.cloneNode(true) as HTMLLabelElement | undefined;
  label?.querySelectorAll("select,input,textarea,button,small,svg").forEach(child=>child.remove());
  return label?.textContent?.trim() || field.title;
}

/** Read the controls from the active editor when the finder opens, including collapsed sections. */
export function taskCommands(root: HTMLElement, workflow: string) {
  const result = [];
  for (const section of root.querySelectorAll<HTMLDetailsElement>("details[data-task-section]")) {
    if (section.closest("[hidden],[inert]")) continue;
    let outer = section;
    for (let p = section.parentElement; p; p = p.parentElement) {
      if (p instanceof HTMLDetailsElement && !p.open) outer = p;
    }
    if (!outer.getClientRects().length) continue;
    const summary = section.querySelector<HTMLElement>(":scope > summary");
    if (!summary) continue;
    const name = section.dataset.taskSection!;
    const group = workflow + " · " + name;
    result.push({id:"disclosure-" + result.length, label:name, group:workflow, keywords:"advanced settings", run:()=>{
      section.open = true;
      revealControl(summary);
    }});
    for (const field of section.querySelectorAll<TaskControl>(
      "input:not([type=hidden]),select,textarea,button",
    )) {
      if (field.disabled || field.closest("[hidden],[inert]") || field.closest("[data-task-section]") !== section) continue;
      const label = caption(field);
      if (label) result.push({id:"disclosure-field-" + result.length, label, group, run:()=>revealControl(field)});
    }
  }
  return result;
}
