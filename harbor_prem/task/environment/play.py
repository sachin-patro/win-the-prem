"""The only client installed in the manager's workspace."""

import json
import sys
from urllib.request import urlopen


def play(packet=None):
    path = "observe" if packet is None else "submit"
    body = None if packet is None else json.dumps(packet).encode()
    with urlopen("http://episode:8765/" + path, body, timeout=30) as response:
        return json.load(response)


if __name__ == "__main__":
    print(json.dumps(play(json.loads(sys.argv[1]) if len(sys.argv) > 1 else None)))
