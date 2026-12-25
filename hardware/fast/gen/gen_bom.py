"""Parts list of the board from the netlist: kicad/bom.csv, one line per order number and footprint. With --stock it asks DigiKey and Farnell
(keys from the environment) and writes kicad/stock.csv: number, stock, date, for board and off-board parts. Single prices go to the file named by
--prices, outside the repository, which is public. Without --stock it checks: every fitted part has an order number, kicad-happy counts the same,
every line has a stock reading, enough for 5 juicers. Orders nothing."""
import csv
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

FAST = Path(__file__).resolve().parents[1]
K = FAST / "kicad"
JUICERS = 5                                  # stock must last for so many
FARNELL = {"STM32G081RBT6": "2980913"}       # not at DigiKey
LOW = {"DSTCP-RSTADPTN": "enough for two juicers; the same cap in stainless steel is DSTCP-RSTADPTS"}
BY_HAND = {"IXTH75N10L2", "IRLZ44NPBF"}      # on the heat bracket: soldered after the bracket is screwed on
SEATED = {"HFBR-1414TZ", "HFBR-2412TZ"}      # faces held in one plane while soldered, as in the slow design
SMALL = ("order", "refs", "per_board", "value", "footprint", "maker", "supplier", "supplier_number", "mounting", "note")


def key(r):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", r)]


def parts():
    """ref -> fields, from KiCad's own export."""
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["kicad-cli", "sch", "export", "bom", "--fields", "Reference,Value,Footprint,Manufacturer,MPN,Supplier PN,${DNP}", "--labels",
                        "ref,value,footprint,maker,order,number,dnp", "--group-by", "", "-o", f"{d}/b.csv", K / "fast.kicad_sch"], check=True, capture_output=True)
        return {r["ref"]: r for r in csv.DictReader(open(f"{d}/b.csv", newline=""))}


def lines(every):
    groups = {}
    for ref, p in every.items():
        if p["footprint"].startswith("MountingHole"):
            continue
        groups.setdefault((p["order"], p["footprint"], bool(p["dnp"])), []).append(ref)
    out = []
    for (order, fp, dnp), refs in groups.items():
        p = every[refs[0]]
        farnell = FARNELL.get(order)
        hole = re.search(r"THT|Vertical|TerminalBlock|JST|Fuse|HFBR|PinHeader|Keystone|Encoder", fp) and "SMD" not in fp
        how = "not fitted" if dnp else "by hand, with the heat bracket" if order in BY_HAND else "through hole, faces seated" if order in SEATED else "through hole" if hole else "surface"
        out.append({"order": order, "refs": " ".join(sorted(refs, key=key)), "per_board": 0 if dnp else len(refs), "value": " / ".join(sorted({every[r]["value"] for r in refs})),
                    "footprint": fp, "maker": p["maker"], "supplier": "" if dnp else "Farnell" if farnell else "DigiKey", "supplier_number": "" if dnp else farnell or p["number"],
                    "mounting": how, "note": "wire link instead of the phase fuse, for the bench" if dnp and order == "none" else ""})
    return sorted(out, key=lambda r: key(r["refs"].split()[0]))


def off_board():
    return list(csv.DictReader(open(K / "off-board.csv", newline="")))


def wanted(bom, off):
    """(supplier, number) -> pieces for one juicer."""
    w = {}
    for r in [(x["supplier"], x["supplier_number"], int(x["per_board"])) for x in bom] + [(x["supplier"], x["supplier_number"], int(x["per_juicer"])) for x in off]:
        if r[1]:
            w[r[:2]] = w.get(r[:2], 0) + r[2]
    return w


def faults(every, bom, off, stock, happy):
    out = [f"{r}: no {f}" for r, p in every.items() if not p["dnp"] and not p["footprint"].startswith("MountingHole") for f in ("order", "maker", "number") if p[f] in ("", "none")]
    fitted, tests = sum(r["per_board"] for r in bom), sum(r["per_board"] for r in bom if r["footprint"].startswith("TestPoint"))
    if happy != fitted - tests:
        out.append(f"kicad-happy counts {happy} parts without test posts, this list {fitted - tests}")
    seen = {(s["supplier"], s["number"]): s for s in stock}
    for (sup, num), n in wanted(bom, off).items():
        s = seen.get((sup, num))
        if not s:
            out.append(f"{sup} {num}: no stock reading")
        elif int(s["stock"]) < (n if s["order"] in LOW else JUICERS * n):
            out.append(f"{sup} {num} {s['order']}: {s['stock']} in stock, {JUICERS} juicers need {JUICERS * n}")
        elif s["status"] not in ("Active", "STOCKED", "DIRECT_SHIP"):
            out.append(f"{sup} {num} {s['order']}: {s['status']}")
    names = {(r["supplier"], r["supplier_number"]): r.get("order") or r.get("order_number") for r in [*bom, *off] if r["supplier_number"]}
    out += [f"{a} {b} is {seen[a, b]['order']}, the list says {n}" for (a, b), n in names.items() if (a, b) in seen and seen[a, b]["order"].replace("-TR", "") != n.replace("-TR", "")]
    return out


def happy():
    """Fitted parts as kicad-happy's bom_manager counts them; None if it isn't installed."""
    tool = sorted(Path.home().glob(".claude/plugins/cache/kicad-happy/kicad-happy/*/skills/bom/scripts/bom_manager.py"))
    if not tool:
        return None
    d = json.loads(subprocess.run([sys.executable, tool[-1], "analyze", K / "fast.kicad_sch", "--json", "--recursive"], check=True, capture_output=True).stdout)
    return d["stats"]["active_components"]


