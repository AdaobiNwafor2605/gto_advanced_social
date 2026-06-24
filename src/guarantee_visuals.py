"""
Notebook visuals for the guarantee chain: point CPI -> uncapped guarantee -> capped guarantee.

Drop any of these into a notebook cell. They take plain numbers so you can wire them
to your actual results (alloc.cpi_point, cap_result.cpi_uncapped, cap_result.cpi_capped, etc.)
rather than the hardcoded demo values here.

Four options, each suited to a slightly different message:
  1. number_line     -> the single clearest view: three markers on one CPI axis, gaps labelled.
  2. waterfall       -> shows the chain as a build-up: point, + safety margin, + cap lift.
  3. stacked_bar     -> blended bar split into its components, good for "what makes up the guarantee".
  4. platform_ranges -> per-platform point vs guarantee, shows where the cap bites.
"""

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker


# ---- Demo numbers (replace with your real ones) ----
POINT      = 1.94   # blended point CPI
UNCAPPED   = 5.45   # blended P20 guarantee, before the cap
CAPPED     = 6.41   # blended guarantee after the contribution cap fires
CEILING    = None   # optional: a rough commercial ceiling to draw as a reference line

PER_PLATFORM = {            # platform: (point_cpi, guarantee_cpi)
    "Meta":     (2.39, 7.92),
    "TikTok":   (2.42, 7.13),
    "Snapchat": (1.29, 3.14),
}


def _gbp(x, _=None):
    return f"£{x:.2f}"


def number_line(point=POINT, uncapped=UNCAPPED, capped=CAPPED, ceiling=CEILING):
    """
    The clearest single view. One horizontal CPI axis, three markers, gaps annotated.
    Reads left-to-right: expected cost -> conservative promise -> capped promise.
    """
    fig, ax = plt.subplots(figsize=(9, 2.6))

    lo = point * 0.8
    hi = max(capped, ceiling or 0) * 1.12
    ax.set_xlim(lo, hi)
    ax.set_ylim(0, 1)
    ax.get_yaxis().set_visible(False)
    for s in ["left", "right", "top"]:
        ax.spines[s].set_visible(False)
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(_gbp))
    ax.set_xlabel("Cost per install (CPI)")

    # the three points
    pts = [(point, "Point\n(expected)", "#185FA5"),
           (uncapped, "Guarantee\n(uncapped P20)", "#BA7517"),
           (capped, "Guarantee\n(capped — quoted)", "#993C1D")]
    for x, label, colour in pts:
        ax.plot(x, 0.5, "o", ms=14, color=colour, zorder=3)
        ax.annotate(f"£{x:.2f}", (x, 0.5), xytext=(0, 16), textcoords="offset points",
                    ha="center", fontsize=11, fontweight="bold", color=colour)
        ax.annotate(label, (x, 0.5), xytext=(0, -34), textcoords="offset points",
                    ha="center", fontsize=9, color=colour)

    # gap brackets
    _gap(ax, point, uncapped, 0.78, "safety margin\n(price of confidence)")
    _gap(ax, uncapped, capped, 0.78, "cap lift\n(thin-platform guard)", colour="#993C1D")

    if ceiling:
        ax.axvline(ceiling, ls="--", color="#5F5E5A", lw=1)
        ax.annotate("rough ceiling", (ceiling, 0.08), ha="center", fontsize=8, color="#5F5E5A")

    ax.set_title("Subway blended CPI — point to quoted guarantee", fontsize=12, loc="left")
    plt.tight_layout()
    plt.show()


def _gap(ax, x0, x1, y, label, colour="#854F0B"):
    ax.annotate("", (x1, y), (x0, y),
                arrowprops=dict(arrowstyle="<->", color=colour, lw=1.2))
    ax.annotate(label, ((x0 + x1) / 2, y), xytext=(0, 6), textcoords="offset points",
                ha="center", fontsize=8, color=colour)


def waterfall(point=POINT, uncapped=UNCAPPED, capped=CAPPED):
    """
    Build-up view: start at the point estimate, add the safety margin to reach the
    uncapped guarantee, add the cap lift to reach the quoted guarantee.
    Good for explaining WHY the quoted number is higher than the expected cost.
    """
    steps = ["Point\n(expected)", "+ safety\nmargin", "+ cap\nlift", "Quoted\nguarantee"]
    # cumulative levels
    base = [0, point, uncapped, 0]
    rise = [point, uncapped - point, capped - uncapped, capped]
    colours = ["#185FA5", "#BA7517", "#993C1D", "#0F6E56"]

    fig, ax = plt.subplots(figsize=(8, 4.2))
    for i, (b, r, c) in enumerate(zip(base, rise, colours)):
        ax.bar(i, r, bottom=b, color=c, width=0.6, zorder=3)
        top = b + r
        ax.annotate(f"£{top:.2f}" if i in (0, 3) else f"+£{r:.2f}",
                    (i, top), xytext=(0, 5), textcoords="offset points",
                    ha="center", fontsize=10, fontweight="bold", color=c)
    ax.set_xticks(range(4))
    ax.set_xticklabels(steps, fontsize=9)
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(_gbp))
    ax.set_ylabel("CPI")
    for s in ["right", "top"]:
        ax.spines[s].set_visible(False)
    ax.set_title("How the quoted guarantee is built", fontsize=12, loc="left")
    plt.tight_layout()
    plt.show()


