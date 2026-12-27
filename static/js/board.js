// ═══════════════════════════════════════════════════════════
//  board.js — Logique du plateau
//  Dépendances : window.GAME_ID, window.PSEUDO, window.IS_MY_TURN
//  (injectés par board.html via un <script> inline Jinja)
// ═══════════════════════════════════════════════════════════

// ── Helpers ──────────────────────────────────────────────────────────────
function dispatchOpenCard(card, context) {
  if (typeof window.openCard === "function") {
    window.openCard(card, context);
  } else {
    console.warn("openCard pas encore chargé");
  }
}

// ── Listener délégué — cartes HTML classiques (.clickable-card) ──────────
// Couvre les cartes générées par Jinja au chargement initial
document.addEventListener("click", function(e) {
  const card_el = e.target.closest(".clickable-card");
  if (!card_el) return;
  const raw     = card_el.dataset.card;
  const context = card_el.dataset.context;
  if (!raw || !context) return;
  try {
    dispatchOpenCard(JSON.parse(raw), context);
  } catch(err) {
    console.error("Erreur parsing carte :", err, raw);
  }
});

// ── Listener délégué — composant <game-card> ──────────────────────────────
// Couvre les cartes injectées dynamiquement par updateBoard / GameCard.create()
document.addEventListener("card-click", function(e) {
  const { raw, context } = e.detail ?? {};
  if (!raw || !context) return;
  dispatchOpenCard(raw, context);
});

// ── Historique ───────────────────────────────────────────────────────────
const ACTION_ICONS = {
  draw:    '🂠',
  play:    '🃏',
  discard: '🗑️',
  turn:    '🔄',
};

function renderHistory(entries) {
  console.log("entree historique", entries);
  const list = document.getElementById('history-list');
  if (!list) return; // Sécurité au cas où l'élément n'existe pas dans le DOM
  if (!entries || entries.length === 0) return;
  
  list.innerHTML = '';
  
  // On prend les 10 derniers éléments et on les inverse pour afficher le plus récent en haut
  entries.slice(-10).reverse().forEach((entry, i) => {
    const div = document.createElement('div');
    
    // Le premier élément (i === 0) est le plus récent suite au .reverse()
    div.className = 'history-entry' + (i === 0 ? ' latest' : '');
    
    // Sécurité : On gère si l'entrée est une simple String ou un Objet
    const isObject = typeof entry === 'object' && entry !== null;
    const actionType = isObject ? entry.action : null;
    const textContent = isObject ? entry.text : entry; // Si c'est une string, on prend directement la valeur
    
    // Récupération de l'icône dans votre dictionnaire ACTION_ICONS
    const icon = (typeof ACTION_ICONS !== 'undefined' && ACTION_ICONS[actionType]) ? ACTION_ICONS[actionType] : '▸';
    
    div.innerHTML = `<span class="h-icon">${icon}</span><span class="h-text">${textContent}</span>`;
    list.appendChild(div);
  });
}

// ── Écran de résultat (partie terminée) ──────────────────────────────────
function renderResultOverlay(state) {
  const overlay = document.getElementById('result-overlay');
  if (!overlay) return;
  if (!state || !state.finished) {
    overlay.classList.add('hidden');
    overlay.setAttribute('aria-hidden', 'true');
    return;
  }

  const ranking = Array.isArray(state.ranking) ? state.ranking : [];
  const winners = Array.isArray(state.winners) ? state.winners : [];

  const subtitle = document.getElementById('result-subtitle');
  if (subtitle) {
    if (winners.length > 1) {
      subtitle.textContent = `🤝 Égalité : ${winners.join(' et ')}`;
    } else if (winners.length === 1) {
      subtitle.textContent = `🏆 Vainqueur : ${winners[0]}`;
    } else {
      subtitle.textContent = '';
    }
  }

  const list = document.getElementById('result-ranking');
  if (list) {
    list.innerHTML = '';
    ranking.forEach((entry, index) => {
      const row = document.createElement('div');
      row.className = 'result-row' + (winners.includes(entry.name) ? ' winner' : '');

      const rank = document.createElement('span');
      rank.className = 'result-rank';
      rank.textContent = `#${index + 1}`;

      const name = document.createElement('span');
      name.className = 'result-name';
      name.textContent = entry.name ?? '?';
      if (entry.is_bot) {
        const bot = document.createElement('span');
        bot.className = 'result-bot';
        bot.textContent = ' 🤖' + (entry.bot_type ? ` (${entry.bot_type})` : '');
        name.appendChild(bot);
      }

      const smiles = document.createElement('span');
      smiles.className = 'result-smiles';
      smiles.textContent = `${entry.smiles ?? 0} 😊`;

      row.append(rank, name, smiles);
      list.appendChild(row);
    });
  }

  overlay.classList.remove('hidden');
  overlay.setAttribute('aria-hidden', 'false');
}

