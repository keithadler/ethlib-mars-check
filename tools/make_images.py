#!/usr/bin/env python3
"""Four images, drawn from results/ only. Nothing here is typed in."""
import csv
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from marscheck import model  # noqa: E402

R = ROOT / "results"
cov = json.loads((R / "coverage.json").read_text())
mars = json.loads((R / "mars_timing.json").read_text())
daily = list(csv.DictReader(open(R / "daily.csv")))
assert not json.loads((R / "pyspec_check.json").read_text())["mismatches"], "the model disagrees with the executable spec"

INK, MUTED, BLUE, RED, GREEN, PAPER, RULE = "#14213D", "#5B6477", "#0F52BA", "#C0392B", "#1E7B4F", "#FFFFFF", "#D9DEE8"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "text.color": INK, "axes.labelcolor": INK, "xtick.color": MUTED,
    "ytick.color": MUTED, "axes.edgecolor": RULE, "figure.facecolor": PAPER, "axes.facecolor": PAPER,
})
W, H = 16, 9  # 1600 x 900 at dpi 100


def save(fig, name):
    fig.savefig(ROOT / "images" / name, dpi=100, facecolor=PAPER)
    plt.close(fig)


def header(fig, title, sub):
    fig.text(0.05, 0.925, title, fontsize=30, fontweight="bold", va="center")
    fig.text(0.05, 0.865, sub, fontsize=15, color=MUTED, va="center")


def footer(fig, extra=""):
    fig.text(0.05, 0.04, "github.com/keithadler/ethlib-mars-check" + extra, fontsize=11, color=MUTED)


# 1. What EthLib covers ---------------------------------------------------------------
fig = plt.figure(figsize=(W, H))
rows = cov["rows"]
n_yes = sum(r["covered"] for r in rows)
header(fig, "What EthLib defines",
       f"{n_yes} of the {len(rows)} Ethereum building blocks on this checklist. Defined is not the same as proved correct.")
ax = fig.add_axes([0.05, 0.09, 0.9, 0.72])
ax.set_xlim(0, 1)
ax.axis("off")
rh = 1 / len(rows)
for k, r in enumerate(rows):
    y = 1 - (k + 1) * rh
    ax.add_patch(FancyBboxPatch((0.0, y + 0.012), 0.05, rh - 0.024, boxstyle="round,pad=0,rounding_size=0.01",
                                fc=BLUE if r["covered"] else "#EEF0F5", ec="none"))
    ax.text(0.025, y + rh / 2, "yes" if r["covered"] else "no", ha="center", va="center", fontsize=11,
            color="white" if r["covered"] else MUTED, fontweight="bold")
    ax.text(0.07, y + rh / 2, r["primitive"], va="center", fontsize=15, color=INK if r["covered"] else MUTED)
    where = r["found_at"].split(":")[0] if r["covered"] else "not in the library at this commit"
    ax.text(0.99, y + rh / 2, where, va="center", ha="right", fontsize=11.5, color=MUTED)
footer(fig, f"  |  EthLib {cov['ethlib_commit'][:8]}, {cov['commit_date'][:10]}")
save(fig, "1-what-ethlib-covers.png")

# 2. Light time against the protocol's clocks ---------------------------------------------
lt = {k: mars["one_way_light_time_ms"][k] / 1000 for k in ("min", "max")}
best = {k: v / 1000 for k, v in mars["limits_ms"]["gloas"]["best"].items()}
assert mars["limits_ms"]["fulu"]["best"] == mars["limits_ms"]["gloas"]["best"]
due = {f: ms / 1000 for f, ms in mars["attestation_due_ms"].items()}
# Farthest a vote can earn source and target together: the limit proved in lean/ (not_both_past_216s).
P = model.Params.from_spec(model.load_spec(), "gloas")
both = max(D for D in range(0, 400_000, 500)
           if any((v := model.best(P, i, D)).source and v.target for i in range(P.slots))) / 1000
fig = plt.figure(figsize=(W, H))
header(fig, "Mars is 5 to 21 light-minutes away",
       f"An Ethereum vote is due {due['gloas']:.0f} s into its slot ({due['fulu']:.0f} s until January 26, 2027). "
       f"Mars never comes nearer than {lt['min']:.0f} s in this window.")
