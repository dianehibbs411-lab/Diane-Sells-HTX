"""If Santa had to buy a house in Houston: carousel clips + reel.
Usage: python3 santa.py <src_dir> <out_dir>
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from reelkit import render, BOLD, SEMI

TITLE = ("title", "If Santa had to buy a house in Houston", "Santa is house hunting, but every neighborhood presents a different problem.")
STOPS = [
    ("riveroaks", "River Oaks", "Mrs. Claus loves it. Santa needs a second job."),
    ("woodlands", "The Woodlands", "Perfect North Pole vibes. HOA says no reindeer."),
    ("kingwood", "Kingwood", "The reindeer feel right at home."),
    ("katy", "Katy", "Plenty of room for the elves. Nobody wants the commute."),
    ("heights", "The Heights", "Chimney included. Parking for nine reindeer? Absolutely not."),
    ("montrose", "Montrose", "Nobody even questions the outfit."),
    ("cypress", "Cypress", "The workshop is bigger than his current house."),
    ("downtown", "Downtown", "Rooftop access is excellent."),
]


def blocks(head, sub, title=False):
    return [(head, 80 if title else 96, BOLD), (sub, 50 if title else 58, SEMI)]


def main(src, out):
    os.makedirs(os.path.join(out, "carousel"), exist_ok=True)
    p = lambda slot: os.path.join(src, slot + ".jpg")
    # Carousel: one 5-second 4:5 clip per slide
    items = [TITLE] + STOPS
    for i, (slot, head, sub) in enumerate(items, 1):
        name = f"{i:02d}-{slot}.mp4"
        render([(p(slot), 5.0, blocks(head, sub, slot == "title"))], os.path.join(out, "carousel", name), "carousel")
        print("carousel", name)
    # Reel: 9:16, title 2.2s, each stop 1.8s, last one held longer
    shots = [(p("title"), 2.2, blocks(TITLE[1], TITLE[2], True))]
    for j, (slot, head, sub) in enumerate(STOPS):
        shots.append((p(slot), 2.6 if j == len(STOPS) - 1 else 1.8, blocks(head, sub)))
    render(shots, os.path.join(out, "santa-house-hunt-reel.mp4"), "reel")
    print("reel done")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
