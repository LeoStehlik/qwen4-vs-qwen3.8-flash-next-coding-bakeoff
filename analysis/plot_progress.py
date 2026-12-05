"""Generate the README figure from aggregate OpenCode usage records."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter, MultipleLocator

ROOT = Path(__file__).resolve().parents[1]
with (ROOT / "results/progress.csv").open(newline="") as src:
    events = list(csv.DictReader(src))

colors = {"qwen4": "#2864a8", "flash-next-2p": "#ac4a13"}
names = {"qwen4": "Qwen4", "flash-next-2p": "Flash-Next · 2 passes"}
fig, axes = plt.subplots(1, 2, figsize=(10.2, 4.5))
fig.subplots_adjust(left=.085, right=.985, bottom=.22, top=.80, wspace=.28)
fig.suptitle("How much did OpenCode generate during each coding attempt?",
             x=.07, ha="left", fontsize=14, fontweight="bold")
for ax, task, title, ymax, xmax in zip(axes, ["upsert", "checks"],
                                        ["Bulk-update fix", "Schema inspection and rebuild"],
                                        [100_000, 230_000], [30, 65]):
    ax.set_title(title, fontsize=11, loc="left")
    for model, color in colors.items():
        rows = [r for r in events if r["model"] == model and r["task"] == task]
        points = [(float(r["elapsed_s"])/60, int(r["completed_output_tokens"]))
                  for r in rows if r["completed_output_tokens"]]
        ax.step(*zip(*points), where="post", color=color, linewidth=1.8)
        edit = next(float(r["elapsed_s"])/60 for r in rows if r["event"] == "first_edit_sqlite_utils")
        at_edit = max(y for x, y in points if x <= edit)
        ax.scatter(edit, at_edit, color=color, marker="D", s=32, zorder=4)
        endpoint = rows[-1]["event"]
        end, last = points[-1]
        ax.plot(end, last, marker="o", markerfacecolor="white" if endpoint=="timeout" else color,
                markeredgecolor=color, markersize=6)
        if endpoint=="timeout":
            ax.annotate("60 min limit", (end,last), xytext=(-4,9), textcoords="offset points",
                        ha="right", fontsize=8, color=color)
    ax.set(xlim=(0,xmax), ylim=(-ymax*.04,ymax), xlabel="Elapsed minutes")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda n, _: f"{n/1000:g}k" if n else "0"))
    ax.xaxis.set_major_locator(MultipleLocator(5 if task=="upsert" else 10))
    ax.set_axisbelow(True)
    ax.grid(axis="y", alpha=.25)
    ax.spines[["top","right"]].set_visible(False)
axes[0].set_ylabel("Reported generated tokens")
legend = [Line2D([], [], color=colors[m], label=names[m], linewidth=2) for m in colors]
legend.append(Line2D([], [], color="#444", linestyle="None", marker="D", label="First observed production edit"))
fig.legend(handles=legend, loc="lower center", ncol=3, frameon=False, fontsize=9)
fig.savefig(ROOT / "analysis/progress.png", dpi=170, facecolor="white")
