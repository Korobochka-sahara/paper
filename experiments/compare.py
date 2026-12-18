"""Вывести медианную пропускную способность и задержку для экспериментов"""
import argparse
import csv
from collections import defaultdict
from statistics import median

from experiments.load import DATABASES, OPERATIONS


def compare(rows):
    groups = defaultdict(dict)
    runs = set()
    configs = set()
    for row in rows:
        runs.add(int(row["run"]))
        configs.add(tuple(row[k] for k in ("houses", "products", "warmup", "requests")))
        group = groups[int(row["clients"]), row["operation"]]
        key = row["db"], int(row["run"])
        if key in group:
            raise ValueError(f"Duplicate sample {key}")
        group[key] = row
    if len(configs) != 1:
        raise ValueError("Empty CSV or different workloads")

    print("clients operation       highest RPS          lowest p95 (ms)")
    for clients in sorted({c for c, _ in groups}):
        for op in OPERATIONS:
            group = groups[clients, op]
            prefix = f"{clients:7} {op:15}"
            if (any((db, run) not in group for db in DATABASES for run in range(1, max(runs)+1))
                    or any(r["error"] or int(r["errors"]) for r in group.values())):
                print(prefix, "incomplete or failed")
                continue

            def scores(metric):
                return {db: median(float(group[db, run][metric]) for run in runs)
                        for db in DATABASES}

            rps, p95 = scores("rps"), scores("p95_ms")
            fastest = max(rps, key=rps.get)
            lowest = min(p95, key=p95.get)
            print(prefix, f"{fastest:8} {rps[fastest]:9.2f}   {lowest:8} {p95[lowest]:9.2f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file")
    with open(parser.parse_args().csv_file, encoding="utf-8-sig", newline="") as file:
        compare(csv.DictReader(file))