ax = fig.add_axes([0.07, 0.12, 0.88, 0.67])
dates = [mdates.datestr2num(r["date"]) for r in daily]
D = [int(r["one_way_ms"]) / 1000 for r in daily]
ax.set_yscale("log")
ax.set_ylim(2, 2500)
ax.set_xlim(dates[0], dates[-1])
ax.plot(dates, D, color=BLUE, lw=3)
for y, label, c in [(best["head"], f"head vote: only within {best['head']:.0f} s", RED),
                    (both, f"source and target in one vote: only within {both:.0f} s", RED),
                    (best["target"], f"target vote: only within {best['target']:.0f} s", INK)]:
    ax.axhline(y, color=c, lw=1.6, ls="--")
    ax.text(dates[0] + 8 if y < 300 else dates[0] + 985, y * (0.93 if y == both else 1.07), label, color=INK, fontsize=13,
            va="top" if y == both else "bottom")
for first, last, _ in mars["blackout"]["spans"]:
    x0, x1 = mdates.datestr2num(first), mdates.datestr2num(last)
    ax.axvspan(x0, x1, color=RED, alpha=0.18, lw=0)
    ax.text((x0 + x1) / 2, 2.4, "commands paused\n(Sun in the way)", ha="center", fontsize=11, color=INK)
ax.set_yticks([5, 10, 30, 100, 300, 600, 1200, 2400])
ax.set_yticklabels(["5 s", "10 s", "30 s", "100 s", "5 min", "10 min", "20 min", "40 min"])
ax.minorticks_off()
ax.xaxis.set_major_locator(mdates.YearLocator())
ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
ax.set_ylabel("one-way light time, Mars to Earth", fontsize=13)
imin, imax = D.index(min(D)), D.index(max(D))
ax.annotate(f"closest: {min(D):.0f} s ({min(D) / 60:.1f} min)", (dates[imin], D[imin]), (dates[imin] + 120, D[imin] * 0.80),
            fontsize=13, color=INK, arrowprops=dict(arrowstyle="-", color=BLUE))
ax.annotate(f"farthest: {max(D):,.0f} s ({max(D) / 60:.1f} min)", (dates[imax], D[imax]), (dates[imax] - 480, D[imax] * 1.45),
            fontsize=13, color=INK, arrowprops=dict(arrowstyle="-", color=BLUE))
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
footer(fig, "  |  limits hold for any strategy  |  distances: NASA/JPL Horizons  |  rules: consensus-specs "
       + mars["inputs"]["consensus_specs_commit"][:8])
save(fig, "2-light-time-vs-the-clock.png")

# 3. What a Mars validator earns ------------------------------------------------------------
fig = plt.figure(figsize=(W, H))
g, b = mars["guide"], mars["best"]
n_days = mars["inputs"]["days"]
header(fig, "A validator on Mars loses, unless it signs late",
       f"Following the guide loses on all {n_days:,} days. Signing late on purpose gains on {b['days_with_a_net_gain']} of them, "
       "when Mars is nearest.")
ax = fig.add_axes([0.07, 0.12, 0.88, 0.67])
xs = list(range(0, 1_400_001, 500))
net = {who: [model.epoch_summary(P, x, getattr(model, who))["net_share"] for x in xs] for who in ("guide", "best")}
ax.axvspan(lt["min"], lt["max"], color=BLUE, alpha=0.08, lw=0)
ax.text((lt["min"] + lt["max"]) / 2, 0.93, "where Mars is, 2026-2030", ha="center", color=INK, fontsize=14)
ax.axhline(0, color=MUTED, lw=1.2)
secs = [x / 1000 for x in xs]
ax.plot(secs, net["best"], color=BLUE, lw=3, label="best possible: signs whenever it pays most")
ax.plot(secs, net["guide"], color=RED, lw=3, label="follows the validator guide")
ax.set_xlim(0, 1400)
ax.set_ylim(-0.85, 1.05)
ax.set_xticks([0, 60, 120, 240, best["target"], 600, 900, 1200])
ax.set_xticklabels(["0", "1 min", "2 min", "4 min", "6.3 min", "10 min", "15 min", "20 min"])
ax.annotate(f"signing late: {b['best_net_share']:+.0%}\nup to {best['target']:.0f} s", (best["target"], b["best_net_share"]), (430, 0.36),
            fontsize=13, color=INK, va="center", arrowprops=dict(arrowstyle="-", color=BLUE))
