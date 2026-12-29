"""Operator actions. Only explicit resume can reopen a completed limited run."""


def change(action, state, units, versions, ctl, load_settings):
    if action == "pause":
        (state / "paused").touch()
        ctl("stop", *units)
    elif action == "resume":
        if (state / "paused").exists():
            ctl("stop", *units)
            ctl("stop", "tiki-watch.service")
            (state / "sent").unlink(missing_ok=True)
            # Only explicit resume may reopen a completed, limited run.
            settings = load_settings(state)
            for v in versions:
                done = state / (v + ".done")
                if done.exists():
                    prior = done.read_text().strip()
                    limit = settings[v]["limit"]
                    if prior.isdecimal() and (limit is None or limit > int(prior)):
                        done.unlink()
            (state / "paused").unlink()
        ctl("start", "tiki-watch.timer", "tiki-watch.service")
