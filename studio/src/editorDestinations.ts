import {useState} from "react";
import {focusFloatingDock} from "./FloatingDock";

export const panelLabels = {
  hud: "HUD (Game Interface)",
  rendering: "Lighting & Particles",
  shaders: "Effects & Shaders",
  "game-scenes": "Multi-Game Links",
} as const;
export type EditorPanel = keyof typeof panelLabels;
export type MapName = "Room" | "World";

export function useEditorPanel() {
  const [panel, setPanel] = useState<EditorPanel>();
  function openPanel(next: EditorPanel) {
    if (!focusFloatingDock(next)) setPanel(next);
  }
  return {panel, setPanel, openPanel};
}

export function panelCommands(open: (panel:EditorPanel)=>void, mapName: MapName) {
  return (Object.keys(panelLabels) as EditorPanel[]).map(id=>({
    id:"open-panel-"+id, label:panelLabels[id], group:id==="hud"?"Gameplay":mapName,
    keywords:{hud:"HUD health counter interface project assets", rendering:"rendering lights particles project assets",
      shaders:"shaders materials effects project assets", "game-scenes":"game scenes catalog linked games portals"}[id],
    run:()=>open(id),
  }));
}
