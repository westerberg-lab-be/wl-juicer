"""Check the form of hardware/fast/signals.csv.

It can't tell whether a state is really safe. It finds empty cells, sheets that
don't exist, signals that don't cross a sheet, double names, and open points
that signals.md doesn't explain. `--selftest` plants one fault of each kind.
"""
import copy, csv, pathlib, re, sys

HERE = pathlib.Path(__file__).resolve().parent.parent
SUPPLY = ["no_9V", "no_5V", "no_3V3", "no_motor_rail"]


def faults(rows, text):
    out, seen = [], set()
    known = set(re.findall(r"^\| (F\d+) \|", text, re.M))
    for row in rows:
        name = row["signal"]
        for key, cell in row.items():
            if not (cell or "").strip():
                out.append(f"{name}: {key} is empty")
        for one in name.split(", "):
            if one in seen:
                out.append(f"{one}: listed twice")
            seen.add(one)
        to = [s.strip() for s in row["to_sheet"].split(",")]
        for sheet in [row["from_sheet"], *to]:
            if sheet not in map(str, range(11)):
                out.append(f"{name}: no sheet {sheet!r}")
        if row["from_sheet"] in to:
            out.append(f"{name}: doesn't cross a sheet")
        for key in SUPPLY:
            if not re.match(r"(safe|F\d+): \S", row[key] or ""):
                out.append(f"{name}: {key} is neither safe nor an open point")
        for point in re.findall(r"\bF\d+\b", " ".join(row.values())):
            if point not in known:
                out.append(f"{name}: {point} isn't explained in signals.md")
    return out


def selftest(rows, text):
    plants = [("no_5V", ""), ("no_9V", "unknown"), ("to_sheet", "11"),
              ("to_sheet", rows[0]["from_sheet"]), ("signal", rows[1]["signal"]),
              ("no_3V3", "F99: nobody explains this")]
    missed = []
    for key, value in plants:
        bad = copy.deepcopy(rows)
        bad[0][key] = value
        if not faults(bad, text):
            missed.append((key, value))
    return missed


if __name__ == "__main__":
    with open(HERE / "signals.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    text = (HERE / "signals.md").read_text()
    found = faults(rows, text)
    if "--selftest" in sys.argv:
        found += [f"planted fault not found: {m}" for m in selftest(rows, text)]
    names = sum(len(r["signal"].split(", ")) for r in rows)
    open_ = [r["signal"] for r in rows if any(r[k].startswith("F") for k in SUPPLY + ["blank_chip"])]
    print("\n".join(found) or f"{names} signals in {len(rows)} rows, form in order")
    print("With an open point:", "; ".join(open_))
    sys.exit(bool(found))
