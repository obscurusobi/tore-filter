"""Archiv von https://dunkapi.com/data/player-props"""
import os
import json
from urllib.request import Request, urlopen
from pathlib import Path
from datetime import datetime, timedelta


def hole(tool, **params):
    req = Request("https://mcp.dunkapi.com/v1/" + tool, json.dumps(params).encode(),
                  {"Content-Type": "application/json", "x-api-key": os.environ["DUNKAPI_KEY"]})
    with urlopen(req, timeout=50) as r:
        print(tool, r.headers.get("X-Credits-Used"), r.headers.get("X-Credits-Remaining"))
        return json.load(r)["data"]


if __name__ == "__main__":
    spiel = "401937105"
    preis = hole("get_player_props", game_id=spiel, estimate_only=True)
    if preis["credits"] <= 20:
        daten = hole("get_player_props", game_id=spiel, limit=2000)
        Path("probe.json").write_text(json.dumps(daten))
