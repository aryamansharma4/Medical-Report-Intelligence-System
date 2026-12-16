from pathlib import Path
from typing import Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def save_trend_chart(
    test_name: str,
    labels: list[str],
    values: list[Optional[float]],
    output_path: str | Path,
    unit: Optional[str] = None,
) -> Path:
    """Render a patient lab trend line chart to a PNG file using Matplotlib."""
    valid_points = [(lbl, val) for lbl, val in zip(labels, values) if val is not None]
    if not valid_points:
        raise ValueError(f"No numeric points available to plot for '{test_name}'.")

    x_labels = [p[0] for p in valid_points]
    y_values = [p[1] for p in valid_points]

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(x_labels, y_values, marker="o", linewidth=2, color="#1d6fa5")
    ax.set_title(f"{test_name} Trend")
    ax.set_xlabel("Report Date")
    ax.set_ylabel(unit or "Value")
    ax.grid(True, linestyle="--", alpha=0.4)
    fig.autofmt_xdate(rotation=25)
    fig.tight_layout()

    dest = Path(output_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(dest, dpi=120)
    plt.close(fig)
    return dest
