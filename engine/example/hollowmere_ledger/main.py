"""Launch The Hollowmere Ledger and drive its authored sprite clips."""

from pathlib import Path

from engine import Sprite
from engine.adventure_view import AdventureView, launch


class LedgerView(AdventureView):
    def _world(self, objective):
        super()._world(objective)
        if not self.game.spatial or "player" not in self.game.spatial.branches:
            return
        for actor, _, _ in self.game.spatial.branches["player"]:
            if isinstance(actor, Sprite) and {"idle", "walk"} <= actor.clips.keys():
                actor.play("walk" if self.game.state["speed"] > 5 else "idle")

    def update_view(self):
        super().update_view()
        notes = next((screen for screen in self.game.campaign.data.get("screens", ())
                      if screen["id"] == "field-notes" and screen["kind"] == "hud"), None)
        if not notes:
            return
        game = self.game
        mission = game.tables["missions"].get(game.state["activeMission"], {})
        inventory = [game.tables["items"][item]["name"] for item, count in game.state["inventory"].items() if count]
        values = {"mission": mission.get("name", "Explore"), "inventory": ", ".join(inventory) or "Empty"}
        canvas = self.canvas
        x, y, width = notes["x"], notes["y"], notes["width"]
        canvas.rect("field-notes", x, y, width, notes["height"], notes["background"], .92)
        canvas.text("field-title", notes["name"], x + 12, y + 12, 19, notes["accent"], width - 24)
        for index, field in enumerate(notes.get("fields", ())):
            value = values.get(field["binding"], game.state.get(field["binding"], ""))
            canvas.text(f"field-{index}", f"{field['label']}  {value}", x + 12, y + 40 + index * 21,
                        15, notes["accent"], width - 24)


if __name__ == "__main__":
    launch(Path(__file__).resolve().parent, view=LedgerView)
