import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
csv_path = ROOT_DIR / "assets" / "results" / "results.csv"
save_path = ROOT_DIR / "assets" / "results" / "results.png"

df = pd.read_csv(csv_path)
df.columns = [c.strip() for c in df.columns]

fig, axes = plt.subplots(2, 5, figsize=(16, 6.5), dpi=300)
fig.subplots_adjust(hspace=0.35, wspace=0.3)

metrics = [
    ('train/box_loss', 'train/box_loss', '#1f77b4'),
    ('train/cls_loss', 'train/cls_loss', '#1f77b4'),
    ('train/dfl_loss', 'train/dfl_loss', '#1f77b4'),
    ('metrics/precision(B)', 'metrics/precision(B)', '#2ca02c'),
    ('metrics/recall(B)', 'metrics/recall(B)', '#2ca02c'),
    ('val/box_loss', 'val/box_loss', '#ff7f0e'),
    ('val/cls_loss', 'val/cls_loss', '#ff7f0e'),
    ('val/dfl_loss', 'val/dfl_loss', '#ff7f0e'),
    ('metrics/mAP50(B)', 'metrics/mAP50(B)', '#2ca02c'),
    ('metrics/mAP50-95(B)', 'metrics/mAP50-95(B)', '#2ca02c')
]

epochs = df['epoch']

for idx, (col, title, color) in enumerate(metrics):
    ax = axes[idx // 5, idx % 5]
    ax.plot(epochs, df[col], color=color, linewidth=2.0)
    ax.set_title(title, fontsize=10, fontweight='bold', pad=8)
    ax.set_xlabel('epoch', fontsize=8)
    ax.grid(True, linestyle='--', alpha=0.5)
    ax.tick_params(labelsize=8)

plt.tight_layout()
plt.savefig(save_path, dpi=300, bbox_inches='tight')
print(f"Generated results.png successfully at: {save_path}")
