"""Public, manager-relative summaries of a completed fixture."""

from copy import deepcopy


def full_time(week, game, match):
    team = match["managed"]
    us, them = match["sides"][team], match["sides"][1 - team]
    opening = game["starting"][team]
    players = {
        pid: dict(id=pid, minutes=minutes, shots=0, goals=0, xg=0, yellow=0, red=0)
        for pid, minutes in us["played"].items()
        if minutes
    }
    events = []
    for event in game["events"]:
        kind = event["kind"]
        if kind in ("progress", "turnover"):
            continue
        # Publish chances and incidents, never the opponent's lineup or medical data.
        fields = [
            "minute",
            "team",
            "kind",
            "route",
            "counter",
            "xg",
            "outcome",
            "second",
            "lane",
            "plan",
        ]
        if event["team"] == team:
            fields.extend(("player", "weeks", "subs", "vacant", "slots"))
            if kind == "shot":
                player = players[event["player"]]
                player["shots"] += 1
                player["goals"] += event["outcome"] == "goal"
                player["xg"] = round(player["xg"] + event["xg"], 3)
            elif kind in ("yellow", "red"):
                players[event["player"]][kind] += 1
        public = {key: event[key] for key in fields if key in event}
        if "subs" in event and event["team"] != team:
            public["sub_count"] = len(event["subs"])
        events.append(public)

    return deepcopy(
        dict(
            phase="full_time",
            minute=90,
            week=week,
            fixture=game["id"],
            club=us["club"],
            opponent=them["club"],
            home=team == 0,
            team=team,
            score=[game["score"][team], game["score"][1 - team]],
            totals=dict(us=game["stats"][team], them=game["stats"][1 - team]),
            starting={k: opening[k] for k in ("xi", "plan", "slots") if k in opening},
            players=list(players.values()),
            events=events,
        )
    )
