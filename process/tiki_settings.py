"""Shared flag validation and atomic local settings for the two managed jobs."""
import json
import os
from tempfile import NamedTemporaryFile


def defaults():
    return {v: dict(rate=r, workers=3, limit=None) for v,r in (("v1",1),("v2",2))}


def validate(data):
    if type(data) is not dict or set(data) != {"v1","v2"}:
        raise ValueError
    for item in data.values():
        if type(item) is not dict or set(item) != {"rate","workers","limit"}:
            raise ValueError
        r,w,n = item["rate"],item["workers"],item["limit"]
        if type(r) not in (float,int) or not 0.01 <= r <= 100:
            raise ValueError
        if type(w) is not int or not 1 <= w <= 64:
            raise ValueError
        if n is not None and (type(n) is not int or not 1 <= n <= 600000):
            raise ValueError
    return data


def load(state):
    try:
        return validate(json.loads((state/"settings.json").read_text()))
    except FileNotFoundError:
        return defaults()


def write(state, name, data):
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=state, delete=False) as tmp:
        json.dump(data,tmp)
    os.replace(tmp.name, state/name)


def flags(version, config):
    args = [f"extract_{version}.py", "--workers", str(config["workers"]), "--rate", str(config["rate"])]
    if config["limit"] is not None:
        args += ["--limit", str(config["limit"])]
    return args
