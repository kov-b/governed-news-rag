"""Render high-resolution Staff-ready system architecture diagram (`docs/architecture.png`)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch


def _draw_zone(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    edge_color: str,
    fill_color: str,
) -> None:
    box = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.012,rounding_size=0.018",
        linewidth=1.8,
        linestyle="--",
        edgecolor=edge_color,
        facecolor=fill_color,
        zorder=1,
    )
    ax.add_patch(box)
    ax.text(
        x + 0.014,
        y + h - 0.022,
        title,
        fontsize=9.5,
        fontweight="bold",
        color=edge_color,
        va="top",
        ha="left",
        zorder=3,
    )


def _draw_node(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    subtitle: str,
    edge_color: str,
    fill_color: str,
) -> tuple[float, float, float, float]:
    box = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.008,rounding_size=0.014",
        linewidth=1.5,
        edgecolor=edge_color,
        facecolor=fill_color,
        zorder=2,
    )
    ax.add_patch(box)
    ax.text(
        x + w / 2.0,
        y + h * 0.65,
        title,
        fontsize=9.2,
        fontweight="bold",
        color="#0f172a",
        ha="center",
        va="center",
        zorder=4,
    )
    ax.text(
        x + w / 2.0,
        y + h * 0.30,
        subtitle,
        fontsize=7.6,
        color="#334155",
        ha="center",
        va="center",
        zorder=4,
    )
    return (x, y, w, h)


def _arrow(
    ax: plt.Axes,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    label: str = "",
    color: str = "#334155",
    label_dy: float = 0.014,
) -> None:
    ax.annotate(
        "",
        xy=(x2, y2),
        xytext=(x1, y1),
        arrowprops={"arrowstyle": "-|>,head_width=0.28,head_length=0.5", "lw": 1.4, "color": color},
        zorder=5,
    )
    if label:
        mx = (x1 + x2) / 2.0
        my = (y1 + y2) / 2.0 + label_dy
        ax.text(
            mx,
            my,
            label,
            fontsize=7.2,
            color="#0f172a",
            ha="center",
            va="center",
            bbox={"boxstyle": "round,pad=0.18", "fc": "#ffffff", "ec": "#cbd5e1", "lw": 0.7},
            zorder=6,
        )


def render(out_path: Path = Path("docs/architecture.png")) -> Path:
    """Generate `docs/architecture.png` at 200 DPI."""
    fig, ax = plt.subplots(figsize=(14.5, 8.2), dpi=200)
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#ffffff")
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.0)
    ax.axis("off")

    ax.text(
        0.5,
        0.965,
        "gdelt-intel-rag — Multi-Tenant Agentic Event-Intelligence Architecture (v1.1.0)",
        fontsize=13.5,
        fontweight="bold",
        color="#0f172a",
        ha="center",
        va="top",
    )
    ax.text(
        0.5,
        0.932,
        (
            "Trust Boundaries · MCP 2026-07-28 · AG-UI Verify-Then-Stream · "
            "Index-Layer ACL + FORCE RLS"
        ),
        fontsize=9.2,
        color="#475569",
        ha="center",
        va="top",
    )

    # Trust Boundary 1: Untrusted Client Edge
    _draw_zone(
        ax,
        0.025,
        0.55,
        0.20,
        0.34,
        "TB1: Client Edge",
        "#0284c7",
        "#f0f9ff",
    )
    _draw_node(
        ax,
        0.04,
        0.72,
        0.17,
        0.11,
        "Analyst / Demo UI",
        "web/index.html (no innerHTML)\nAG-UI SSE · ES256 Bearer",
        "#0284c7",
        "#ffffff",
    )
    _draw_node(
        ax,
        0.04,
        0.57,
        0.17,
        0.10,
        "A2A Agent Spec",
        "Architecture Boundary\n(Agent Card Spec Only)",
        "#64748b",
        "#f8fafc",
    )

    # Trust Boundary 2: API Gateway & Bounded Agent
    _draw_zone(
        ax,
        0.265,
        0.48,
        0.37,
        0.41,
        "TB2: FastAPI Gateway & LangGraph Agent (:8000)",
        "#1d4ed8",
        "#eff6ff",
    )
    _draw_node(
        ax,
        0.285,
        0.74,
        0.155,
        0.105,
        "Auth & Rate Gate",
        "ES256 JWT -> AuthCtx\nTenantTokenBucket + Gate",
        "#1d4ed8",
        "#ffffff",
    )
    _draw_node(
        ax,
        0.465,
        0.74,
        0.15,
        0.105,
        "Semantic Cache",
        "float16 Cosine >= 0.98\nPartition + RLS Re-check",
        "#0f766e",
        "#ffffff",
    )
    _draw_node(
        ax,
        0.285,
        0.585,
        0.33,
        0.115,
        "Bounded LangGraph 1.3 Harness",
        (
            "plan-before-read · <=4 rounds · CrossEncoder Rerank\n"
            "Verify Citations (±1d timeline lag) · Sanitize · Freshness SLO"
        ),
        "#1d4ed8",
        "#ffffff",
    )
    _draw_node(
        ax,
        0.285,
        0.495,
        0.155,
        0.068,
        "Token Exchange",
        "RFC 8693 API -> MCP JWT",
        "#4338ca",
        "#ffffff",
    )
    _draw_node(
        ax,
        0.465,
        0.495,
        0.15,
        0.068,
        "Gemini LLM",
        "Structured Outputs\nTimeout + Breaker",
        "#7c3aed",
        "#ffffff",
    )

    # Trust Boundary 3: Stateless MCP Server
    _draw_zone(
        ax,
        0.675,
        0.48,
        0.30,
        0.41,
        "TB3: Stateless MCP 2026-07-28 (:8001)",
        "#b45309",
        "#fffbeb",
    )
    _draw_node(
        ax,
        0.695,
        0.74,
        0.26,
        0.105,
        "Stateless JSON-RPC 2.0",
        "OAuth 2.1 Resource Server\nX-Serverless-Auth + Headers",
        "#b45309",
        "#ffffff",
    )
    _draw_node(
        ax,
        0.695,
        0.60,
        0.26,
        0.105,
        "Allowlisted Read Tools",
        "hybrid_search · query_event_metrics\n>4 KB Offload to artifact://",
        "#b45309",
        "#ffffff",
    )
    _draw_node(
        ax,
        0.695,
        0.495,
        0.26,
        0.08,
        "Policy & Audit Hook",
        "Static SQL Templates · _meta Trace\nSHA-256 Tamper-Evident Audit Log",
        "#b45309",
        "#ffffff",
    )

    # Trust Boundary 4: Data, Ingestion & Telemetry Plane
    _draw_zone(
        ax,
        0.025,
        0.06,
        0.95,
        0.36,
        "TB4: Data, Ingestion & Observability Plane",
        "#047857",
        "#ecfdf5",
    )
    _draw_node(
        ax,
        0.045,
        0.20,
        0.22,
        0.15,
        "GDELT 2.0 Ingestion Job",
        "15-min UTC Slot Ledger + MD5\nEvent Cards · bge-small ONNX\n46.8 docs/s · Zero Scrape",
        "#047857",
        "#ffffff",
    )
    _draw_node(
        ax,
        0.30,
        0.11,
        0.33,
        0.24,
        "PostgreSQL 18 + pgvector 0.8",
        (
            "documents / chunks (HNSW iterative + GIN FTS)\n"
            "events (DATEADDED) · artifacts · checkpoints (IDs only)\n"
            "audit_log (0009 advisory lock + SHA-256 chain)\n"
            "Least-privilege roles + FORCE RLS (app_reader)"
        ),
        "#047857",
        "#ffffff",
    )
    _draw_node(
        ax,
        0.665,
        0.23,
        0.29,
        0.12,
        "Redis 7 State",
        "Semantic Cache (sc:v1:...:epoch)\nSliding Token Bucket Rate Limits",
        "#0f766e",
        "#ffffff",
    )
    _draw_node(
        ax,
        0.665,
        0.09,
        0.29,
        0.11,
        "OpenTelemetry + Prometheus",
        "GenAI & MCP Spans (W3C traceparent)\nOTEL_CAPTURE_CONTENT=false",
        "#334155",
        "#ffffff",
    )

    # Arrows across boundaries
    _arrow(ax, 0.21, 0.785, 0.285, 0.79, "AG-UI / HTTPS", "#0284c7", 0.02)
    _arrow(ax, 0.44, 0.795, 0.465, 0.795, "", "#0f766e")
    _arrow(ax, 0.36, 0.74, 0.36, 0.70, "", "#1d4ed8")
    _arrow(ax, 0.36, 0.585, 0.36, 0.563, "", "#4338ca")
    _arrow(ax, 0.54, 0.585, 0.54, 0.563, "", "#7c3aed")
    _arrow(ax, 0.44, 0.528, 0.695, 0.785, "MCP JWT", "#b45309", 0.02)
    _arrow(ax, 0.825, 0.74, 0.825, 0.705, "", "#b45309")
    _arrow(ax, 0.825, 0.60, 0.825, 0.575, "", "#b45309")

    # Data plane arrows
    _arrow(ax, 0.265, 0.275, 0.30, 0.275, "app_writer", "#047857", 0.022)
    _arrow(ax, 0.75, 0.60, 0.54, 0.35, "app_reader\n(tenant_tx RLS)", "#047857", 0.015)
    _arrow(ax, 0.46, 0.585, 0.46, 0.35, "app_ckpt", "#1d4ed8", 0.012)
    _arrow(ax, 0.615, 0.795, 0.78, 0.35, "Redis", "#0f766e", 0.018)
    _arrow(ax, 0.85, 0.495, 0.85, 0.35, "RL", "#b45309", 0.01)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=200, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)
    return out_path


if __name__ == "__main__":
    p = render()
    print(f"Rendered {p} ({p.stat().st_size} bytes)")
