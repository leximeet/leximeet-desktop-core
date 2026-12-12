"""Linux / JDK 21。用两份可信的本地发行 Jar 交替测量启动到首个有效快照。"""

import json
import os
import secrets
import selectors
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def measure(jar, data, count, seed=False):
    token = secrets.token_urlsafe(36)
    command = [
        "java", "--enable-native-access=ALL-UNNAMED", "-Dfile.encoding=UTF-8",
        "-jar", str(jar), "--data-dir", str(data), "--token", token, "--profile", "test",
    ]
    if seed:
        command.extend(["--seed-capacity", str(count)])
    start = time.perf_counter_ns()
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            if not selector.select(timeout=15):
                raise TimeoutError("握手超时")
            port = int(json.loads(process.stdout.readline())["port"])

        def read(path):
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}{path}", headers={"Authorization": "Bearer " + token}
            )
            with HTTP.open(request, timeout=12) as response:
                return json.load(response)

        if not read("/health")["ok"]:
            raise RuntimeError("健康检查失败")
        snapshot = read("/api/snapshot")
        elapsed = (time.perf_counter_ns() - start) / 1_000_000
        if len(snapshot["words"]) != count or snapshot["settings"].get("developerMonitoringEnabled"):
            raise RuntimeError("资料或设置不符")
        return round(elapsed, 1)
    finally:
        process.terminate()
        try:
            process.wait(timeout=6)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            raise


def prepare_cache(path, cold):
    with path.open("rb") as file:
        if cold:
            os.fsync(file.fileno())
            os.posix_fadvise(file.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        else:
            while file.read(1024 * 1024):
                pass


def compare(root, jars):
    seed = root / "baseline"
    measure(jars[0], seed, 1000, seed=True)
    results = {}
    scenarios = [(0, True), (1000, False), (1000, True), (0, False)]
    for iteration in range(8):
        step = -1 if iteration % 2 else 1
        for count, cold in scenarios[::step]:
            for name, jar in list(zip(("旧", "新"), jars))[::step]:
                with tempfile.TemporaryDirectory(dir=root) as sample:
                    directory = Path(sample)
                    target, data = directory / "core.jar", directory / "data"
                    shutil.copyfile(jar, target)
                    if count:
                        shutil.copytree(seed, data)
                    for path in directory.rglob("*"):
                        if path.is_file():
                            prepare_cache(path, cold)
                    key = (count, "冷提示" if cold else "预读", name)
                    results.setdefault(key, []).append(measure(target, data, count))
    print("词数 缓存 版本 中位数 最小值 最大值（毫秒）")
    for key, times in results.items():
        print(*key, statistics.median(times), min(times), max(times))


if __name__ == "__main__":
    if len(sys.argv) != 3 or not hasattr(os, "posix_fadvise"):
        sys.exit("请在 Linux 上执行 python scripts/benchmark-startup.py 旧.jar 新.jar")
    with tempfile.TemporaryDirectory() as temporary:
        compare(Path(temporary), sys.argv[1:])
