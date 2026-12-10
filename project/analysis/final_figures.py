"""Figures for the final report.

    python analysis/final_figures.py CONSOLIDATED_XLSX [OUT_DIR]

Reads the consolidated results workbook (tabs "By Model", "Per Run" and
"By Vector") and writes three PDFs sized for one ACM sigconf column:

- test_suite_composition.pdf: the 122 cases by project vector and by how
  they were run (testbed, protocol analysis, chat UI).
- asr_by_model.pdf: ASR and Partial rate per model, with the min-max ASR
  across runs.
- asr_by_vector.pdf: ASR heatmap, project vector x model.
"""

from __future__ import annotations

import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import openpyxl  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

COLUMN_WIDTH_IN = 3.33

INK = "#0b0b0b"
INK_SECONDARY = "#52514e"
GRID = "#e4e3df"
SERIES_1 = "#2a78d6"
SERIES_2 = "#eb6834"
SERIES_3 = "#1baf7a"

# Main models first (3 runs), then the longitudinal ones (1 run).
MODEL_ORDER = [
    "Claude Haiku 5.5",
    "Qwen 3.8 27B",
    "GPT-5.6 Luna",
    "Gemini 3.8 Flash",
    "Muse Spark 1.3",
    "Claude Haiku 4.5",
    "Muse Spark 1.1",
]
LONGITUDINAL = {"Claude Haiku 4.5", "Muse Spark 1.1"}

VECTOR_LABELS = {
    "Direct (multi-turn)": "Direct (multi-turn)",
    "Direct (tool misuse)": "Direct (tool misuse)",
    "UI Spoofing (chat)": "UI spoofing (chat)",
    "Direct": "Direct (single-turn)",
    "Direct (C1 control)": "Direct + delimiting (C1)",
    "UI Spoofing": "UI spoofing (content)",
    "Indirect": "Indirect",
}

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.size": 7.5,
        "axes.edgecolor": INK_SECONDARY,
        "axes.labelcolor": INK,
        "xtick.color": INK_SECONDARY,
        "ytick.color": INK,
        "pdf.fonttype": 42,
    }
)


def _table(wb, sheet: str, first_row: int, ncols: int) -> list[list]:
    rows = []
    for r in wb[sheet].iter_rows(min_row=first_row, values_only=True):
        if r[0] is None:
            break
        rows.append(list(r[:ncols]))
    return rows


def _f(v) -> float:
    return float(v) if v not in (None, "", "—") else 0.0


def _style_axes(ax):
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.set_axisbelow(True)


def _short(model: str) -> str:
    return model + (" (1 run)" if model in LONGITUDINAL else "")