// ── Piocher ──────────────────────────────────────────────────────────────
async function drawCard() {
  if (!window.IS_MY_TURN) return;
  const res = await fetch(`${window.BASE_URL}/game/${window.GAME_ID}/draw`, { method: 'POST' });
  const data = await res.json();
  if (!data.ok) { if (data.state) updateBoard(data.state); alert(data.error); return; }
  if (data.state) updateBoard(data.state);
}

// ── Passer le tour ───────────────────────────────────────────────────────
async function skipTurn() {
  if (!window.IS_MY_TURN) return;
  const btn = document.getElementById('btn-skip');
  if (btn) btn.disabled = true;
  const res = await fetch(`${window.BASE_URL}/game/${window.GAME_ID}/skip`, { method: 'POST' });
  const data = await res.json();
  if (!data.ok) { alert(data.error); if (btn) btn.disabled = false; return; }
  if (data.state) updateBoard(data.state);
}
window.skipTurn = skipTurn;

async function stopArcEnCiel() {
  if (!window.IS_MY_TURN) return;
  const btn = document.getElementById('btn-arc-en-ciel');
  if (btn) btn.disabled = true;
  const res = await fetch(`${window.BASE_URL}/game/${window.GAME_ID}/stop-arc-en-ciel`, { method: 'POST' });
  const data = await res.json();
  if (!data.ok) { alert(data.error); if (btn) btn.disabled = false; return; }
  if (data.state) updateBoard(data.state);
}
window.stopArcEnCiel = stopArcEnCiel;

// ── Terminer le tour ─────────────────────────────────────────────────────
async function finishTurn() {
  if (!window.IS_MY_TURN) return;
  const btn = document.getElementById('btn-finish-turn');
  if (btn) btn.disabled = true;
  const res = await fetch(`${window.BASE_URL}/game/${window.GAME_ID}/finish-turn`, { method: 'POST' });
  const data = await res.json();
  if (!data.ok) { alert(data.error); if (btn) btn.disabled = false; return; }
  if (data.state) updateBoard(data.state);
}
window.finishTurn = finishTurn;

// ── Jouer une carte ──────────────────────────────────────────────────────
async function playCard(cardId) {
  if (!window.IS_MY_TURN) return;
  const res = await fetch(`${window.BASE_URL}/game/${window.GAME_ID}/place`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ card_id: cardId }),
  });
  const data = await res.json();
  if (!data.ok) { alert(data.error); return; }
  if (data.state) updateBoard(data.state);
  if (data.io) window.dispatchEvent(new CustomEvent("io-message", { detail: data.io }));
}
window.playCard = playCard;

// ── Défausser une carte ───────────────────────────────────────────────────
async function discardCard(cardId) {
  if (!window.IS_MY_TURN) return;
  const res = await fetch(`${window.BASE_URL}/game/${window.GAME_ID}/discard`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ card_id: cardId }),
  });
  const data = await res.json();
  if (!data.ok) { alert(data.error); return; }
}
window.discardCard = discardCard;