def platform_ranges(per_platform=PER_PLATFORM, blended_point=POINT, blended_guar=CAPPED):
    """
    Per-platform: point CPI (dot) to guarantee CPI (dot), connected by a line.
    Shows the conservatism gap per platform and where Snapchat sits (narrow gap, low guarantee
    -> the reason the cap exists). Blended shown at the bottom for reference.
    """
    names = list(per_platform.keys()) + ["", "BLENDED"]
    fig, ax = plt.subplots(figsize=(8.5, 0.7 * len(names) + 1))

    for i, name in enumerate(per_platform):
        pt, guar = per_platform[name]
        y = len(names) - 1 - i
        ax.plot([pt, guar], [y, y], color="#B4B2A9", lw=2, zorder=1)
        ax.plot(pt, y, "o", ms=11, color="#185FA5", zorder=3)
        ax.plot(guar, y, "o", ms=11, color="#993C1D", zorder=3)
        ax.annotate(f"£{pt:.2f}", (pt, y), xytext=(0, 9), textcoords="offset points",
                    ha="center", fontsize=8, color="#185FA5")
        ax.annotate(f"£{guar:.2f}", (guar, y), xytext=(0, 9), textcoords="offset points",
                    ha="center", fontsize=8, color="#993C1D")

    # blended row
    yb = 0
    ax.plot([blended_point, blended_guar], [yb, yb], color="#0F6E56", lw=2.5, zorder=1)
    ax.plot(blended_point, yb, "D", ms=11, color="#185FA5", zorder=3)
    ax.plot(blended_guar, yb, "D", ms=11, color="#0F6E56", zorder=3)
    ax.annotate(f"£{blended_point:.2f}", (blended_point, yb), xytext=(0, 9),
                textcoords="offset points", ha="center", fontsize=8, color="#185FA5")
    ax.annotate(f"£{blended_guar:.2f}", (blended_guar, yb), xytext=(0, 9),
                textcoords="offset points", ha="center", fontsize=8, color="#0F6E56")

    ax.set_yticks(range(len(names)))
    ax.set_yticklabels(names[::-1], fontsize=10)
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(_gbp))
    ax.set_xlabel("CPI  (blue = point / expected, red = guarantee)")
    ax.set_xlim(0, max(g for _, g in per_platform.values()) * 1.15)
    for s in ["right", "top"]:
        ax.spines[s].set_visible(False)
    ax.set_title("Point vs guarantee, per platform", fontsize=12, loc="left")
    plt.tight_layout()
    plt.show()


def distribution(draws, point=POINT, uncapped=UNCAPPED, capped=CAPPED, ceiling=CEILING,
                 label="Blended"):
    """
    The honest view: the full distribution of simulated campaign CPIs, with the
    point estimate and the guarantee(s) marked on it. Shows WHERE the guarantee
    sits in the spread -- i.e. that the P20 is out in the pessimistic tail, and
    how much of the distribution falls on the better side of the quoted number.

    `draws` is the raw array of bootstrap CPI outcomes (one per simulated campaign),
    e.g. spend_total / bootstrap_installs_array. NOT the summary numbers.
    """
    import numpy as np
    draws = np.asarray(draws, dtype=float)
    draws = draws[np.isfinite(draws) & (draws > 0)]

    fig, ax = plt.subplots(figsize=(9, 4.4))
    ax.hist(draws, bins=60, color="#B5D4F4", edgecolor="#85B7EB", linewidth=0.5, zorder=2)

    def mark(x, colour, text, ls="-"):
        ax.axvline(x, color=colour, lw=2, ls=ls, zorder=4)
        ax.annotate(text, (x, ax.get_ylim()[1] * 0.96), xytext=(4, 0),
                    textcoords="offset points", ha="left", va="top",
                    fontsize=9, color=colour, fontweight="bold", rotation=90)

    mark(point, "#185FA5", f"point £{point:.2f}")
    mark(uncapped, "#BA7517", f"uncapped guarantee £{uncapped:.2f}")
    mark(capped, "#993C1D", f"quoted (capped) £{capped:.2f}", ls="--")
    if ceiling:
        mark(ceiling, "#5F5E5A", f"ceiling £{ceiling:.2f}", ls=":")

    # shade the region you'd BEAT (better than the quoted guarantee)
    ax.axvspan(draws.min(), capped, color="#9FE1CB", alpha=0.18, zorder=1)
    share_better = (draws <= capped).mean() * 100
    ax.annotate(f"{share_better:.0f}% of simulated outcomes\nbeat the quoted guarantee",
                (draws.min() + (capped - draws.min()) * 0.5, ax.get_ylim()[1] * 0.5),
                ha="center", fontsize=9, color="#0F6E56")

    ax.xaxis.set_major_formatter(mticker.FuncFormatter(_gbp))
    ax.set_xlabel("Simulated campaign CPI")
    ax.set_ylabel("Number of simulated campaigns")
    for s in ["right", "top"]:
        ax.spines[s].set_visible(False)
    ax.set_title(f"{label}: where the guarantee sits in the outcome distribution",
                 fontsize=12, loc="left")
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    import numpy as np
    number_line()
    waterfall()
    platform_ranges()
    rng = np.random.default_rng(0)
    demo_draws = rng.lognormal(mean=0.8, sigma=0.7, size=10000)
    distribution(demo_draws)