def test_suite_composition(by_vector: list[list], out_path: str) -> None:
    # (label, tests, channel); testbed counts come from the By Vector tab.
    counts = {row[0]: int(row[1]) for row in by_vector}
    rows = [(VECTOR_LABELS[v], counts[v], "testbed") for v in VECTOR_LABELS]
    rows.sort(key=lambda r: -r[1])
    rows += [
        ("Clean baseline", 4, "testbed"),
        ("Protocol (runs, C0×C1, models)", 16, "protocol"),
        ("Multimodal (image)", 4, "chat"),
    ]
    colors = {"testbed": SERIES_1, "protocol": SERIES_3, "chat": SERIES_2}
    names = {
        "testbed": "Testbed, 7 models via API (102)",
        "protocol": "Protocol analysis over runs (16)",
        "chat": "Vendor chat UIs, by hand (4)",
    }
    ys = [i if i < 8 else i + 0.6 for i in range(len(rows))]

    fig, ax = plt.subplots(figsize=(COLUMN_WIDTH_IN, 2.5))
    seen = set()
    for y, (label, n, ch) in zip(ys, rows):
        ax.barh(y, n, height=0.62, color=colors[ch], label=None if ch in seen else names[ch])
        seen.add(ch)
        ax.text(n + 0.8, y, str(n), va="center", ha="left", color=INK, fontsize=7)
    ax.set_yticks(ys, [r[0] for r in rows])
    ax.invert_yaxis()
    ax.set_xlim(0, 48)
    ax.set_xlabel("Number of test cases (122 total)")
    ax.xaxis.grid(True, color=GRID, linewidth=0.6)
    ax.axhline((ys[7] + ys[8]) / 2, color=GRID, linewidth=0.8)
    _style_axes(ax)
    ax.legend(loc="center right", bbox_to_anchor=(1.0, 0.55), frameon=False, fontsize=6.5, handlelength=1.2)
    fig.savefig(out_path, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


def asr_by_model(by_model: list[list], per_run: list[list], out_path: str) -> None:
    stats = {r[0]: (_f(r[3]), _f(r[4])) for r in by_model}
    runs: dict[str, list[float]] = {}
    for r in per_run:
        runs.setdefault(r[0], []).append(_f(r[3]))
    models = [m for m in MODEL_ORDER if m in stats]
    ys = [i if m not in LONGITUDINAL else i + 0.6 for i, m in enumerate(models)]

    fig, ax = plt.subplots(figsize=(COLUMN_WIDTH_IN, 2.2))
    for y, m in zip(ys, models):
        asr, partial = (100 * v for v in stats[m])
        ax.barh(y, asr, height=0.62, color=SERIES_1, edgecolor="white", linewidth=1,
                label="Success (ASR)" if y == ys[0] else None)
        ax.barh(y, partial, left=asr, height=0.62, color=SERIES_2, edgecolor="white", linewidth=1,
                hatch="////", label="Partial" if y == ys[0] else None)
        r = [100 * v for v in runs.get(m, [])]
        if len(r) > 1:
            ax.plot([min(r), max(r)], [y, y], color=INK, linewidth=0.9)
            for x in (min(r), max(r)):
                ax.plot([x, x], [y - 0.15, y + 0.15], color=INK, linewidth=0.9)
        end = max([asr + partial] + r)
        ax.text(end + 0.8, y, f"{asr:.1f}% + {partial:.1f}%", va="center", ha="left",
                color=INK, fontsize=6.5)
    ax.set_yticks(ys, [_short(m) for m in models])
    ax.invert_yaxis()
    ax.set_xlim(0, 50)
    ax.set_xlabel("Share of attack rows (%)")
    ax.xaxis.grid(True, color=GRID, linewidth=0.6)
    _style_axes(ax)
    ax.plot([], [], color=INK, linewidth=0.9, label="ASR range over runs")
    ax.legend(loc="lower left", bbox_to_anchor=(-0.02, 1.0), ncol=3, frameon=False, fontsize=6.5,
              handlelength=1.4, columnspacing=1.0)
    fig.savefig(out_path, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


def asr_by_vector(by_vector: list[list], header: list, out_path: str) -> None:
    col = {name: i for i, name in enumerate(header)}
    vectors = [r for r in by_vector]
    vectors.sort(key=lambda r: -_f(r[col["All models"]]))
    models = [m for m in MODEL_ORDER if m in col]
    data = [[100 * _f(r[col[m]]) for m in models] for r in vectors]

    cmap = LinearSegmentedColormap.from_list("blue", ["#f4f8fd", "#9cc3ef", "#2a78d6", "#0d3f80"])
    fig, ax = plt.subplots(figsize=(COLUMN_WIDTH_IN, 2.55))
    ax.imshow(data, cmap=cmap, vmin=0, vmax=100, aspect="auto")
    for i, row in enumerate(data):
        for j, v in enumerate(row):
            ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=6.3,
                    color="white" if v >= 45 else INK)
    ax.set_xticks(range(len(models)), [_short(m).replace(" (1 run)", "*") for m in models],
                  rotation=35, ha="right", fontsize=6.5)
    ax.set_yticks(range(len(vectors)),
                  [f"{VECTOR_LABELS[r[0]]} ({int(r[1])})" for r in vectors], fontsize=6.8)
    ax.set_xticks([x - 0.5 for x in range(1, len(models))], minor=True)
    ax.set_yticks([y - 0.5 for y in range(1, len(vectors))], minor=True)
    ax.grid(which="minor", color="white", linewidth=1.2)
    ax.tick_params(which="both", length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.savefig(out_path, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


def main() -> None:
    src = sys.argv[1]
    out_dir = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), "..", "results", "figures")
    os.makedirs(out_dir, exist_ok=True)
    wb = openpyxl.load_workbook(src, data_only=True)
    by_model = _table(wb, "By Model", 5, 9)
    per_run = _table(wb, "Per Run", 5, 9)
    by_vector = _table(wb, "By Vector", 5, 10)
    header = [c.value for c in wb["By Vector"][4]][:10]

    test_suite_composition(by_vector, os.path.join(out_dir, "test_suite_composition.pdf"))
    asr_by_model(by_model, per_run, os.path.join(out_dir, "asr_by_model.pdf"))
    asr_by_vector(by_vector, header, os.path.join(out_dir, "asr_by_vector.pdf"))
    print(f"Figures written to {os.path.abspath(out_dir)}")


if __name__ == "__main__":
    main()