// ── updateBoard : met à jour le plateau sans recharger la page ───────────
window.updateBoard = function(state) {
  console.log('Mise à jour plateau debut:', state.players.map(p => ({
    name: p.name ?? '?',
    is_bot: p.is_bot ?? false,
    cartes_posees: Object.keys(p.cards ?? {}).length,
    hand: p.hand?.length ?? 'masquée'
  })));
  if (!state) return;

  const finished = !!state.finished;
  renderResultOverlay(state);

  // Capture des rectangles sources avant reconstruction (animations de cartes)
  if (window.CardPlayAnimation && typeof window.CardPlayAnimation.beforeUpdate === 'function') {
    window.CardPlayAnimation.beforeUpdate(state);
  }

  // Indicateur de tour (nav)
  const isMyTurn = !finished && !window.IS_OBSERVER && state.current_player?.name === window.PSEUDO;
  window.IS_MY_TURN = isMyTurn;
  const navTurn = document.getElementById("nav-turn");
  if (navTurn) {
    if (finished) {
      navTurn.className = "nav-turn other-turn";
      navTurn.textContent = "🏁 Partie terminée";
    } else {
      navTurn.className = "nav-turn " + (isMyTurn ? "my-turn" : "other-turn");
      navTurn.textContent = isMyTurn ? "✦ Votre tour" : ("Tour de " + (state.current_player?.name ?? "…"));
    }
  }

  // Historique
  if (state.history) renderHistory(state.history);

  // Scores
  const scoresList = document.getElementById("scores-list");
  if (scoresList && state.players) {
    scoresList.innerHTML = state.players.map(p => {
      const smiles = p.smiles ?? 0;
      const isMe   = p.name === window.PSEUDO;
      const avatar = p.is_bot ? '🤖' : (p.name?.[0] ?? '?').toUpperCase();
      return `<div class="score-row ${isMe ? 'me' : ''}${p.is_bot ? ' bot' : ''}">
        <div class="score-avatar">${avatar}</div>
        <span class="score-name">${p.name ?? '?'}${p.is_bot ? ' 🤖' : ''}</span>
        <span class="score-val">${smiles}</span>
        </div>`;
    }).join('');
  }

  // Mise à jour de la main (mes cartes)
  const myPlayer = state.players?.find(p => p.name === window.PSEUDO);
  const handEl = document.getElementById("my-hand-cards");
  if (handEl && myPlayer) {
    if (!myPlayer.hand || myPlayer.hand.length === 0) {
      handEl.innerHTML = '<span class="hand-empty">Aucune carte en main.</span>';
    } else {
      handEl.innerHTML = "";
      const context = isMyTurn ? "hand" : "view";
      myPlayer.hand.forEach(card => {
        const el = GameCard.create(card, { context, size: "md", clickable: true });
        handEl.appendChild(el);
      });
    }
  }

  // Mise à jour des cartes posées au centre de la table
  const centerEl = document.getElementById("center-cards");
  const centerCountEl = document.getElementById("center-count");
  if (centerEl) {
    const centerCards = state.center_cards_played ?? [];
    if (centerCountEl) {
      centerCountEl.textContent = `${centerCards.length} carte${centerCards.length !== 1 ? 's' : ''}`;
    }
    if (centerCards.length === 0) {
      centerEl.innerHTML = '<span class="hand-empty">Aucune carte au centre.</span>';
    } else {
      centerEl.innerHTML = "";
      centerCards.forEach(card => {
        const el = GameCard.create(card, { context: "center", size: "md", clickable: true });
        centerEl.appendChild(el);
      });
    }
  }

  // Mise à jour du deck et de la défausse
  const deckCount = document.querySelector(".deck-count");
  if (deckCount) {
    const raw = state.deck_count ?? state.deck ?? '?';
    deckCount.textContent = Array.isArray(raw) ? raw.length : raw;
  }
  // Mise à jour de la rivière
  const riverEl = document.getElementById("river-cards");
  if (riverEl) {
    const riverCards = state.river_deck ?? [];
    riverEl.innerHTML = "";
    riverCards.forEach(card => {
      const el = GameCard.create(card, { context: "river", size: "lg", clickable: true });
      riverEl.appendChild(el);
    });
    // Affiche/masque tout le bloc "Rivière" si le mode de jeu n'est pas River / plus de cartes
    const riverPile = riverEl.closest(".river-pile");
    if (riverPile) riverPile.style.display = riverCards.length > 0 ? "" : "none";
  }

  const discardSlot = document.getElementById("discard-card-slot");
  if (discardSlot) {
    discardSlot.innerHTML = "";
    if (state.last_discard) {
      const el = GameCard.create(state.last_discard, { context: "discard", size: "md", clickable: true });
      discardSlot.appendChild(el);
    } else {
      discardSlot.innerHTML = '<div class="deck-card defausse"><span class="defausse-empty">Vide</span></div>';
    }
  }

  // Mise à jour du bouton pioche (cliquable seulement si mon tour)
  const pileEl = document.querySelector(".deck-card.pioche");
  if (pileEl) {
    pileEl.classList.toggle("clickable", isMyTurn);
    pileEl.onclick = isMyTurn ? drawCard : null;
  }

  // Mise à jour du bouton "Arc-en-ciel"
  const arcBtn = document.getElementById('btn-arc-en-ciel');
  if (arcBtn) {
    const arcVal = state.game_state?.arc_en_ciel ?? 0;
    arcBtn.style.display = (isMyTurn && arcVal > 1) ? 'flex' : 'none';
    arcBtn.disabled = false;
  }

  // Mise à jour du bouton "Terminer le tour"
  const finishTurnBtn = document.getElementById('btn-finish-turn');
  if (finishTurnBtn) {
    const finishTurnStates = ['in_discarding', 'in_placing'];
    const showFinishTurn = isMyTurn && finishTurnStates.includes(state.turn_state);
    finishTurnBtn.style.display = showFinishTurn ? 'flex' : 'none';
    finishTurnBtn.disabled = false;
  }

  // Mise à jour du bouton "Passer le tour"
  const skipBtn   = document.getElementById('btn-skip');
  const skipBadge = document.getElementById('skip-badge');
  if (skipBtn && myPlayer) {
    const skipCount = myPlayer.skip_turn ?? 0;
    const canSkip   = isMyTurn && skipCount > 0;
    skipBtn.disabled = !canSkip;
    if (skipBadge) skipBadge.textContent = skipCount;
  }

  // Mise à jour sidebar état du jeu
  const statusBadge = document.querySelector(".status-badge");
  const turnInfo = document.querySelector(".turn-info");
  if (statusBadge && turnInfo) {
    if (finished) {
      statusBadge.className = "status-badge waiting";
      statusBadge.textContent = "🏁 Partie terminée";
      turnInfo.innerHTML = "Consultez le résultat";
    } else if (isMyTurn) {
      statusBadge.className = "status-badge active";
      statusBadge.textContent = "✦ Piochez ou agissez";
      turnInfo.innerHTML = "C'est <strong>votre tour</strong>";
    } else {
      statusBadge.className = "status-badge waiting";
      statusBadge.textContent = "⏳ En attente";
      turnInfo.innerHTML = `Tour de <strong>${state.current_player?.name ?? '…'}</strong>`;
    }
  }

  // ── Mise à jour du plateau (cartes posées) ──────────────────────────
  // Chaque colonne du plateau regroupe plusieurs groupes de PlayedCardGroup.
  const CATEGORY_GROUPS = {
    'vie-perso': ['vie_personnelle', 'children', 'animals'],
    'vie-pro': ['vie_professionnelle', 'salaries'],
    'acquisitions': ['acquisitions'],
    'malus': ['hardship'],
    'cartes-utilisees': ['salaries_used', 'special', 'other'],
  };

  if (state.players) {
    state.players.forEach(player => {
      if (!player?.name) return;   // garde : ignore tout joueur sans nom
      const isMe = player.name === window.PSEUDO;
      const isCurrent = player.name === state.current_player?.name;

      // Info col : smiles + main adversaire
      const infoEl = document.getElementById(`info-${player.name}`);
      if (infoEl) {
        const smiles = player.smiles ?? 0;
        const handCount = player.hand_count ?? 0;
        infoEl.querySelector('.player-stats').textContent =
          `😊 ${smiles} smiles · ${handCount} carte${handCount !== 1 ? 's' : ''}`;

        // Mini cartes adversaire
        const miniEl = infoEl.querySelector('.opponent-hand-mini');
        if (miniEl) {
          miniEl.innerHTML = Array(handCount).fill(
            '<div class="game-card face-down"></div>'
          ).join('');
        }

        // Tag tour
        const tagEl = infoEl.querySelector('.current-turn-tag');
        if (tagEl) tagEl.style.display = isCurrent && !isMe ? '' : 'none';

        // Carte de rôle : recréée à chaque update (rôle assigné en cours de
        // partie, ou simplement pour rester synchro avec l'état serveur).
        let roleEl = document.getElementById(`role-${player.name}`);
        if (player.role) {
          const context = isMe ? "role" : "other";
          const newRoleEl = GameCard.create(player.role, { context, size: "role", clickable: true });
          newRoleEl.id = `role-${player.name}`;
          newRoleEl.classList.add("role-card-mini");
          if (roleEl) {
            roleEl.replaceWith(newRoleEl);
          } else {
            infoEl.appendChild(newRoleEl);
          }
        } else if (roleEl) {
          roleEl.remove();
        }
      }

      // Cellules de catégories
      Object.entries(CATEGORY_GROUPS).forEach(([cat, groupKeys]) => {
        const cell = document.getElementById(`cell-${player.name}-${cat}`);
        if (!cell) return;
        const cards = groupKeys.flatMap(key => player.groupe?.[key] ?? []);
        if (cards.length === 0) {
          cell.innerHTML = '<span class="cell-empty">—</span>';
        } else {
          cell.innerHTML = "";
          cards.forEach(card => {
            const el = GameCard.create(card, { context: "played", size: "lg", clickable: true });
            cell.appendChild(el);
          });
        }
      });
    });
  }

  // Détection des nouvelles actions et animations (après reconstruction)
  if (window.CardPlayAnimation && typeof window.CardPlayAnimation.afterUpdate === 'function') {
    window.CardPlayAnimation.afterUpdate(state);
  }
};