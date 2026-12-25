// ═══════════════════════════════════════════════════════════
//  card-play-animation.js — Animations de cartes jouées
//  Dépendances : window.GameCard, window.PSEUDO
//  Expose : window.CardPlayAnimation.beforeUpdate / afterUpdate
// ═══════════════════════════════════════════════════════════
(function () {
  'use strict';

  const PLAYED_CATEGORIES = ['vie-perso', 'vie-pro', 'acquisitions', 'malus', 'cartes-utilisees'];
  const MAX_PENDING = 3;       // animations simultanées + en attente
  const FLIGHT_DURATION = 650; // ms
  const PULSE_DURATION = 600;  // ms
  const ROW_DURATION = 700;    // ms

  let prevSnapshot = null;
  let prevSignature = '';
  let pendingCapture = null;

  // ── Utilitaires DOM ──────────────────────────────────────────────────
  function isValidRect(r) {
    return !!r && typeof r === 'object' &&
      isFinite(r.left) && isFinite(r.top) &&
      isFinite(r.width) && isFinite(r.height) &&
      r.width > 0 && r.height > 0;
  }

  function rectOf(el) {
    if (!el || typeof el.getBoundingClientRect !== 'function') return null;
    try {
      const r = el.getBoundingClientRect();
      if (!r || r.width <= 0 || r.height <= 0) return null;
      return { left: r.left, top: r.top, width: r.width, height: r.height };
    } catch (e) {
      return null;
    }
  }

  function parseCardId(el) {
    if (!el) return null;
    const attr = typeof el.getAttribute === 'function' ? el.getAttribute('card-id') : null;
    if (attr != null && attr !== '') return String(attr);
    if (el.dataset && el.dataset.card) {
      try {
        const parsed = JSON.parse(el.dataset.card);
        if (parsed && parsed.id != null) return String(parsed.id);
      } catch (e) { /* data-card invalide : ignoré */ }
    }
    return null;
  }

  function findCardElement(root, id) {
    if (!root || id == null) return null;
    const wanted = String(id);
    const els = root.querySelectorAll('game-card, [data-card]');
    for (let i = 0; i < els.length; i++) {
      if (parseCardId(els[i]) === wanted) return els[i];
    }
    return null;
  }

  function findPlayedCardElement(name, id) {
    for (let i = 0; i < PLAYED_CATEGORIES.length; i++) {
      const cell = document.getElementById('cell-' + name + '-' + PLAYED_CATEGORIES[i]);
      const el = findCardElement(cell, id);
      if (el) return el;
    }
    return null;
  }

  function livePlayerRow(name) {
    if (name == null) return null;
    return document.getElementById('row-' + name);
  }

  function livePlayerAvatarRect(name) {
    const row = livePlayerRow(name);
    if (!row) return null;
    const avatar = row.querySelector('.player-avatar');
    const info = row.querySelector('.player-info-col');
    return rectOf(avatar) || rectOf(info) || rectOf(row);
  }

  function livePlayerMini(name) {
    const row = livePlayerRow(name);
    if (!row) return null;
    const info = row.querySelector('.player-info-col');
    const mini = info ? info.querySelector('.opponent-hand-mini') : null;
    const last = mini ? mini.lastElementChild : null;
    return {
      rect: rectOf(last) || rectOf(mini) || rectOf(info) || rectOf(row),
      targetEl: last || mini || null
    };
  }

  // ── Capture des rectangles sources avant reconstruction ──────────────
  function captureDom() {
    const cards = new Map();

    function collect(root) {
      if (!root) return;
      const els = root.querySelectorAll('game-card, [data-card]');
      for (let i = 0; i < els.length; i++) {
        const el = els[i];
        const id = parseCardId(el);
        if (id == null) continue;
        if (cards.has(id)) continue;
        const r = rectOf(el);
        if (r) cards.set(id, r);
      }
    }

    const handEl = document.getElementById('my-hand-cards');
    const riverEl = document.getElementById('river-cards');
    const discardEl = document.getElementById('discard-card-slot');
    collect(handEl);
    collect(riverEl);
    collect(discardEl);

    const players = {};
    const rows = document.querySelectorAll('.player-row');
    for (let i = 0; i < rows.length; i++) {
      const row = rows[i];
      if (!row || typeof row.id !== 'string' || row.id.indexOf('row-') !== 0) continue;
      const name = row.id.slice(4);
      const info = row.querySelector('.player-info-col');
      const avatar = row.querySelector('.player-avatar');
      const mini = info ? info.querySelector('.opponent-hand-mini') : null;
      const miniLast = mini ? mini.lastElementChild : null;
      players[name] = {
        row: rectOf(row),
        info: rectOf(info),
        avatar: rectOf(avatar) || rectOf(info) || rectOf(row),
        mini: rectOf(miniLast) || rectOf(mini) || rectOf(info) || rectOf(row)
      };
    }

    return {
      cards: cards,
      hand: rectOf(handEl),
      river: rectOf(riverEl),
      discard: rectOf(discardEl),
      deck: rectOf(document.querySelector('.deck-card.pioche')),
      players: players
    };
  }

  // ── Snapshot de l'état (champs utiles à la détection) ────────────────
  function indexCards(list) {
    const ids = {};
    const cards = {};
    if (!Array.isArray(list)) return { ids: ids, cards: cards };
    list.forEach(function (c) {
      if (!c || c.id == null) return;
      const id = String(c.id);
      if (!ids[id]) {
        ids[id] = true;
        cards[id] = c;
      }
    });
    return { ids: ids, cards: cards };
  }

  function snapshotFromState(state) {
    const players = {};
    const list = Array.isArray(state.players) ? state.players : [];
    list.forEach(function (p) {
      if (!p || typeof p.name !== 'string') return;
      const ids = {};
      const cards = {};

      function add(c) {
        if (!c || c.id == null) return;
        const id = String(c.id);
        if (!ids[id]) {
          ids[id] = true;
          cards[id] = c;
        }
      }

      if (p.cards && typeof p.cards === 'object') {
        Object.keys(p.cards).forEach(function (k) { add(p.cards[k]); });
      }
      if (p.groupe && typeof p.groupe === 'object') {
        Object.keys(p.groupe).forEach(function (k) {
          if (Array.isArray(p.groupe[k])) p.groupe[k].forEach(add);
        });
      }

      const hand = indexCards(p.hand);
      players[p.name] = {
        name: p.name,
        cardIds: ids,
        cards: cards,
        handIds: Array.isArray(p.hand) ? hand.ids : null,
        handCards: hand.cards,
        handCount: typeof p.hand_count === 'number'
          ? p.hand_count
          : (Array.isArray(p.hand) ? p.hand.length : 0)
      };
    });

    const center = indexCards(state.center_cards_played);
    const river = indexCards(state.river_deck);

    let discardIds = null;
    if (Array.isArray(state.discard_count)) {
      discardIds = {};
      state.discard_count.forEach(function (c) {
        if (c && c.id != null) discardIds[String(c.id)] = true;
      });
    }

    let deckCount = null;
    if (typeof state.deck_count === 'number') deckCount = state.deck_count;
    else if (Array.isArray(state.deck_count)) deckCount = state.deck_count.length;
    else if (Array.isArray(state.deck)) deckCount = state.deck.length;

    return {
      deckCount: deckCount,
      currentPlayer: state.current_player && state.current_player.name != null
        ? state.current_player.name
        : null,
      lastDiscardId: state.last_discard && state.last_discard.id != null
        ? String(state.last_discard.id)
        : null,
      lastDiscardCard: state.last_discard || null,
      centerIds: center.ids,
      centerCards: center.cards,
      riverIds: river.ids,
      riverCards: river.cards,
      discardIds: discardIds,
      players: players
    };
  }

  function sortedKeys(obj) {
    return Object.keys(obj).sort().join(',');
  }

  function signatureOf(snap) {
    const parts = [
      'd' + snap.deckCount,
      'l' + snap.lastDiscardId,
      'c' + snap.currentPlayer,
      'k' + sortedKeys(snap.centerIds),
      'r' + sortedKeys(snap.riverIds)
    ];
    Object.keys(snap.players).sort().forEach(function (name) {
      const p = snap.players[name];
      parts.push(
        'p' + name + ':' + p.handCount + ':' + sortedKeys(p.cardIds) +
        ':' + (p.handIds ? sortedKeys(p.handIds) : '_')
      );
    });
    return parts.join('|');
  }

  // ── Pulse & surbrillance ─────────────────────────────────────────────
  const cardTimers = new WeakMap();
  const rowTimers = new WeakMap();

  function pulseCard(el, duration) {
    if (!el || !el.classList) return;
    el.classList.add('card-just-played');
    const prev = cardTimers.get(el);
    if (prev) clearTimeout(prev);
    const t = setTimeout(function () {
      el.classList.remove('card-just-played');
      cardTimers.delete(el);
    }, duration || PULSE_DURATION);
    cardTimers.set(el, t);
  }

  function pulseRow(name) {
    if (name == null) return;
    const row = livePlayerRow(name);
    if (!row || !row.classList) return;
    row.classList.add('is-playing');
    const prev = rowTimers.get(row);
    if (prev) clearTimeout(prev);
    const t = setTimeout(function () {
      row.classList.remove('is-playing');
      rowTimers.delete(row);
    }, ROW_DURATION);
    rowTimers.set(row, t);
  }

  function pulseOnly(ev) {
    if (!ev) return;
    if (ev.targetEl) pulseCard(ev.targetEl);
    if (ev.rowName != null) pulseRow(ev.rowName);
  }

  // ── Détection des actions entre deux snapshots ───────────────────────
  function detectEvents(prev, next, capture) {
    const events = [];
    const pseudo = typeof window.PSEUDO === 'string' ? window.PSEUDO : null;
    const prevPlayer = pseudo != null ? prev.players[pseudo] : null;

    const handledRiverIds = {};
    const handledLastDiscard = {};
    const newlyPlacedIds = {};
    const newlyCenterIds = {};

    function sourceCardRect(id) {
      return (capture.cards && capture.cards.get(String(id))) || null;
    }

    function playerSourceRect(name) {
      if (name == null) return null;
      const p = capture.players && capture.players[name];
      if (p && p.avatar) return p.avatar;
      return livePlayerAvatarRect(name);
    }

    function addEvent(ev) {
      events.push(ev);
    }

    // 1. Nouvelles cartes posées devant un joueur
    Object.keys(next.players).forEach(function (name) {
      const np = next.players[name];
      const pp = prev.players[name];
      if (!pp) return; // joueur sans état précédent : pas de baseline

      Object.keys(np.cardIds).forEach(function (id) {
        if (pp.cardIds[id]) return;
        newlyPlacedIds[id] = true;
        const card = np.cards[id] || null;
        const destEl = findPlayedCardElement(name, id);
        const destRect = destEl ? rectOf(destEl) : null;

        let sourceRect = null;
        if (prev.lastDiscardId === id) {
          // Carte jouée depuis la défausse
          sourceRect = sourceCardRect(id) || capture.discard;
          handledLastDiscard[id] = true;
        } else if (prev.riverIds[id]) {
          // Carte jouée depuis la rivière
          sourceRect = sourceCardRect(id) || capture.river;
          handledRiverIds[id] = true;
        } else if (pseudo != null && name === pseudo) {
          const wasInHand = !!(prevPlayer && prevPlayer.handIds && prevPlayer.handIds[id]);
          sourceRect = wasInHand ? (sourceCardRect(id) || capture.hand) : null;
          if (!sourceRect) sourceRect = playerSourceRect(name);
        } else {
          sourceRect = playerSourceRect(name);
        }

        addEvent({
          type: 'place',
          card: card,
          sourceRect: sourceRect,
          destRect: destRect,
          targetEl: destEl,
          rowName: name,
          faceDown: false
        });
      });
    });

    // 2. Nouvelles cartes au centre
    Object.keys(next.centerIds).forEach(function (id) {
      if (prev.centerIds[id]) return;
      newlyCenterIds[id] = true;
      const card = next.centerCards[id] || null;
      const container = document.getElementById('center-cards');
      const cardEl = findCardElement(container, id);
      const destRect = (cardEl && rectOf(cardEl)) || rectOf(container);
      const actor = prev.currentPlayer;

      let sourceRect = null;
      if (prev.lastDiscardId === id) {
        sourceRect = sourceCardRect(id) || capture.discard;
        handledLastDiscard[id] = true;
      } else if (prev.riverIds[id]) {
        sourceRect = sourceCardRect(id) || capture.river;
        handledRiverIds[id] = true;
      } else {
        sourceRect = playerSourceRect(actor);
      }

      addEvent({
        type: 'center',
        card: card,
        sourceRect: sourceRect,
        destRect: destRect,
        targetEl: cardEl,
        rowName: actor,
        faceDown: false
      });
    });

    // 3. Défausse simple (last_discard change pour une carte réellement défaussée)
    const nextLastId = next.lastDiscardId;
    if (nextLastId && nextLastId !== prev.lastDiscardId && !handledLastDiscard[nextLastId]) {
      let isNewDiscard = true;
      if (prev.discardIds && prev.discardIds[nextLastId]) isNewDiscard = false;
      if (newlyPlacedIds[nextLastId] || newlyCenterIds[nextLastId]) isNewDiscard = false;

      if (isNewDiscard) {
        const card = next.lastDiscardCard;
        const slot = document.getElementById('discard-card-slot');
        const cardEl = findCardElement(slot, nextLastId);
        const destRect = (cardEl && rectOf(cardEl)) || rectOf(slot);

        let actor = prev.currentPlayer;
        let sourceRect = null;
        if (prevPlayer && prevPlayer.handIds && prevPlayer.handIds[nextLastId]) {
          actor = pseudo;
          sourceRect = sourceCardRect(nextLastId) || capture.hand;
        } else if (prev.riverIds[nextLastId]) {
          sourceRect = sourceCardRect(nextLastId) || capture.river;
          handledRiverIds[nextLastId] = true;
        } else {
          sourceRect = playerSourceRect(actor);
        }

        handledLastDiscard[nextLastId] = true;
        addEvent({
          type: 'discard',
          card: card,
          sourceRect: sourceRect,
          destRect: destRect,
          targetEl: cardEl,
          rowName: actor,
          faceDown: false
        });
      }
    }

    // Cartes adverses dont la main a grossi (pioche deck/rivière)
    const adverseIncreases = [];
    Object.keys(next.players).forEach(function (name) {
      if (pseudo != null && name === pseudo) return;
      const np = next.players[name];
      const pp = prev.players[name];
      if (!np || !pp) return;
      if (np.handCount > pp.handCount) {
        adverseIncreases.push({ name: name, count: np.handCount - pp.handCount });
      }
    });

    // 4. Pioche : main observée gagne une carte
    let newRiverAddedCount = 0;
    Object.keys(next.riverIds).forEach(function (id) {
      if (!prev.riverIds[id]) newRiverAddedCount++;
    });

    let deckDecrease = 0;
    if (typeof prev.deckCount === 'number' && typeof next.deckCount === 'number' && next.deckCount < prev.deckCount) {
      deckDecrease = prev.deckCount - next.deckCount;
    }
    // En mode rivière, une carte piochée en rivière est remplacée depuis le deck.
    let remainingDeck = Math.max(0, deckDecrease - newRiverAddedCount);

    if (pseudo != null) {
      const np = next.players[pseudo];
      const pp = prev.players[pseudo];
      if (np && pp && np.handIds && pp.handIds) {
        const handEl = document.getElementById('my-hand-cards');
        const addedHandIds = Object.keys(np.handIds).filter(function (id) {
          return !pp.handIds[id];
        });

        addedHandIds.forEach(function (id) {
          const card = np.handCards[id] || null;
          const cardEl = findCardElement(handEl, id);
          const destRect = (cardEl && rectOf(cardEl)) || rectOf(handEl);

          if (prev.riverIds[id]) {
            handledRiverIds[id] = true;
            addEvent({
              type: 'river-draw',
              card: card,
              sourceRect: sourceCardRect(id) || capture.river,
              destRect: destRect,
              targetEl: cardEl,
              rowName: pseudo,
              faceDown: false
            });
          } else if (remainingDeck > 0) {
            remainingDeck--;
            addEvent({
              type: 'deck-draw',
              card: card,
              sourceRect: capture.deck,
              destRect: destRect,
              targetEl: cardEl,
              rowName: pseudo,
              faceDown: false
            });
          }
        });
      }
    }

    // 5. Cartes qui quittent la rivière (destinations non déjà traitées)
    const removedRiverIds = Object.keys(prev.riverIds).filter(function (id) {
      return !next.riverIds[id];
    });

    removedRiverIds.forEach(function (id) {
      if (handledRiverIds[id]) return;

      // Main observée (cas où l'ajout n'aurait pas été traité plus haut)
      if (pseudo != null && next.players[pseudo] && next.players[pseudo].handIds &&
          next.players[pseudo].handIds[id]) {
        const np = next.players[pseudo];
        const pp = prev.players[pseudo];
        if (!pp || !pp.handIds || !pp.handIds[id]) {
          const handEl = document.getElementById('my-hand-cards');
          const cardEl = findCardElement(handEl, id);
          const destRect = (cardEl && rectOf(cardEl)) || rectOf(handEl);
          handledRiverIds[id] = true;
          addEvent({
            type: 'river-draw',
            card: np.handCards[id] || prev.riverCards[id] || null,
            sourceRect: sourceCardRect(id) || capture.river,
            destRect: destRect,
            targetEl: cardEl,
            rowName: pseudo,
            faceDown: false
          });
          return;
        }
      }

      // Main adverse ayant grossi
      const target = adverseIncreases.find(function (a) { return a.count > 0; });
      if (target) {
        target.count--;
        const mini = livePlayerMini(target.name);
        handledRiverIds[id] = true;
        addEvent({
          type: 'river-draw',
          card: prev.riverCards[id] || null,
          sourceRect: sourceCardRect(id) || capture.river,
          destRect: mini.rect || livePlayerAvatarRect(target.name),
          targetEl: mini.targetEl,
          rowName: target.name,
          faceDown: false
        });
      }
    });

    // 6. Pioche deck adverse (hand_count augmente)
    adverseIncreases.forEach(function (a) {
      while (a.count > 0 && remainingDeck > 0) {
        a.count--;
        remainingDeck--;
        const mini = livePlayerMini(a.name);
        addEvent({
          type: 'deck-draw',
          card: null,
          sourceRect: capture.deck,
          destRect: mini.rect || livePlayerAvatarRect(a.name),
          targetEl: mini.targetEl,
          rowName: a.name,
          faceDown: true
        });
      }
    });

    return events;
  }

  // ── File d'attente & vol des cartes ──────────────────────────────────
  const queue = [];
  let active = 0;

  function isReducedMotion() {
    try {
      return typeof window.matchMedia === 'function' &&
        window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    } catch (e) {
      return false;
    }
  }

  function runFlight(ev, done) {
    const layer = document.getElementById('card-animation-layer');
    const src = isValidRect(ev.sourceRect) ? ev.sourceRect : null;
    const dst = isValidRect(ev.destRect) ? ev.destRect : null;

    if (!layer || !src || !dst || !window.GameCard) {
      pulseOnly(ev);
      done();
      return;
    }

    let clone = null;
    try {
      const cardData = ev.card && typeof ev.card === 'object' ? ev.card : {};
      clone = window.GameCard.create(cardData, {
        size: 'lg',
        clickable: false,
        faceDown: !!ev.faceDown
      });
      clone.classList.add('card-fly-clone');
      clone.style.position = 'fixed';
      clone.style.left = src.left + 'px';
      clone.style.top = src.top + 'px';
      clone.style.width = src.width + 'px';
      clone.style.height = src.height + 'px';
      clone.style.margin = '0';
      clone.style.pointerEvents = 'none';
      clone.style.zIndex = '9999';
      clone.style.transformOrigin = 'center center';
      clone.style.willChange = 'transform';
      layer.appendChild(clone);
    } catch (e) {
      if (clone && clone.parentNode) clone.parentNode.removeChild(clone);
      pulseOnly(ev);
      done();
      return;
    }

    pulseCard(ev.targetEl);
    pulseRow(ev.rowName);

    const dx = (dst.left + dst.width / 2) - (src.left + src.width / 2);
    const dy = (dst.top + dst.height / 2) - (src.top + src.height / 2);
    const sx = dst.width / src.width;
    const sy = dst.height / src.height;

    let anim = null;
    try {
      anim = clone.animate(
        [
          { transform: 'translate(0px, 0px) scale(1, 1)', opacity: 1 },
          { transform: 'translate(' + dx + 'px, ' + dy + 'px) scale(' + sx + ', ' + sy + ')', opacity: 0.92 }
        ],
        { duration: FLIGHT_DURATION, easing: 'ease-in-out', fill: 'forwards' }
      );
    } catch (e) {
      anim = null;
    }

    let finished = false;
    let safetyTimer = null;

    function finish() {
      if (finished) return;
      finished = true;
      if (safetyTimer) clearTimeout(safetyTimer);
      try {
        if (anim && typeof anim.cancel === 'function') anim.cancel();
      } catch (e) { /* ignore */ }
      if (clone && clone.parentNode) clone.parentNode.removeChild(clone);
      done();
    }

    if (anim && anim.finished && typeof anim.finished.then === 'function') {
      anim.finished.then(finish, finish);
    } else if (anim) {
      anim.onfinish = finish;
      anim.oncancel = finish;
    }
    safetyTimer = setTimeout(finish, FLIGHT_DURATION + 400);
    if (!anim) finish();
  }

  function pumpQueue() {
    if (active > 0) return;
    const ev = queue.shift();
    if (!ev) return;
    active = 1;

    let called = false;
    function done() {
      if (called) return;
      called = true;
      active = 0;
      pumpQueue();
    }

    try {
      runFlight(ev, done);
    } catch (e) {
      pulseOnly(ev);
      done();
    }
  }

  function scheduleEvent(ev) {
    if (isReducedMotion()) {
      pulseOnly(ev);
      return;
    }

    const srcOk = isValidRect(ev.sourceRect);
    const dstOk = isValidRect(ev.destRect);
    const layer = document.getElementById('card-animation-layer');
    if (!srcOk || !dstOk || !layer || !window.GameCard) {
      pulseOnly(ev);
      return;
    }

    if (queue.length + active >= MAX_PENDING) {
      pulseOnly(ev);
      return;
    }

    queue.push(ev);
    pumpQueue();
  }

  // ── API publique ─────────────────────────────────────────────────────
  window.CardPlayAnimation = {
    beforeUpdate: function () {
      try {
        pendingCapture = captureDom();
      } catch (e) {
        pendingCapture = null;
      }
    },

    afterUpdate: function (state) {
      const capture = pendingCapture;
      pendingCapture = null;
      if (!state) return;

      try {
        const next = snapshotFromState(state);
        const nextSig = signatureOf(next);

        if (!prevSnapshot || nextSig === prevSignature) {
          prevSnapshot = next;
          prevSignature = nextSig;
          return;
        }

        const prev = prevSnapshot;
        // Le snapshot avance immédiatement, avant toute animation.
        prevSnapshot = next;
        prevSignature = nextSig;

        const events = detectEvents(prev, next, capture || {
          cards: new Map(), hand: null, river: null, discard: null, deck: null, players: {}
        });
        events.forEach(scheduleEvent);
      } catch (e) {
        if (window.console && typeof console.warn === 'function') {
          console.warn('CardPlayAnimation :', e);
        }
      }
    }
  };
})();
