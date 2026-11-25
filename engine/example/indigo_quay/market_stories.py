"""People met on Ren's round and the goods that travel through the market."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Stop:
    person: str
    prompt: str
    lines: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Errand:
    title: str
    stops: tuple[Stop, ...]


ERRANDS = (
    Errand(
        "The first crossing",
        (
            Stop(
                "sota",
                "Ask about the ferry basket",
                (
                    "Ren! There you are. Breakfast is still rolling around this basket.",
                    "Ume can wrap it tight. Bring it past Mio's stall for a peach before the boat goes.",
                ),
            ),
            Stop(
                "ume",
                "Wrap Sota's ferry basket",
                (
                    "You brought the green basket. Here, see how the cloth corners tuck together?",
                    "A good ferry hand keeps his passengers and their lunches upright.",
                ),
            ),
            Stop(
                "mio",
                "Choose a peach for the deckhand",
                (
                    "Sota always asks for the bruised ones, says they taste sweeter.",
                    "Put this good one underneath. He'll find it halfway across.",
                ),
            ),
            Stop(
                "sota",
                "Hand the basket to Sota",
                ("No ferry captain in the city eats better than this. Thanks, Ren.",),
            ),
        ),
    ),
    Errand(
        "The scale weights",
        (
            Stop(
                "mio",
                "Hear Mio's complaint",
                (
                    "A child asked for four plums. My balance said three. I gave him five.",
                    "Please take this brass weight to Gen at the scales. Find the green canopy up the lane.",
                ),
            ),
            Stop(
                "gen",
                "Have Gen check the brass weight",
                (
                    "Wrong stamp. This one's for ferries weighing fish, not fruit.",
                    "I know that punch mark. Sota should have Mio's little weight by the water.",
                ),
            ),
            Stop(
                "sota",
                "Exchange the ferry weight",
                (
                    "That explains some very heavy mackerel. Here's the plum weight.",
                    "Tell Mio the first fish off tomorrow's boat is hers.",
                ),
            ),
            Stop(
                "mio",
                "Return Mio's plum weight",
                (
                    "Perfect. Four plums weigh four plums again. That little customer will be pleased.",
                ),
            ),
        ),
    ),
    Errand(
        "An indigo promise",
        (
            Stop(
                "nami",
                "Inspect Nami's bolt of cloth",
                (
                    "Blue changes when you bring it under a red awning. Aya can always tell the true shade.",
                    "Take her this swatch. Ask which cloth she wants across her doorway.",
                ),
            ),
            Stop(
                "aya",
                "Show Aya the blue swatch",
                (
                    "The dark one. I used to stand beneath a piece just like it with my mother.",
                    "Ume kept the original pattern. Ask at her flower counter down the lane.",
                ),
            ),
            Stop(
                "ume",
                "Find the old wave pattern",
                (
                    "Two lines for water and one for a boat. I cut this block forty summers ago.",
                    "Bring the rubbing to Nami. She'll have a good use for it.",
                ),
            ),
            Stop(
                "nami",
                "Give Nami the wave rubbing",
                (
                    "The little boat goes against the tide. I'll leave it just that way.",
                ),
            ),
        ),
    ),
    Errand(
        "The missing boat",
        (
            Stop(
                "kai",
                "Help Kai trace a delivery",
                (
                    "The customs book says an empty boat came in. I saw it come past loaded to the rail.",
                    "Find Sota at the landing. I need the passenger tally before I blame the wrong crew.",
                ),
            ),
            Stop(
                "sota",
                "Collect the deck tally",
                (
                    "No cargo sold. Every crate was moved off to make room for a family with a sick child.",
                    "Take my tally up to Iori in the square. She keeps the blue book.",
                ),
            ),
            Stop(
                "iori",
                "Correct the customs book",
                (
                    "Passenger relief. It's right here, written across the wrong column.",
                    "Take Kai this counterfoil. One captain's good name is worth a quick walk.",
                ),
            ),
            Stop(
                "kai",
                "Bring Kai the counterfoil",
                ("Straight as a mooring line. That captain can dock here any day.",),
            ),
        ),
    ),
    Errand(
        "A stall for tomorrow",
        (
            Stop(
                "iori",
                "Help organize the repairs",
                (
                    "Everyone wants to help Aya. Trouble is, we've got twelve hammers and no canvas.",
                    "Ask Nami which roll she can spare, then get Gen to spare two new hooks.",
                ),
            ),
            Stop(
                "nami",
                "Pick out a spare awning",
                ("Take the short blue one. She's earned a little shade.",),
            ),
            Stop(
                "gen",
                "Find two canopy hooks",
                (
                    "These came from the first stand I built. They still have a few summers in them.",
                ),
            ),
            Stop(
                "aya",
                "Deliver the awning and hooks",
                (
                    "Canvas from Nami, hooks from Gen. And you carrying everyone back and forth.",
                    "I'll leave your ferry jacket a place on the peg.",
                ),
            ),
        ),
    ),
)