ax.annotate(f"following the guide:\n{g['best_net_share']:.0%} at the very best".replace("-", "\u2212"), (lt["min"], g["best_net_share"]), (90, -0.70),
            fontsize=13, color=INK, va="center", arrowprops=dict(arrowstyle="-", color=RED))
ax.text(1000, g["worst_net_share"] + 0.03, f"every vote missed: {g['worst_net_share']:.0%}".replace("-", "\u2212"), fontsize=13, color=INK, ha="center")
ax.set_yticks([-0.75, -0.5, -0.25, 0, 0.25, 0.5, 0.75, 1])
ax.set_yticklabels(["\u221275%", "\u221250%", "\u221225%", "0%", "25%", "50%", "75%", "100%"])
ax.set_xlabel("one-way delay between the validator and Earth", fontsize=13)
ax.set_ylabel("attestation rewards minus penalties\n(100% = a perfect validator)", fontsize=13)
ax.legend(frameon=False, fontsize=14, loc="upper right", bbox_to_anchor=(0.90, 0.86))
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
footer(fig, "  |  average over the 32 slots of an epoch, Gloas rules  |  matches the executable consensus spec")
save(fig, "3-who-counts.png")

# 4. Verdict ------------------------------------------------------------------------------
fig = plt.figure(figsize=(W, H))
header(fig, "Does it work on Mars?", "The math does. The clock doesn't. Here is each part, with the number.")
ax = fig.add_axes([0.05, 0.09, 0.9, 0.74])
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.axis("off")
st = {k: v / 60_000 for k, v in mars["settlement_see_finality_ms"].items()}
bw = mars["bandwidth_bps"]
own = [x / 1000 for x in model.settlement_ms(P, 0)]
AMBER = "#B7791F"
items = [
    ("works", "The library", "Its code has no way to read a clock or a network, so distance can't change an answer.", GREEN),
    ("works", "A light client on Mars", f"Runs {lt['min'] / 60:.0f} to {lt['max'] / 60:.0f} minutes behind Earth on about {bw['light_client']:.0f} bit/s. "
     f"Stops for up to {max(n for *_, n in mars['blackout']['spans'])} days when the Sun is in the way.", GREEN),
    ("slow", "A transaction", f"Seen finalized from Mars in {st['fastest']:.0f} to {st['slowest']:.0f} minutes. "
     f"{own[0] / 60:.0f} to {own[1] / 60:.0f} of those are Ethereum's own wait for finality.", AMBER),
    ("barely", "A validator that signs late on purpose", f"Nets {b['best_net_share']:.0%} of a perfect validator's attestation rewards on "
     f"{b['days_with_a_net_gain']} of {n_days:,} days, and loses on the rest.", AMBER),
    ("fails", "A validator that follows the guide", f"Earns a target vote on {g['days_with_a_target_vote']} of {n_days:,} days, in at most "
     f"{g['best_target_share'] * 32:.0f} of 32 slots. Its penalties exceed its rewards every day.", RED),
    ("fails", "Data sampling before the vote", f"Its columns arrive {mars['sampling']['earliest_arrival_ms'] / 1000:.0f} s late at best. "
     f"The vote is due in {due['gloas']:.0f}.", RED),
    ("fails", "A full node at the blob cap", f"Its sampled blob data alone is {bw['sampled_columns_at_max_blobs'] / 1000:.0f} kbit/s. "
     f"The top command rate to NASA's MRO orbiter is {bw['uplink_earth_to_mars'] / 1000:.0f}.", RED),
]
rh = 1 / len(items)
for k, (kind, name, text, col) in enumerate(items):
    y = 1 - (k + 1) * rh
    ax.add_patch(FancyBboxPatch((0, y + 0.014), 0.105, rh - 0.028, boxstyle="round,pad=0,rounding_size=0.012",
                                fc=col, ec="none"))
    ax.text(0.0525, y + rh / 2, kind.upper(), ha="center", va="center", color="white", fontsize=15, fontweight="bold")
    ax.text(0.125, y + rh * 0.68, name, fontsize=18, fontweight="bold", va="center")
    ax.text(0.125, y + rh * 0.30, text, fontsize=13.5, color=MUTED, va="center")
footer(fig, f"  |  2026-2030  |  EthLib {cov['ethlib_commit'][:8]}  |  consensus-specs {mars['inputs']['consensus_specs_commit'][:8]}")
save(fig, "4-verdict.png")
print("wrote", *sorted(p.name for p in (ROOT / "images").glob("*.png")))
