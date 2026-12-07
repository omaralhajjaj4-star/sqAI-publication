import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns

# Same seed and number of resamples in every notebook
n_boot = 10000
# One colourblind-safe colour per model, given in alphabetical model order
palette = ["#0072B2", "#D55E00", "#009E73", "#AA3377"]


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


def bootstrap_ci(scores, rng):
    """95% CI of the mean, resampling the scores with replacement."""
    scores = np.asarray(scores)
    boots = rng.choice(scores, size=(n_boot, len(scores))).mean(axis=1)
    return np.percentile(boots, [2.5, 97.5])