def ask(numbers):
    e, get = os.environ, lambda r: json.load(urllib.request.urlopen(r, timeout=30))
    body = urllib.parse.urlencode({"client_id": e["DIGIKEY_CLIENT_ID"], "client_secret": e["DIGIKEY_CLIENT_SECRET"], "grant_type": "client_credentials"}).encode()
    token = get(urllib.request.Request("https://api.digikey.com/v1/oauth2/token", body))["access_token"]
    head = {"X-DIGIKEY-Client-Id": e["DIGIKEY_CLIENT_ID"], "Authorization": "Bearer " + token, "X-DIGIKEY-Locale-Site": "DE", "X-DIGIKEY-Locale-Currency": "EUR", "X-DIGIKEY-Locale-Language": "en"}
    stock, prices, today = [], {}, datetime.date.today().isoformat()
    for sup, num in numbers:
        if sup == "DigiKey":
            q = get(urllib.request.Request(f"https://api.digikey.com/products/v4/search/{urllib.parse.quote(num, safe='')}/productdetails", headers=head))["Product"]
            v = next(v for v in q["ProductVariations"] if v["DigiKeyProductNumber"] == num)
            row, price = (q["ManufacturerProductNumber"], q["QuantityAvailable"], q["ProductStatus"]["Status"]), [(b["BreakQuantity"], b["UnitPrice"]) for b in v["StandardPricing"]]
        elif sup == "Farnell":
            a = {"term": "id:" + num, "storeInfo.id": "de.farnell.com", "resultsSettings.offset": 0, "resultsSettings.numberOfResults": 1, "resultsSettings.responseGroup": "large",
                 "callInfo.responseDataFormat": "JSON", "callInfo.apiKey": e["ELEMENT14_API_KEY"]}
            q = get("https://api.element14.com/catalog/products?" + urllib.parse.urlencode(a))["premierFarnellPartNumberReturn"]["products"][0]
            row, price = (q["translatedManufacturerPartNumber"], q["stock"]["level"], q["productStatus"]), [(b["from"], b["cost"]) for b in q["prices"]]
        else:
            continue
        stock.append(dict(zip(("supplier", "number", "order", "stock", "status", "read"), (sup, num, *row, today))))
        prices[f"{sup} {num}"] = price
        time.sleep(.4)
    return stock, prices


def cost(rows, prices):
    """EUR without VAT for one juicer: whole strips, price at the quantity taken."""
    total = 0
    for sup, num, n in rows:
        p = prices.get(f"{sup} {num}")
        if p and n:
            n = max(n, p[0][0])
            total += n * [c for q, c in p if q <= n][-1]
    return total


def main():
    every, off = parts(), off_board()
    bom = lines(every)
    with open(K / "bom.csv", "w", newline="") as f:
        w = csv.DictWriter(f, SMALL, lineterminator="\n")
        w.writeheader()
        w.writerows(bom)
    if "--stock" in sys.argv:
        stock, prices = ask(wanted(bom, off))
        with open(K / "stock.csv", "w", newline="") as f:
            w = csv.DictWriter(f, stock[0], lineterminator="\n")
            w.writeheader()
            w.writerows(stock)
        if "--prices" in sys.argv:
            Path(sys.argv[sys.argv.index("--prices") + 1]).write_text(json.dumps(prices, indent=1))
        a = cost([(r["supplier"], r["supplier_number"], r["per_board"]) for r in bom], prices)
        b = cost([(r["supplier"], r["supplier_number"], int(r["per_juicer"])) for r in off], prices)
        print(f"one juicer, EUR without VAT: {a:.0f} on the board, {b:.0f} off the board, as far as listed at DigiKey and Farnell")
    stock = list(csv.DictReader(open(K / "stock.csv", newline="")))
    n = happy()
    count = n if n is not None else sum(r["per_board"] for r in bom if not r["footprint"].startswith("TestPoint"))
    out = faults(every, bom, off, stock, count)
    print(*out, sep="\n")
    print(f"{len(bom)} lines, {sum(r['per_board'] for r in bom)} parts on the board; {len(off)} lines off the board; {len(out)} findings; kicad-happy {'agrees' if n is not None and not any('kicad-happy' in x for x in out) else 'not installed' if n is None else 'differs'}")
    if "--selftest" in sys.argv:
        one = next(r for r in every if every[r]["order"] == "INA180A2IDBVR")
        edit = lambda t, i, **c: [r | c if k == i else r for k, r in enumerate(t)]  # noqa: E731
        plants = [("a part without order number", faults(every | {one: every[one] | {"order": ""}}, bom, off, stock, count), f"{one}: no order"),
                  ("a part missing in the list", faults(every, [r for r in bom if r["order"] != "INA180A2IDBVR"], off, stock, count), "kicad-happy counts"),
                  ("a line without stock reading", faults(every, bom, off, stock[1:], count), "no stock reading"),
                  ("a part sold out", faults(every, bom, off, edit(stock, 5, stock="0"), count), "0 in stock"),
                  ("a part no longer made", faults(every, bom, off, edit(stock, 5, status="Obsolete"), count), "Obsolete"),
                  ("a wrong supplier number", faults(every, bom, off, edit(stock, 5, order="XYZ"), count), "is XYZ, the list says")]
        found = [any(w in x and x not in out for x in got) for _, got, w in plants]
        for (name, _, _), ok in zip(plants, found):
            print("  found " if ok else "  NOT found", name)
        print(f"{sum(found)} of {len(found)} planted faults found")
        return bool(out) or not all(found)
    return bool(out)


if __name__ == "__main__":
    sys.exit(main())
