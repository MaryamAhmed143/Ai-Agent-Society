"""locations.py - the map: houses, workplace, market, farm and park.

Every building has an *entrance* point. Agents walk along the main road and
then up/down to the entrance, so they never walk through walls.
"""
from dataclasses import dataclass

ROAD_Y = 316          # centre line of the main road
ROAD_HALF = 18        # half of the road thickness
MAX_HOUSES = 5        # Stage 2 layout; later stages use a bigger town


@dataclass(frozen=True)
class Place:
    key: str
    name: str
    kind: str          # "house", "work", "market", "farm", "park"
    rect: tuple        # (x, y, w, h) in world coordinates
    entrance: tuple    # (x, y) where agents stand
    shared: bool       # shared places spread agents out a little


def build_places(house_count):
    if house_count > MAX_HOUSES:
        raise ValueError(f"Stage 2 map supports at most {MAX_HOUSES} houses")
    places = {}
    for i in range(house_count):
        x, y, w, h = 24 + i * 88, 196, 76, 72
        places[f"house_{i}"] = Place(
            f"house_{i}", f"House {i + 1}", "house", (x, y, w, h),
            (x + w // 2, 290), False)
    places["work"] = Place("work", "Workplace", "work", (490, 150, 150, 118), (565, 290), True)
    places["market"] = Place("market", "Market", "market", (672, 160, 164, 108), (754, 290), True)
    places["farm"] = Place("farm", "Farm", "farm", (24, 372, 400, 236), (224, 480), True)
    places["park"] = Place("park", "Community Park", "park", (456, 372, 380, 236), (646, 430), True)
    return places


def make_path(start, target, lane_y, same_place):
    """Return a list of waypoints from start to target.

    Moving inside one place is a straight line. Otherwise the agent steps onto
    the road lane, walks along it and then steps off at the target's column.
    """
    sx, sy = start
    tx, ty = target
    if abs(sx - tx) < 1 and abs(sy - ty) < 1:
        return []
    if same_place:
        return [(tx, ty)]
    pts = []
    if abs(sy - lane_y) > 1:
        pts.append((sx, lane_y))
    if abs(sx - tx) > 1:
        pts.append((tx, lane_y))
    pts.append((tx, ty))
    return pts
