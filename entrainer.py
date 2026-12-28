"""
Entraîne un bot par blocs et l'évalue après chaque bloc (modèle figé, sans
exploration). Une ligne par évaluation est ajoutée dans un fichier CSV.
 
    python entrainer.py --model saves/v2.json --csv v2.csv
"""
import argparse
import contextlib
import csv
import os
import random
import shutil
 
from bots import simulate
from backend.userIo.learningModel import get_shared_model
 
FIELDS = ["parties", "victoires_pct", "egalites_pct", "ecart_smiles",
          "tours", "erreurs", "poids_max", "nb_poids"]
 
 
def play(args, index, total, training):
    eps = (args.epsilon_start, args.epsilon_end) if training else (0.0, 0.0)
    with open(os.devnull, "w") as null, contextlib.redirect_stdout(null):
        return simulate(
            args.bot, args.opponent if not training else args.train_opponent,
            model_path=args.model, epsilon_start=eps[0], epsilon_end=eps[1],
            game_index=index, total_games=total, training=training,
        )
 
 
def evaluate(args):
    state = random.getstate()
    random.seed(args.eval_seed)  # mêmes graines à chaque évaluation
    wins = ties = gap = turns = errors = 0
    for i in range(args.eval_games):
        result = play(args, i, args.eval_games, training=False)
        scores = {p["name"]: p for p in result["players"]}
        me, other = scores["Bot-Alpha"], scores["Bot-Beta"]
        wins += me["is_winner"] and not result["tie"]
        ties += result["tie"]
        gap += me["smiles"] - other["smiles"]
        turns += result["turns"]
        errors += result["errors"]
    random.setstate(state)
 
    model = get_shared_model(args.model)
    n = args.eval_games
    return {
        "parties": model.episodes,
        "victoires_pct": 100 * wins / n,
        "egalites_pct": 100 * ties / n,
        "ecart_smiles": gap / n,
        "tours": turns / n,
        "erreurs": errors / n,
        "poids_max": max((abs(w) for w in model.weights.values()), default=0.0),
        "nb_poids": len(model.weights),
    }
 
 
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--csv", default="progression.csv")
    p.add_argument("--bot", default="learning_expert")
    p.add_argument("--train-opponent", default="random")
    p.add_argument("--opponent", default="random", help="adversaire d'évaluation")
    p.add_argument("--blocks", type=int, default=20)
    p.add_argument("--train-games", type=int, default=100)
    p.add_argument("--eval-games", type=int, default=100)
    p.add_argument("--eval-seed", type=int, default=12345)
    p.add_argument("--epsilon-start", type=float, default=0.3)
    p.add_argument("--epsilon-end", type=float, default=0.05)
    args = p.parse_args()
 
    get_shared_model(args.model)
    new_file = not os.path.exists(args.csv)
    with open(args.csv, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        total = args.blocks * args.train_games
        for block in range(args.blocks + 1):
            if block:  # le bloc 0 mesure le point de départ
                start = (block - 1) * args.train_games
                for i in range(args.train_games):
                    play(args, start + i, total, training=True)
                get_shared_model(args.model).flush()
            row = evaluate(args)
            # copie du modèle évalué, pour pouvoir revenir au meilleur bloc
            if os.path.exists(args.model):
                base, ext = os.path.splitext(args.model)
                shutil.copy(args.model, f"{base}_{row['parties']}{ext}")
            writer.writerow(row)
            f.flush()
            print(f"bloc {block}/{args.blocks} : {row['victoires_pct']:.0f} % de victoires, "
                  f"écart {row['ecart_smiles']:+.1f}, poids max {row['poids_max']:.2f}")
 
 
if __name__ == "__main__":
    main()
 