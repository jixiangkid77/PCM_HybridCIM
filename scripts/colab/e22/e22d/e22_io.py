"""Result files of E22: one JSON line per evaluation, appended as soon as it is done, so that an
interrupted run resumes where it stopped."""
import base64
import json
import os

import numpy as np


def pack_hits(hits):
    return base64.b64encode(np.packbits(np.asarray(hits, bool)).tobytes()).decode("ascii")


def unpack_hits(s, n):
    return np.unpackbits(np.frombuffer(base64.b64decode(s), np.uint8))[:n].astype(bool)


def load_rows(path):
    rows = []
    if os.path.exists(path):
        with open(path) as f:
            for ln in f:
                ln = ln.strip()
                if ln:
                    try:
                        rows.append(json.loads(ln))
                    except json.JSONDecodeError:
                        pass          # a line cut by an interruption; it is redone
    return rows


def done_keys(rows):
    return {(r["cond"], r["seed"], r["t"], r["arm"]) for r in rows if r.get("kind") == "eval"}


def append_row(path, row):
    # a line cut by an interruption has no newline; start the new record on a line of its own
    lead = ""
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, "rb") as f:
            f.seek(-1, os.SEEK_END)
            lead = "" if f.read(1) == b"\n" else "\n"
    with open(path, "a") as f:
        f.write(lead + json.dumps(row) + "\n")
        f.flush()
        os.fsync(f.fileno())


def check_meta(path, meta):
    """The first line of a result file holds the settings it was made with; a resumed run must
    use the same settings."""
    rows = load_rows(path)
    heads = [r for r in rows if r.get("kind") == "meta"]
    if not heads:
        append_row(path, dict(kind="meta", **meta))
        return
    old = heads[0]
    for k, v in meta.items():
        if k in ("started", "device", "torch", "python") or k not in old:
            continue
        if old[k] != v:
            raise SystemExit(f"{path} was made with {k}={old[k]}, this run has {k}={v}; "
                             f"use another output file")
