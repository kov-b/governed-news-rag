"""Headless Locust load runner for Mode A (`fake_llm`) and Mode B (`real_llm`) (§P6.6)."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx
import matplotlib
import psutil

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import redis

from gdelt_intel.auth.tokens import ensure_keypair, mint_token
from gdelt_intel.config import Settings

_DEFAULT_DEV_PATH = Path("evals/datasets/golden_v1.0.0/dev.jsonl")
_DEFAULT_PAIRS_PATH = Path("evals/cache_pairs.jsonl")


def _cleanup_cache_redis(settings: Settings) -> None:
    client = redis.Redis.from_url(settings.redis_url.get_secret_value(), decode_responses=True)
    try:
        keys = list(client.scan_iter(match="sc:v1:*"))
        if keys:
            client.delete(*keys)
        tb_keys = list(client.scan_iter(match="tb:v1:*"))
        if tb_keys:
            client.delete(*tb_keys)
    finally:
        client.close()


def _build_workload_payload(settings: Settings) -> dict[str, Any]:
    ensure_keypair(settings.auth_private_key_path, settings.auth_jwks_path)
    dev_rows = [
        json.loads(line)
        for line in _DEFAULT_DEV_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip() and '"expected_behavior":"answer"' in line
    ]
    pair_rows = [
        json.loads(line)
        for line in _DEFAULT_PAIRS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip() and '"label": "hit"' in line
    ]

    identities = sorted({(r["auth"]["tenant_id"], r["auth"]["role"]) for r in dev_rows[:30]})
    tokens: dict[str, str] = {}
    for tenant_id, role in identities:
        ident_key = f"{tenant_id}:{role}"
        tokens[ident_key] = mint_token(
            tenant_id=tenant_id,
            role=role,
            user_id=f"load-{tenant_id}-{role}",
            audience=settings.auth_audience_api,
            issuer=settings.auth_issuer,
            private_key_path=settings.auth_private_key_path,
            jwks_path=settings.auth_jwks_path,
            ttl_sec=settings.auth_token_ttl_sec,
        )

    cold_items: list[dict[str, str]] = []
    for row in dev_rows[:25]:
        ident = f"{row['auth']['tenant_id']}:{row['auth']['role']}"
        cold_items.append({"identity": ident, "question": str(row["question"])})

    # Seed repeat pool using exact repeats + paraphrases of the first 6 warmable queries.
    warm_seed_qids = {row["qid"] for row in dev_rows[:8]}
    repeat_items: list[dict[str, str]] = []
    for item in cold_items[:8]:
        repeat_items.append(item)
    for prow in pair_rows:
        if prow["source_qid"] in warm_seed_qids:
            m1 = prow["meta_1"]
            ident = f"{m1['tenant_id']}:{m1['role']}"
            if ident in tokens:
                repeat_items.append({"identity": ident, "question": str(prow["q2"])})

    return {"tokens": tokens, "cold_items": cold_items, "repeat_items": repeat_items}


def _scrape_prom_counters(metrics_url: str) -> dict[str, float]:
    resp = httpx.get(metrics_url, timeout=3.0)
    resp.raise_for_status()
    out = {
        "cache_hit": 0.0,
        "cache_miss": 0.0,
        "cache_evict": 0.0,
        "cache_bypass": 0.0,
        "rate_limit_429": 0.0,
    }
    for line in resp.text.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        m_cache = re.match(
            r'^gdelt_cache_requests_total\{outcome="([^"]+)"\}\s+([0-9.eE+-]+)$', line
        )
        if m_cache:
            key = f"cache_{m_cache.group(1)}"
            if key in out:
                out[key] = float(m_cache.group(2))
        m_rl = re.match(r"^gdelt_rate_limit_rejections_total\{.+\}\s+([0-9.eE+-]+)$", line)
        if m_rl:
            out["rate_limit_429"] += float(m_rl.group(1))
    return out


def _sample_docker_stats() -> dict[str, dict[str, Any]]:
    try:
        res = subprocess.run(
            [
                "docker",
                "stats",
                "--no-stream",
                "--format",
                "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}",
                "gdelt-intel-postgres",
                "gdelt-intel-redis",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except Exception:
        return {}
    stats: dict[str, dict[str, Any]] = {}
    for line in res.stdout.splitlines():
        parts = line.strip().split("|")
        if len(parts) != 3:
            continue
        name, cpu_raw, mem_raw = parts
        try:
            cpu_pct = float(cpu_raw.rstrip("%"))
        except ValueError:
            cpu_pct = 0.0
        stats[name] = {"cpu_percent": cpu_pct, "mem_usage": mem_raw}
    return stats


def _warm_seed_cache(base_url: str, items: list[dict[str, str]], tokens: dict[str, str]) -> None:
    for item in items[:8]:
        tok = tokens[item["identity"]]
        httpx.post(
            f"{base_url}/query",
            headers={"Authorization": f"Bearer {tok}"},
            json={"question": item["question"], "conversation_id": "load-warmup"},
            timeout=30.0,
        )


def _run_single_step(
    *,
    users: int,
    duration_sec: int,
    base_url: str,
    metrics_url: str,
    workload_file: Path,
    server_proc: subprocess.Popen[bytes],
    wait_min: float,
    wait_max: float,
) -> dict[str, Any]:
    spawn_rate = max(1, min(users, 10))
    pre = _scrape_prom_counters(metrics_url)

    with tempfile.TemporaryDirectory() as tmp_dir:
        csv_prefix = Path(tmp_dir) / f"u{users}"
        env = dict(os.environ)
        env["GDELT_LOAD_WORKLOAD_FILE"] = str(workload_file)
        env["GDELT_LOAD_WAIT_MIN"] = str(wait_min)
        env["GDELT_LOAD_WAIT_MAX"] = str(wait_max)
        env["GDELT_LOAD_REPEAT_RATIO"] = "0.30"

        cmd = [
            sys.executable,
            "-m",
            "locust",
            "-f",
            "evals/load/locustfile.py",
            "--headless",
            "-u",
            str(users),
            "-r",
            str(spawn_rate),
            "-t",
            f"{duration_sec}s",
            "--host",
            base_url,
            "--csv",
            str(csv_prefix),
            "--only-summary",
        ]
        loc_proc = subprocess.Popen(cmd, env=env)
        docker_samples: list[dict[str, Any]] = []
        server_rss_mb: list[float] = []
        ps_proc = psutil.Process(server_proc.pid)

        while loc_proc.poll() is None:
            time.sleep(min(5.0, max(1.0, duration_sec / 4.0)))
            ds = _sample_docker_stats()
            if ds:
                docker_samples.append(ds)
            try:
                mem_bytes = ps_proc.memory_info().rss
                for ch in ps_proc.children(recursive=True):
                    mem_bytes += ch.memory_info().rss
                server_rss_mb.append(round(mem_bytes / (1024 * 1024), 2))
            except psutil.NoSuchProcess:
                pass

        loc_proc.wait()
        post = _scrape_prom_counters(metrics_url)

        stats_csv = Path(f"{csv_prefix}_stats.csv")
        agg_row: dict[str, str] = {}
        if stats_csv.is_file():
            with stats_csv.open(encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    if row.get("Name") == "Aggregated":
                        agg_row = row

    req_count = int(agg_row.get("Request Count", "0") or 0)
    fail_count = int(agg_row.get("Failure Count", "0") or 0)
    rps = float(agg_row.get("Requests/s", "0") or 0.0)
    p50 = float(agg_row.get("50%", "0") or 0.0)
    p95 = float(agg_row.get("95%", "0") or 0.0)
    p99 = float(agg_row.get("99%", "0") or 0.0)
    err_rate = round(fail_count / req_count, 6) if req_count > 0 else 0.0

    d_hits = max(0.0, post["cache_hit"] - pre["cache_hit"])
    d_miss = max(0.0, post["cache_miss"] - pre["cache_miss"])
    d_evict = max(0.0, post["cache_evict"] - pre["cache_evict"])
    d_total_cache = d_hits + d_miss + d_evict
    hit_rate = round(d_hits / d_total_cache, 4) if d_total_cache > 0 else 0.0

    return {
        "users": users,
        "duration_sec": duration_sec,
        "requests": req_count,
        "failures": fail_count,
        "error_rate": err_rate,
        "rps": round(rps, 3),
        "latency_ms": {"p50": round(p50, 2), "p95": round(p95, 2), "p99": round(p99, 2)},
        "cache_hits": int(d_hits),
        "cache_misses": int(d_miss),
        "cache_hit_rate": hit_rate,
        "rate_limit_429": int(max(0.0, post["rate_limit_429"] - pre["rate_limit_429"])),
        "python_rss_mb_max": max(server_rss_mb) if server_rss_mb else 0.0,
        "docker_stats_last": docker_samples[-1] if docker_samples else {},
    }


def _plot_load_curves(reports: list[dict[str, Any]], out_fig: Path) -> None:
    out_fig.parent.mkdir(parents=True, exist_ok=True)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.5))
    colors = {"fake_llm": "#1f77b4", "real_llm": "#d62728"}
    for rep in reports:
        mode = str(rep["mode"])
        c = colors.get(mode, "#2ca02c")
        steps = rep["steps"]
        xs = [s["users"] for s in steps]
        p50s = [s["latency_ms"]["p50"] for s in steps]
        p95s = [s["latency_ms"]["p95"] for s in steps]
        rpss = [s["rps"] for s in steps]
        ax1.plot(xs, p50s, marker="o", linestyle="--", color=c, label=f"{mode} p50")
        ax1.plot(xs, p95s, marker="s", linewidth=2, color=c, label=f"{mode} p95")
        ax2.plot(xs, rpss, marker="^", linewidth=2, color=c, label=f"{mode} RPS")

    ax1.axhline(10_000, color="#7f7f7f", linestyle=":", label="Cold SLO p95 (10,000 ms)")
    ax1.set_title("Load Test Latency (p50 & p95) vs Concurrent Users")
    ax1.set_xlabel("Concurrent Users")
    ax1.set_ylabel("Latency (ms)")
    ax1.grid(True, alpha=0.3)
    ax1.legend(fontsize=8)

    ax2.set_title("Throughput (RPS) vs Concurrent Users (30% Repeat Mix)")
    ax2.set_xlabel("Concurrent Users")
    ax2.set_ylabel("Requests / sec")
    ax2.grid(True, alpha=0.3)
    ax2.legend(fontsize=8)

    fig.tight_layout()
    fig.savefig(out_fig, dpi=150)
    plt.close(fig)


def run_mode(
    *,
    mode: str,
    user_steps: list[int],
    duration_sec: int,
    wait_min: float,
    wait_max: float,
    api_port: int,
    mcp_port: int,
    metrics_port: int,
    slo_p95_target_ms: float = 10_000.0,
) -> dict[str, Any]:
    """Launch servers, warm-seed cache keys, execute stepped Locust load, and emit load JSON."""
    settings = Settings()
    _cleanup_cache_redis(settings)
    workload = _build_workload_payload(settings)

    base_url = f"http://127.0.0.1:{api_port}"
    metrics_url = f"http://127.0.0.1:{metrics_port}/metrics"

    with tempfile.TemporaryDirectory() as tmp_dir:
        workload_file = Path(tmp_dir) / "workload.json"
        workload_file.write_text(json.dumps(workload), encoding="utf-8")

        srv_cmd = [
            sys.executable,
            "evals/load/serve_targets.py",
            "--mode",
            mode,
            "--api-port",
            str(api_port),
            "--mcp-port",
            str(mcp_port),
            "--metrics-port",
            str(metrics_port),
            "--cache-threshold",
            str(settings.semantic_cache_threshold),
        ]
        srv_proc = subprocess.Popen(srv_cmd)
        try:
            deadline = time.monotonic() + 30.0
            while time.monotonic() < deadline:
                try:
                    r = httpx.get(f"{base_url}/health", timeout=2.0)
                    if r.status_code == 200:
                        break
                except httpx.HTTPError:
                    time.sleep(0.5)
                    continue
                time.sleep(0.5)
            else:
                raise RuntimeError("Load test target server failed to become healthy within 30s")

            _warm_seed_cache(base_url, workload["cold_items"], workload["tokens"])

            step_results: list[dict[str, Any]] = []
            for u in user_steps:
                # Re-mint tokens per step to stay cleanly inside auth_token_ttl_sec (900s).
                workload = _build_workload_payload(settings)
                workload_file.write_text(json.dumps(workload), encoding="utf-8")
                step_res = _run_single_step(
                    users=u,
                    duration_sec=duration_sec,
                    base_url=base_url,
                    metrics_url=metrics_url,
                    workload_file=workload_file,
                    server_proc=srv_proc,
                    wait_min=wait_min,
                    wait_max=wait_max,
                )
                step_results.append(step_res)
                print(
                    f"[{mode}] users={u} req={step_res['requests']} "
                    f"rps={step_res['rps']} p50={step_res['latency_ms']['p50']}ms "
                    f"p95={step_res['latency_ms']['p95']}ms cache_hit={step_res['cache_hit_rate']} "
                    f"err={step_res['error_rate']}"
                )
        finally:
            srv_proc.send_signal(signal.SIGTERM)
            try:
                srv_proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                srv_proc.kill()
                srv_proc.wait()
            _cleanup_cache_redis(settings)

    eligible_steps = [
        s
        for s in step_results
        if s["latency_ms"]["p95"] <= slo_p95_target_ms and s["error_rate"] < 0.01
    ]
    max_users = max((s["users"] for s in eligible_steps), default=0)
    max_rps = max((s["rps"] for s in eligible_steps), default=0.0)
    capacity_stmt = (
        f"Mode {mode} sustains up to {max_users} concurrent users ({max_rps} RPS) "
        f"under a 30% repeat mix within p95 <= {slo_p95_target_ms:.0f} ms and < 1% errors."
    )

    ts_file = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H-%M-%SZ")
    out_json = Path(f"evals/results/v0.4_load_{mode}__{ts_file}.json")
    out_json.parent.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "kind": "load_test",
        "phase": "P6",
        "mode": mode,
        "created_at": dt.datetime.now(dt.UTC).isoformat(),
        "repeat_ratio": 0.30,
        "cache_threshold": settings.semantic_cache_threshold,
        "slo_p95_target_ms": slo_p95_target_ms,
        "capacity_max_users": max_users,
        "capacity_max_rps": max_rps,
        "capacity_statement": capacity_stmt,
        "steps": step_results,
    }
    out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_json}: {capacity_stmt}")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Mode A / Mode B Locust load tests.")
    parser.add_argument("--mode", choices=("fake_llm", "real_llm", "both"), default="both")
    parser.add_argument("--fake-duration-sec", type=int, default=300)
    parser.add_argument("--real-duration-sec", type=int, default=30)
    parser.add_argument("--fake-users", default="1,10,25,50")
    parser.add_argument("--real-users", default="1,5,10")
    args = parser.parse_args()

    reports: list[dict[str, Any]] = []
    if args.mode in ("fake_llm", "both"):
        u_fake = [int(x.strip()) for x in args.fake_users.split(",") if x.strip()]
        reports.append(
            run_mode(
                mode="fake_llm",
                user_steps=u_fake,
                duration_sec=args.fake_duration_sec,
                wait_min=2.0,
                wait_max=4.0,
                api_port=18000,
                mcp_port=18001,
                metrics_port=19090,
            )
        )
    else:
        existing_fake = sorted(Path("evals/results").glob("v0.4_load_fake_llm__*.json"))
        if existing_fake:
            reports.append(json.loads(existing_fake[-1].read_text(encoding="utf-8")))

    if args.mode in ("real_llm", "both"):
        u_real = [int(x.strip()) for x in args.real_users.split(",") if x.strip()]
        reports.append(
            run_mode(
                mode="real_llm",
                user_steps=u_real,
                duration_sec=args.real_duration_sec,
                wait_min=5.0,
                wait_max=8.0,
                api_port=18010,
                mcp_port=18011,
                metrics_port=19091,
            )
        )
    else:
        existing_real = sorted(Path("evals/results").glob("v0.4_load_real_llm__*.json"))
        if existing_real:
            reports.append(json.loads(existing_real[-1].read_text(encoding="utf-8")))

    if reports:
        _plot_load_curves(reports, Path("reports/figures/load_latency_vs_users.png"))
        print("Wrote reports/figures/load_latency_vs_users.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
