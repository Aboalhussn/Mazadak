"""Simple load test for the performance row of PROJECT_PLAN.md §13 (standard library only).

Simulates N concurrent users who each request a list of pages in a loop and
reports response times per page. Example:

    venv\\Scripts\\python.exe docs\\load_test.py http://localhost:8000 --users 1 10 25 50 \\
        --requests 20 --paths / /auction/1/ /auction/1/status/
"""

import argparse
import statistics
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor


def fetch(url):
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            response.read()
            ok = 200 <= response.status < 400
    except (urllib.error.URLError, TimeoutError):
        ok = False
    return time.perf_counter() - start, ok


def simulate_user(base, paths, requests):
    results = []
    for index in range(requests):
        path = paths[index % len(paths)]
        elapsed, ok = fetch(base + path)
        results.append((path, elapsed, ok))
    return results


def percentile(values, pct):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(pct / 100 * (len(ordered) - 1)))]


def run(base, users, requests, paths):
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=users) as pool:
        batches = list(pool.map(lambda _: simulate_user(base, paths, requests), range(users)))
    wall = time.perf_counter() - started
    rows = [row for batch in batches for row in batch]
    print(f'\n{users} concurrent users × {requests} requests = {len(rows)} requests in {wall:.1f} s '
          f'({len(rows) / wall:.1f} req/s)')
    print(f'| Page | Requests | Errors | Mean (ms) | Median (ms) | 95th pct (ms) | Max (ms) |')
    print(f'| --- | --- | --- | --- | --- | --- | --- |')
    for path in paths:
        times = [elapsed * 1000 for p, elapsed, ok in rows if p == path]
        errors = sum(1 for p, _, ok in rows if p == path and not ok)
        print(f'| `{path}` | {len(times)} | {errors} | {statistics.mean(times):.0f} | '
              f'{statistics.median(times):.0f} | {percentile(times, 95):.0f} | {max(times):.0f} |')


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('base', help='Server address, e.g. http://localhost:8000')
    parser.add_argument('--users', type=int, nargs='+', default=[1, 10, 25])
    parser.add_argument('--requests', type=int, default=20, help='requests per user')
    parser.add_argument('--paths', nargs='+', default=['/'])
    args = parser.parse_args()
    for users in args.users:
        run(args.base.rstrip('/'), users, args.requests, args.paths)


if __name__ == '__main__':
    main()
