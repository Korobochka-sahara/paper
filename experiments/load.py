"""Сравнение разных хранилищ одним HTTP API"""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from pathlib import Path
from statistics import mean, median
from threading import Barrier
from time import perf_counter

import httpx

from experiments.run import auth, decimal, expect, request
from experiments.sandbox import api, clean

DATABASES = ("postgres", "sqlite", "mongo", "neo4j")
OPERATIONS = ("product", "search", "members", "inventory", "low_stock",
              "write_separate", "write_shared", "mixed")


def credentials(i):
    return dict(email=f"user{i}@example.com", password="LoadTest-12345")


def seed(client, houses, count):
    homes = []
    for i in range(houses):
        request(client, "POST", "/auth/register", 201, json=dict(credentials(i), username=f"User{i}"))
        headers = auth(request(client, "POST", "/auth/login", 200, json=credentials(i)))
        house = request(client, "POST", "/households", 201, headers=headers, json={"name": f"Дом {i}"})
        homes.append((f"/households/{house['id']}", headers))

    products = []
    for i in range(count):
        if i and i % 1000 == 0:
            print(f"Seeded {i}/{count}", flush=True)
        data = dict(name=f"Молоко {i:06}", brand=f"Brand{i % 10}", barcode=f"load-{i}",
                    category="dairy", unit="pcs")
        products.append(request(client, "POST", "/products", 201, headers=homes[0][1], json=data))
    for base, headers in homes:
        for product in products[:10]:
            item = dict(product_id=product["id"], quantity="1")
            request(client, "POST", base + "/inventory", 201, headers=headers, json=item)
        request(client, "POST", base + "/tracked-products", 201, headers=headers,
                json=dict(product_id=products[1]["id"], minimum_quantity="2"))
    return homes, products


def measure(workers, count, call):
    gate = Barrier(workers + 1, timeout=30)

    def worker(index):
        samples, failures = [], []
        gate.wait()
        for i in range(index, count, workers):
            start = perf_counter()
            try:
                call(i)
            except (RuntimeError, httpx.HTTPError, ValueError, KeyError) as exc:
                failures.append((i, str(exc) or type(exc).__name__))
            else:
                samples.append((perf_counter() - start) * 1000)
        return samples, failures

    with ThreadPoolExecutor(workers) as pool:
        tasks = [pool.submit(worker, i) for i in range(workers)]
        start = perf_counter()
        gate.wait()
        results = [task.result() for task in tasks]
        seconds = perf_counter() - start
    times = sorted(t for samples, _ in results for t in samples)
    errors = [e for _, failures in results for e in failures]
    return dict(requests=count, errors=len(errors), seconds=round(seconds, 5),
                rps=round(len(times) / seconds, 2),
                mean_ms=round(mean(times), 3) if times else None,
                p50_ms=round(median(times), 3) if times else None,
                p95_ms=round(times[ceil(.95 * len(times)) - 1], 3) if times else None,
                error=errors[0][1] if errors else ""), {i for i, _ in errors}


def benchmark(client, args):
    logged_in = perf_counter()
    homes, products = seed(client, args.houses, args.products)
    stock_id = products[0]["id"]
    expected = [1] * len(homes)

    def execute(op, i):
        if op == "mixed":
            op = ("inventory", "product", "low_stock", "members", "write_separate")[i % 5]
        index = 0 if op == "write_shared" else i % len(homes)
        base, headers = homes[index]
        product = products[i % len(products)]
        if op == "product":
            row = request(client, "GET", f"/products/{product['id']}", 200)
            expect(row == product, "Product mismatch")
        elif op == "search":
            rows = request(client, "GET", "/products/search", 200, params={"q": product["name"]})
            expect(any(r["id"] == product["id"] for r in rows), "Missing match")
        elif op.startswith("write"):
            request(client, "POST", base + "/inventory", 201, headers=headers,
                    json=dict(product_id=stock_id, quantity="1"))
        else:
            path = "tracked-products/low-stock" if op == "low_stock" else op
            rows = request(client, "GET", f"{base}/{path}", 200, headers=headers)
            expect(len(rows) == (min(10, len(products)) if op == "inventory" else 1), op)

    def account(op, count, failed=()):
        for i in range(count):
            if i in failed:
                continue
            if op == "write_shared":
                expected[0] += 1
            elif op == "write_separate" or (op == "mixed" and i % 5 == 4):
                expected[i % len(homes)] += 1

    def verify():
        observed = []
        mismatches = []
        for (base, headers), amount in zip(homes, expected):
            row = request(client, "GET", f"{base}/inventory/{stock_id}", 200, headers=headers)
            observed.append(decimal(row["quantity"]))
            if observed[-1] != amount:
                mismatches.append(f"{base}: expected {amount}, got {row['quantity']}")
        expected[:] = observed
        return "; ".join(mismatches)

    for workers in args.clients:
        for op in OPERATIONS:
            if perf_counter() - logged_in > 2400:
                logged_in = perf_counter()
                for i, (_, headers) in enumerate(homes):
                    headers.update(auth(request(client, "POST", "/auth/login", 200, json=credentials(i))))
            for i in range(args.warmup):
                execute(op, i)
            result, failed = measure(workers, args.requests, lambda i: execute(op, i))
            verified = True
            if op.startswith("write") or op == "mixed":
                try:
                    account(op, args.warmup)
                    account(op, args.requests, failed)
                    mismatch = verify()
                    if mismatch:
                        result["error"] = " | ".join(filter(None, [result["error"], mismatch]))
                except (RuntimeError, httpx.HTTPError) as exc:
                    verified = False
                    result["error"] = " | ".join(filter(None, [result["error"], str(exc)]))
            yield dict(clients=workers, operation=op, **result)
            if not verified:
                return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", nargs="+", choices=DATABASES, default=DATABASES)
    parser.add_argument("--houses", type=int, default=8)
    parser.add_argument("--products", type=int, default=100)
    parser.add_argument("--clients", nargs="+", type=int, default=[1, 4, 8])
    parser.add_argument("--requests", type=int, default=200)
    parser.add_argument("--warmup", type=int, default=10)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--output", type=Path, default=Path("load.csv"))
    parser.add_argument("--clean", action="store_true")
    args = parser.parse_args()
    if args.clean:
        clean()
        return
    if (min(args.clients) < 1 or max(args.clients) > min(args.requests, args.houses)
            or args.products < 2 or args.repeat < 1 or args.warmup < 0):
        parser.error("Require 1 <= clients <= min(requests, houses), products >= 2, repeat >= 1, warmup >= 0")

    failed = False
    writer = None
    with args.output.open("x", newline="", encoding="utf-8-sig") as file:
        for n in range(args.repeat):
            shift = n % len(args.db)
            for db in args.db[shift:] + args.db[:shift]:
                print(f"Run {n+1}: {db}", flush=True)
                try:
                    with api(db) as url, httpx.Client(base_url=url, timeout=180, trust_env=False,
                            limits=httpx.Limits(max_connections=max(args.clients),
                                                max_keepalive_connections=max(args.clients))) as client:
                        for result in benchmark(client, args):
                            row = dict(db=db, run=n+1, houses=args.houses, products=args.products,
                                       warmup=args.warmup, **result)
                            if writer is None:
                                writer = csv.DictWriter(file, fieldnames=list(row))
                                writer.writeheader()
                            writer.writerow(row)
                            file.flush()
                            failed |= bool(row["error"])
                            print(row["clients"], row["operation"], row["rps"], row["error"], flush=True)
                except Exception as exc:
                    print(f"{db} failed: {exc}", flush=True)
                    failed = True
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
