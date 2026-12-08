import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

# Same seed and number of resamples in every notebook
n_boot = 10000
# One colourblind-safe colour per model, given in alphabetical model order
palette = ["#0072B2", "#D55E00", "#009E73", "#AA3377"]
# Two greys for paired conditions: the first (old) light, the second dark
condition_palette = ["#BBBBBB", "#555555"]
# BIRD difficulty labels, in the order they are plotted
levels = {1: "simple", 2: "moderate", 3: "challenging"}


def set_paper_style():
    """Size every figure for one journal column (3.5 inches wide)."""
    sns.set_theme(style="ticks", context="paper")
    plt.rcParams.update({
        "figure.figsize": (3.5, 2.6),
        "figure.dpi": 150,
        "font.size": 8,
        "axes.titlesize": 9,
        "axes.labelsize": 8,
        "xtick.labelsize": 7,
        "ytick.labelsize": 7,
        "legend.fontsize": 7,
        "legend.frameon": False,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
    })


def boot_frame(data, by, metrics, rng, cluster=None):
    """Bootstrap means of the metrics per group, one row per resample.

    Questions are resampled with replacement inside each group, or whole
    clusters (e.g. databases) when cluster names a column. All metrics
    share the same resample.
    """
    parts = []
    for keys, rows in data.groupby(by):
        # One unit per question, or one per cluster with its sums and size
        units = rows.groupby(cluster if cluster else np.arange(len(rows)))
        sums = units[metrics].sum().to_numpy(dtype=float)
        sizes = units.size().to_numpy()
        picks = rng.integers(0, len(sums), size=(n_boot, len(sums)))
        means = sums[picks].sum(axis=1) / sizes[picks].sum(axis=1)[:, None]
        part = pd.DataFrame(means, columns=metrics)
        parts.append(part.assign(**dict(zip(by, keys))))
    return pd.concat(parts, ignore_index=True)


def boot_ci(boots, by, metric):
    """95% CI per group, read from the bootstrap means."""
    return boots.groupby(by)[metric].quantile([0.025, 0.975]).unstack()


def box_plot(ax, boots, x, y, hue, order, hue_order, colours,
             legend="auto"):
    """Vertical boxes of bootstrap means, one per category on the x axis.

    The box is the middle 50% of resamples, the line the median and the
    whiskers the 95% CI, so the whiskers match the CIs in the tables.
    """
    sns.boxplot(data=boots, x=x, y=y, hue=hue, order=order,
                hue_order=hue_order, palette=colours, whis=(2.5, 97.5),
                showfliers=False, width=0.7, linewidth=0.8,
                legend=legend, ax=ax)
    ax.set(xlabel="")
    # Tilt the labels so long model names do not overlap
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    # The legend entries name themselves, a title only adds clutter
    if ax.get_legend():
        ax.get_legend().set_title(None)


def metric_boxes(boots, x, hue, order, hue_order, colours, title, path):
    """EX (left) and Soft F1 (right) as box plots, saved to path."""
    fig, axes = plt.subplots(1, 2, figsize=(7, 2.8), sharey=True)
    for ax, metric, label in [(axes[0], "ex", "Execution accuracy (EX)"),
                              (axes[1], "soft_f1", "Soft F1")]:
        # Always a legend, also when the colours repeat the x labels
        box_plot(ax, boots, x, metric, hue, order, hue_order, colours,
                 legend=True)
        ax.set(ylim=(0, 1), ylabel="", title=label)
    axes[0].set_ylabel("Score")
    # One legend is enough, the two panels share it
    if axes[1].get_legend():
        axes[1].get_legend().remove()
    # Lift the main title clear of the panel titles
    fig.suptitle(title, fontsize=9, y=1.04)
    fig.savefig(path)
    plt.show()


def metric_heatmaps(data, rows, cols, row_order, col_order, title, path):
    """Mean EX (left) and Soft F1 (right) per cell as heatmaps, saved to path."""
    fig, axes = plt.subplots(1, 2, figsize=(7, 2.4), sharey=True)
    for ax, metric, label in [(axes[0], "ex", "Execution accuracy (EX)"),
                              (axes[1], "soft_f1", "Soft F1")]:
        table = data.pivot_table(index=rows, columns=cols, values=metric)
        table = table.reindex(index=row_order, columns=col_order)
        # Fixed 0 to 1 scale so heatmaps from different runs compare
        sns.heatmap(table, vmin=0, vmax=1, cmap="coolwarm", annot=True,
                    fmt=".2f", cbar=ax is axes[1], ax=ax)
        ax.set(title=label, xlabel="", ylabel="")
    fig.suptitle(title, fontsize=9, y=1.04)
    fig.savefig(path)
    plt.show()


def metric_lines(data, x, hue, order, hue_order, colours, title, path):
    """Mean EX (left) and Soft F1 (right) as dots joined by lines, saved to path.

    One line per hue group, so a falling line shows the score going down
    from one x category to the next.
    """
    fig, axes = plt.subplots(1, 2, figsize=(7, 2.6), sharey=True)
    for ax, metric, label in [(axes[0], "ex", "Execution accuracy (EX)"),
                              (axes[1], "soft_f1", "Soft F1")]:
        sns.pointplot(data=data, x=x, y=metric, hue=hue, order=order,
                      hue_order=hue_order, palette=colours, errorbar=None,
                      dodge=0.2, markersize=4, linewidth=1, ax=ax)
        ax.set(title=label, xlabel="", ylabel="")
    axes[0].set_ylabel("Score")
    # One legend is enough, the two panels share it
    axes[1].get_legend().remove()
    axes[0].get_legend().set_title(None)
    fig.suptitle(title, fontsize=9, y=1.04)
    fig.savefig(path)
    plt.show()
