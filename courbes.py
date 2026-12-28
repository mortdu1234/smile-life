"""
Trace la progression d'un ou plusieurs modèles.

    pip install matplotlib
    python courbes.py v2.csv autre.csv
"""
import csv
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PLOTS = [("victoires_pct", "Victoires (%)"), ("ecart_smiles", "Écart moyen de smiles"),
         ("poids_max", "Plus grand poids (valeur absolue)"), ("erreurs", "Erreurs moteur par partie")]

files = sys.argv[1:] or ["progression.csv"]
fig, axes = plt.subplots(2, 2, figsize=(12, 8))
for path in files:
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    x = [int(r["parties"]) for r in rows]
    for ax, (key, title) in zip(axes.flat, PLOTS):
        ax.plot(x, [float(r[key]) for r in rows], marker="o", label=path)
        ax.set_title(title)
        ax.set_xlabel("Parties d'entraînement")
        ax.grid(alpha=0.3)
axes[0, 0].set_ylim(0, 100)
axes[0, 0].legend()
fig.tight_layout()
fig.savefig("courbes.png", dpi=130)
print("Graphique enregistré : courbes.png")
