"""Command line entry points for the local simulator."""

import argparse
import json
from .football import Invalid, touchline, hold
from .match import advance, observe, score
from .scenarios import friendly, load, SIGNALS


def human(obs, default):
    print(json.dumps(obs, ensure_ascii=False))
    print("Suggested:", json.dumps(default))
    line = input("Enter accepts, h holds at a stop, or submit JSON > ").strip()
    if not line:
        return default
    if line == "h" and "stop" in obs:
        return hold(obs)
    try:
        return json.loads(line)
    except ValueError as e:
        raise Invalid("Malformed JSON") from e


def play(args):
    m = load(args.snapshot) if args.snapshot else advance(friendly(args.seed))
    start = 0
    while True:
        for e in m["events"][start:]:
            print(
                e["minute"],
                m["sides"][e["team"]]["club"],
                e["kind"],
                *(
                    f"{k}={v}"
                    for k, v in e.items()
                    if k not in ("minute", "team", "kind")
                ),
            )
        start = len(m["events"])
        if m["minute"] == 90:
            break
        obs = observe(m)
        default = touchline(obs)
        for _ in range(2):
            try:
                action = default if args.auto else human(obs, default)
                advance(m, action)
                break
            except Invalid as e:
                print(e)
        else:
            print("Using scripted fallback", default)
            advance(m, default)
    print("FT FUL %d – %d BRE" % tuple(score(m)))


def main():
    parser = argparse.ArgumentParser(description="Win the Prem • simulated data")
    commands = parser.add_subparsers(required=True)
    game = commands.add_parser("match")
    game.add_argument("--snapshot", choices=SIGNALS)
    game.add_argument("--seed", type=int, default=1)
    game.add_argument("--auto", action="store_true")
    game.set_defaults(run=play)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
