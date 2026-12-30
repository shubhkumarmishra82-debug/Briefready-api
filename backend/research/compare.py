"""Compares labels we wrote by hand with the labels the tool gives. Run: python research/compare.py

requests.csv has one request per row. Write C (Confirmed), U (Unclear) or M (Missing) in each column.
Label the rows by hand BEFORE running this, and do not change them afterwards to match the tool.
"""
import csv
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
from app.checks import read  # noqa: E402

POINTS = ["kind", "size", "date", "budget", "text", "done"]
NAMES = {"C": "Confirmed", "U": "Unclear", "M": "Missing"}


def main(path=HERE / "requests.csv"):
    rows = [r for r in csv.DictReader(open(path, encoding="utf-8-sig")) if (r["request"] or "").strip()]
    total = same = confirmed = wrong = 0
    different = []
    for n, row in enumerate(rows, 1):
        got = {p["id"]: p["label"] for p in read(row["request"])}
        for point in POINTS:
            hand = NAMES.get((row[point] or "").strip().upper()[:1])
            if not hand:
                continue
            total += 1
            same += hand == got[point]
            if got[point] == "Confirmed":
                confirmed += 1
                wrong += hand != "Confirmed"
            if hand != got[point]:
                different.append(f"Row {n}, {point}: we said {hand}, the tool said {got[point]}")
    if not total:
        print("No hand labels yet. Fill in requests.csv first.")
        return
    print(f"{len(rows)} requests, {total} labels compared")
    print(f"Same label: {same} of {total} ({same / total:.0%})")
    if confirmed:
        print(f"Wrong Confirmed labels: {wrong} of {confirmed} ({wrong / confirmed:.0%}). Our target is under 5%.")
    print(*different, sep="\n")


if __name__ == "__main__":
    main()
