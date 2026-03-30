(function () {
  'use strict';

  const bootstrap = window.__MAHJONG_INITIAL_STATE || {};

  let riichiMode = false;
  let currentTurn = Number.isInteger(bootstrap.current_turn) ? bootstrap.current_turn : 0;
  let gamePhase = bootstrap.phase || 'discard';
  let discards = Array.isArray(bootstrap.discards) ? bootstrap.discards : [[], [], [], []];
  let lastDrawnTile = null;

  let is_riichi = Array.isArray(bootstrap.is_riichi) ? bootstrap.is_riichi : [false, false, false, false];
  let ippatsu_eligible = Array.isArray(bootstrap.ippatsu_eligible) ? bootstrap.ippatsu_eligible : [false, false, false, false];
  let furiten_list = Array.isArray(bootstrap.furiten_list) ? bootstrap.furiten_list : [false, false, false, false];
  let can_riichi = !!bootstrap.can_riichi;
  let seatWindLabels = Array.isArray(bootstrap.seat_wind_labels) ? bootstrap.seat_wind_labels : ['東', '南', '西', '北'];
  let roundWindLabel = bootstrap.round_wind_label || '東';
  let playerPoints = Array.isArray(bootstrap.points) ? bootstrap.points : [25000, 25000, 25000, 25000];
  let kyotakuRiichi = Number.isInteger(bootstrap.kyotaku_riichi) ? bootstrap.kyotaku_riichi : 0;
  let honbaCount = Number.isInteger(bootstrap.honba) ? bootstrap.honba : 0;
  let currentDoraIndicators = (Array.isArray(bootstrap.dora_indicators) && bootstrap.dora_indicators.length > 0)
    ? bootstrap.dora_indicators.slice()
    : (bootstrap.dora_indicator ? [bootstrap.dora_indicator] : []);
  let gameOverAlertShown = false;
  let viewerSeatId = Number.isInteger(bootstrap.viewer_seat_id) ? bootstrap.viewer_seat_id : 0;
  let roomVersion = Number.isInteger(bootstrap.version) ? bootstrap.version : 0;
  let activeRoomId = typeof bootstrap.room_id === 'string' ? bootstrap.room_id : '';
  let hostUserId = typeof bootstrap.host_user_id === 'string' ? bootstrap.host_user_id : '';
  let roomStatus = typeof bootstrap.status === 'string' ? bootstrap.status : 'idle';
  let socket = null;
  let socketReady = false;
  let currentUserId = '';
  let authToken = localStorage.getItem('mahjong_auth_token') || '';

  function normalizeSeat(seat) {
    const value = Number(seat);
    if (!Number.isInteger(value)) return 0;
    return ((value % 4) + 4) % 4;
  }

  function actualToVisualSeat(actualSeat) {
    return (normalizeSeat(actualSeat) - normalizeSeat(viewerSeatId) + 4) % 4;
  }

  function visualToActualSeat(visualSeat) {
    return (normalizeSeat(visualSeat) + normalizeSeat(viewerSeatId)) % 4;
  }

  window.player0_draw = null;
  window.shantenValues = Array.isArray(bootstrap.shanten_list) ? bootstrap.shanten_list : [null, null, null, null];
  window.availableAnkanTiles = Array.isArray(bootstrap.available_ankan_tiles) ? bootstrap.available_ankan_tiles : [];
  window.canTsumoAgari = !!bootstrap.can_tsumo_agari;

  function handleImageError(element, tileName) {
    if (element.src.endsWith('.png')) {
      element.onerror = null;
      element.src = '/static/tiles/' + tileName + '.svg';
    }
  }

  function toggleRiichi() {
    const riichiBtn = document.getElementById('riichi-btn');
    riichiMode = !riichiMode;
    if (!riichiBtn) {
      return;
    }
    if (riichiMode) {
      riichiBtn.style.backgroundColor = '#ff9800';
      riichiBtn.innerText = 'リーチ宣言中！';
    } else {
      riichiBtn.style.backgroundColor = '#9c27b0';
      riichiBtn.innerText = '🔥 リーチ';
    }
  }

  function parseErrorMessage(response, fallback) {
    return response.text().then((text) => {
      try {
        const data = JSON.parse(text);
        return data.error || fallback;
      } catch (_e) {
        return text || fallback;
      }
    });
  }

  function ensureSocketForRoomAction() {
    if (activeRoomId && !socketReady) {
      alert('ルーム対局中はSocket接続が必須です。接続回復後に再試行してください。');
      return false;
    }
    return true;
  }

  function setPointsFromData(data) {
    if (data && Array.isArray(data.points)) {
      playerPoints = data.points;
    }
  }

  function refreshTurnInfo() {
    const turnElem = document.getElementById('turn-player');
    const phaseElem = document.getElementById('phase-text');
    const roundWindElem = document.getElementById('round-wind-text');
    const honbaElem = document.getElementById('honba-count');
    const kyotakuElem = document.getElementById('kyotaku-count');
    if (turnElem) turnElem.textContent = String(currentTurn);
    if (phaseElem) phaseElem.textContent = gamePhase;
    if (roundWindElem) roundWindElem.textContent = roundWindLabel;
    if (honbaElem) honbaElem.textContent = String(honbaCount);
    if (kyotakuElem) kyotakuElem.textContent = String(kyotakuRiichi);
  }

  function updatePlayerStatusBadges(isRiichiList, ippatsuList, furitenList) {
    for (let actualSeat = 0; actualSeat < 4; actualSeat++) {
      const visualSeat = actualToVisualSeat(actualSeat);
      const labelElem = (visualSeat === 0)
        ? document.querySelector('.my-label')
        : document.querySelector('#opponent-' + visualSeat + ' .opponent-label');
      if (!labelElem) continue;

      const windLabel = (seatWindLabels && seatWindLabels[actualSeat]) ? seatWindLabels[actualSeat] : '';
      const points = (playerPoints && typeof playerPoints[actualSeat] !== 'undefined') ? playerPoints[actualSeat] : 0;
      const baseText = (actualSeat === viewerSeatId)
        ? ('あなた (Player ' + viewerSeatId + ') [' + windLabel + '] ' + points + '点')
        : ('Player ' + actualSeat + ' [' + windLabel + '] ' + points + '点');
      let html = baseText;
      if (isRiichiList && isRiichiList[actualSeat]) {
        html += ' <span class="status-badge riichi-badge">リーチ</span>';
      }
      if (ippatsuList && ippatsuList[actualSeat]) {
        html += ' <span class="status-badge ippatsu-badge">一発有効中</span>';
      }
      if (furitenList && furitenList[actualSeat] === true) {
        html += ' <span class="status-badge furiten-badge">フリテン</span>';
      }
      labelElem.innerHTML = html;
    }
  }

  function renderDiscards(actualSeat) {
    const visualSeat = actualToVisualSeat(actualSeat);
    const div = document.getElementById('discards-' + visualSeat);
    if (!div) return;
    div.innerHTML = '';
    (discards[actualSeat] || []).forEach((t) => {
      const img = document.createElement('img');
      img.src = '/static/tiles/' + t + '.png';
      img.alt = t;
      img.onerror = function () { handleImageError(this, t); };
      div.appendChild(img);
    });
  }

  function syncDiscardsFromServer(data) {
    if (!data || !Array.isArray(data.discards)) return;
    discards = data.discards;
    for (let p = 0; p < discards.length; p++) {
      renderDiscards(p);
    }
  }

  function renderDoraIndicators(doraIndicators) {
    const wrap = document.getElementById('dora-indicators-wrap');
    if (!wrap) return;
    wrap.innerHTML = '';

    const indicators = Array.isArray(doraIndicators) ? doraIndicators : [];
    indicators.forEach((tile) => {
      const img = document.createElement('img');
      img.className = 'tile dora-tile';
      img.style.width = '40px';
      img.src = '/static/tiles/' + tile + '.png';
      img.alt = tile;
      img.onerror = function () { handleImageError(this, tile); };
      wrap.appendChild(img);
    });
  }

  function getDoraIndicatorsForRender(data) {
    if (data && Array.isArray(data.dora_indicators) && data.dora_indicators.length > 0) {
      currentDoraIndicators = data.dora_indicators.slice();
      return currentDoraIndicators;
    }
    if (data && typeof data.dora_indicator === 'string' && data.dora_indicator) {
      currentDoraIndicators = [data.dora_indicator];
      return currentDoraIndicators;
    }
    return currentDoraIndicators.slice();
  }

  function updateHands(hands, shantenList) {
    if (!Array.isArray(hands)) return;

    for (let actualSeat = 0; actualSeat < hands.length; ++actualSeat) {
      const visualSeat = actualToVisualSeat(actualSeat);
      const row = document.getElementById('tiles-row-' + visualSeat);
      if (!row) continue;
      row.innerHTML = '';
      const hand = Array.isArray(hands[actualSeat]) ? hands[actualSeat] : [];

      if (visualSeat === 0) {
        const drawTile = window.player0_draw;

        if (hand.length === 14 && drawTile) {
          const drawIdx = hand.lastIndexOf(drawTile);
          const normalTiles = [];
          let tsumoTileNode = null;
          hand.forEach((t, i) => {
            const img = document.createElement('img');
            img.className = 'tile clickable';
            img.setAttribute('data-player', String(visualSeat));
            img.setAttribute('data-index', i);
            img.src = '/static/tiles/' + t + '.png';
            img.alt = t;
            img.onerror = function () { handleImageError(this, t); };
            if (i === drawIdx) {
              img.classList.add('tsumo-tile');
              tsumoTileNode = img;
            } else {
              normalTiles.push(img);
            }
          });
          normalTiles.forEach((node) => row.appendChild(node));
          if (tsumoTileNode) row.appendChild(tsumoTileNode);
        } else {
          hand.forEach((t, i) => {
            const img = document.createElement('img');
            img.className = 'tile clickable';
            img.setAttribute('data-player', String(visualSeat));
            img.setAttribute('data-index', i);
            img.src = '/static/tiles/' + t + '.png';
            img.alt = t;
            img.onerror = function () { handleImageError(this, t); };
            row.appendChild(img);
          });
        }
      } else {
        for (let i = 0; i < hand.length; ++i) {
          const t = hand[i];
          const img = document.createElement('img');
          img.className = 'tile opponent-tile';
          img.setAttribute('data-player', String(visualSeat));
          img.setAttribute('data-index', i);
          img.src = '/static/tiles/' + t + '.png';
          img.alt = t;
          img.onerror = function () { handleImageError(this, t); };
          row.appendChild(img);
        }
      }

      const shantenSpan = document.getElementById('shanten-' + visualSeat);
      if (shantenSpan) {
        shantenSpan.innerText = (shantenList && shantenList[actualSeat] !== undefined) ? shantenList[actualSeat] : '?';
      }
    }
  }

  function renderMeldsForPlayer(actualSeat, melds) {
    const visualSeat = actualToVisualSeat(actualSeat);
    const area = document.getElementById(visualSeat === 0 ? 'melds-display-area' : ('melds-display-area-' + visualSeat));
    if (!area) return;
    area.innerHTML = '';

    if (!melds || melds.length === 0) return;

    const title = document.createElement('div');
    title.innerText = '副露:';
    title.style.fontWeight = 'bold';
    title.style.marginBottom = '6px';
    title.style.fontSize = visualSeat === 0 ? '1em' : '0.85em';
    area.appendChild(title);

    melds.forEach((meld) => {
      const box = document.createElement('div');
      box.style.display = 'flex';
      box.style.gap = '4px';
      box.style.marginBottom = '4px';

      const tilesToRender = meld.tiles ? meld.tiles : meld;
      tilesToRender.forEach((tile) => {
        const img = document.createElement('img');
        img.className = 'tile';
        if (visualSeat === 0) {
          img.style.width = '40px';
          img.style.height = '50px';
        } else {
          img.style.width = '24px';
          img.style.height = '34px';
        }
        img.src = '/static/tiles/' + tile + '.png';
        img.alt = tile;
        img.onerror = function () { handleImageError(this, tile); };
        box.appendChild(img);
      });
      area.appendChild(box);
    });
  }

  function displayAllMelds(allMelds) {
    for (let p = 0; p < 4; p++) {
      renderMeldsForPlayer(p, (allMelds && allMelds[p]) ? allMelds[p] : []);
    }
  }

  function renderAgariTiles(agariTiles) {
    const area = document.getElementById('agari-tiles-area');
    if (!area) return;
    area.innerHTML = '';

    if (!agariTiles || agariTiles.length === 0) {
      return;
    }

    const title = document.createElement('div');
    title.innerText = '待ち牌:';
    title.style.fontWeight = 'bold';
    title.style.marginBottom = '4px';
    area.appendChild(title);

    const row = document.createElement('div');
    row.style.display = 'flex';
    row.style.gap = '4px';
    row.style.justifyContent = 'center';

    agariTiles.forEach((tile) => {
      const img = document.createElement('img');
      img.className = 'tile';
      img.style.width = '30px';
      img.style.height = '42px';
      img.src = '/static/tiles/' + tile + '.png';
      img.alt = tile;
      img.onerror = function () { handleImageError(this, tile); };
      row.appendChild(img);
    });

    area.appendChild(row);
  }

  function canShowTsumoAction() {
    return currentTurn === viewerSeatId && gamePhase === 'discard' && !!lastDrawnTile && window.canTsumoAgari;
  }

  function renderSelfActions() {
    const area = document.getElementById('available-calls-area');
    if (!area) return;
    area.innerHTML = '';

    const canTsumo = canShowTsumoAction();
    const canAnkan = window.availableAnkanTiles && Array.isArray(window.availableAnkanTiles) && window.availableAnkanTiles.length > 0;

    if (currentTurn !== viewerSeatId || gamePhase !== 'discard') {
      return;
    }
    if (!canTsumo && !canAnkan) {
      return;
    }

    const box = document.createElement('div');
    box.style.margin = '6px 0';
    box.style.padding = '6px';
    box.style.background = 'rgba(255,255,255,0.05)';
    box.style.borderRadius = '6px';

    const label = document.createElement('strong');
    label.innerText = 'Player ' + viewerSeatId + ': ';
    box.appendChild(label);

    if (canTsumo) {
      const tsumoBtn = document.createElement('button');
      tsumoBtn.innerText = 'ツモ';
      tsumoBtn.onclick = () => checkAgari();
      box.appendChild(tsumoBtn);
    }

    if (canAnkan) {
      window.availableAnkanTiles.forEach((tile) => {
        const ankanBtn = document.createElement('button');
        ankanBtn.innerText = '暗槓 ' + tile;
        ankanBtn.onclick = () => applyAnkan(tile);
        ankanBtn.style.marginLeft = '8px';
        box.appendChild(ankanBtn);
      });
    }

    area.appendChild(box);
  }

  function renderAvailableCalls(availableCalls, discardedTile) {
    const area = document.getElementById('available-calls-area');
    if (!area) return;
    area.innerHTML = '';
    const title = document.createElement('div');
    title.innerText = '鳴き可能: 最近の捨て牌 ' + (discardedTile || '');
    area.appendChild(title);

    availableCalls.forEach((entry) => {
      const pid = entry.player_id;
      const calls = entry.calls;
      const box = document.createElement('div');
      box.style.margin = '6px 0';
      box.style.padding = '6px';
      box.style.background = 'rgba(255,255,255,0.05)';
      box.style.borderRadius = '6px';
      const label = document.createElement('strong');
      label.innerText = 'Player ' + pid + ':';
      box.appendChild(label);

      if (calls.can_pong) {
        const b = document.createElement('button');
        b.innerText = 'ポン';
        b.onclick = () => applyCall(pid, 'pong', [discardedTile]);
        box.appendChild(b);
      }

      if (calls.can_chow && entry.chow_combos && entry.chow_combos.length > 0) {
        entry.chow_combos.forEach((combo) => {
          const cb = document.createElement('button');
          cb.innerText = 'チー ' + combo.join(' ');
          cb.onclick = () => applyCall(pid, 'chow', combo);
          box.appendChild(cb);
        });
      }

      if (calls.can_kan) {
        const kb = document.createElement('button');
        kb.innerText = 'カン';
        kb.onclick = () => applyCall(pid, 'kan', [discardedTile]);
        box.appendChild(kb);
      }

      if (calls.can_ron) {
        const rb = document.createElement('button');
        rb.innerText = 'ロン';
        rb.onclick = () => applyCall(pid, 'ron', [discardedTile]);
        box.appendChild(rb);
      }

      const pb = document.createElement('button');
      pb.innerText = 'スルー';
      pb.onclick = () => applyCall(pid, 'pass', []);
      box.appendChild(pb);

      area.appendChild(box);
    });
  }

  function renderActionArea(availableCalls, discardedTile) {
    if (availableCalls && availableCalls.length > 0) {
      renderAvailableCalls(availableCalls, discardedTile);
      return;
    }
    renderSelfActions();
  }

  function applyCommonStateFromData(data) {
    if (!data || typeof data !== 'object') {
      return;
    }

    is_riichi = data.is_riichi || is_riichi;
    ippatsu_eligible = data.ippatsu_eligible || ippatsu_eligible;
    furiten_list = data.furiten_list || furiten_list;
    setPointsFromData(data);
    can_riichi = (typeof data.can_riichi !== 'undefined') ? data.can_riichi : can_riichi;
    seatWindLabels = data.seat_wind_labels || seatWindLabels;
    roundWindLabel = (typeof data.round_wind_label !== 'undefined') ? data.round_wind_label : roundWindLabel;
    honbaCount = (typeof data.honba !== 'undefined') ? data.honba : honbaCount;
    kyotakuRiichi = (typeof data.kyotaku_riichi !== 'undefined') ? data.kyotaku_riichi : kyotakuRiichi;
    window.availableAnkanTiles = data.available_ankan_tiles || window.availableAnkanTiles || [];
    window.canTsumoAgari = (typeof data.can_tsumo_agari !== 'undefined') ? data.can_tsumo_agari : window.canTsumoAgari;

    currentTurn = Number.isInteger(data.current_turn) ? data.current_turn : currentTurn;
    gamePhase = (typeof data.phase === 'string' && data.phase) ? data.phase : gamePhase;
    viewerSeatId = Number.isInteger(data.viewer_seat_id) ? data.viewer_seat_id : viewerSeatId;
    roomVersion = Number.isInteger(data.version) ? data.version : roomVersion;
    activeRoomId = typeof data.room_id === 'string' ? data.room_id : activeRoomId;
    hostUserId = typeof data.host_user_id === 'string' ? data.host_user_id : hostUserId;
    roomStatus = typeof data.status === 'string' ? data.status : roomStatus;
    window.player0_draw = data.next_draw;
    window.shantenValues = Array.isArray(data.shanten_list) ? data.shanten_list : window.shantenValues;
    lastDrawnTile = data.next_draw;

    updatePlayerStatusBadges(is_riichi, ippatsu_eligible, furiten_list);
    if (Array.isArray(data.hands)) {
      updateHands(data.hands, Array.isArray(data.shanten_list) ? data.shanten_list : window.shantenValues);
    }
    if (Array.isArray(data.discards)) {
      syncDiscardsFromServer(data);
    }
    displayAllMelds(Array.isArray(data.melds) ? data.melds : [[], [], [], []]);
    renderAgariTiles((Array.isArray(data.agari_tiles) && data.agari_tiles[viewerSeatId]) ? data.agari_tiles[viewerSeatId] : []);
    renderDoraIndicators(getDoraIndicatorsForRender(data));
    refreshTurnInfo();
    renderActionArea(Array.isArray(data.available_calls) ? data.available_calls : [], data.discarded_tile || null);
    updateRoomPanel();

    if (typeof data.remaining_draws !== 'undefined') {
      const drawsElem = document.getElementById('remaining-draws-count');
      if (drawsElem) drawsElem.textContent = data.remaining_draws;
    }

    const gameOverElem = document.getElementById('gameover-message');
    if (gameOverElem) {
      if (data.is_game_over) {
        gameOverElem.style.display = 'block';
        disableTileClickHandlers();
        if (!gameOverAlertShown) {
          showGameOverAlert(data);
          gameOverAlertShown = true;
        }
      } else {
        gameOverElem.style.display = 'none';
        setTileClickHandlers();
        gameOverAlertShown = false;
      }
    }
  }

  function showGameOverAlert(data) {
    let message = 'ゲーム終了';
    const ranking = data && data.final_settlement && Array.isArray(data.final_settlement.ranking)
      ? data.final_settlement.ranking
      : [];
    if (ranking.length > 0) {
      const rankingText = ranking
        .map((r) => `${r.rank}位: P${r.player_id} ${r.points}点 (差分 ${r.delta >= 0 ? '+' : ''}${r.delta})`)
        .join('\n');
      message += `\n\n=== 最終スコア ===\n${rankingText}`;
    }
    alert(message);
  }

  async function applyAnkan(tile) {
    if (!ensureSocketForRoomAction()) return;

    if (activeRoomId && socketReady) {
      const ack = await emitSocketAck('game:action', {
        token: authToken,
        room_id: activeRoomId,
        expected_version: roomVersion,
        action: {
          type: 'ankan',
          tile: tile,
        },
      });
      if (!ack || !ack.ok) {
        alert('暗槓エラー: ' + ((ack && ack.error) ? ack.error : '暗槓に失敗しました。'));
        await requestLatestState();
        return;
      }
      return;
    }

    const res = await fetch('/apply_ankan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ player_id: viewerSeatId, tile: tile, room_id: activeRoomId || undefined })
    });
    if (!res.ok) {
      alert('暗槓エラー: ' + await parseErrorMessage(res, '暗槓に失敗しました。'));
      return;
    }
    const data = await res.json();
    applyCommonStateFromData(data);
  }

  async function discardTile(playerId, idx, declareRiichi) {
    if (!ensureSocketForRoomAction()) return;

    if (activeRoomId && socketReady) {
      const ack = await emitSocketAck('game:action', {
        token: authToken,
        room_id: activeRoomId,
        expected_version: roomVersion,
        action: {
          type: 'discard',
          discard_index: idx,
          declare_riichi: !!declareRiichi,
        },
      });
      if (!ack || !ack.ok) {
        alert('エラー: ' + ((ack && ack.error) ? ack.error : '打牌処理に失敗しました。'));
        await requestLatestState();
        return;
      }
      if (riichiMode) {
        riichiMode = false;
        const riichiBtn = document.getElementById('riichi-btn');
        if (riichiBtn) {
          riichiBtn.style.backgroundColor = '#9c27b0';
          riichiBtn.innerText = '🔥 リーチ';
        }
      }
      return;
    }

    const formData = new FormData();
    formData.append('player_id', playerId);
    formData.append('discard_index', idx);
    if (activeRoomId) formData.append('room_id', activeRoomId);
    if (declareRiichi) formData.append('declare_riichi', 'true');

    const res = await fetch('/discard', { method: 'POST', body: formData });
    if (!res.ok) {
      alert('エラー: ' + await parseErrorMessage(res, '打牌処理に失敗しました。'));
      return;
    }
    const data = await res.json();
    applyCommonStateFromData(data);

    if (riichiMode) {
      riichiMode = false;
      const riichiBtn = document.getElementById('riichi-btn');
      if (riichiBtn) {
        riichiBtn.style.backgroundColor = '#9c27b0';
        riichiBtn.innerText = '🔥 リーチ';
      }
    }
  }

  async function applyCall(player_id, action, tiles) {
    if (!ensureSocketForRoomAction()) return;

    if (activeRoomId && socketReady) {
      const ack = await emitSocketAck('game:action', {
        token: authToken,
        room_id: activeRoomId,
        expected_version: roomVersion,
        action: {
          type: 'call',
          call_action: action,
          tiles: Array.isArray(tiles) ? tiles : [],
        },
      });
      if (!ack || !ack.ok) {
        alert('鳴き実行エラー: ' + ((ack && ack.error) ? ack.error : '鳴き実行に失敗しました。'));
        await requestLatestState();
        return;
      }
      if (ack.result && (ack.result.agari || ack.result.action === 'ron' || ack.result.action === 'ryukyoku')) {
        showAgariResult(ack.result);
      }
      return;
    }

    const res = await fetch('/apply_call', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ player_id: player_id, action: action, tiles: tiles, room_id: activeRoomId || undefined })
    });
    if (!res.ok) {
      alert('鳴き実行エラー: ' + await parseErrorMessage(res, '鳴き実行に失敗しました。'));
      return;
    }

    const data = await res.json();
    applyCommonStateFromData(data);

    if (data.agari || data.action === 'ron' || data.action === 'ryukyoku') {
      showAgariResult(data);
    }
  }

  async function checkAgari() {
    if (!lastDrawnTile) {
      alert('引いた牌がありません');
      return;
    }

    if (!ensureSocketForRoomAction()) return;

    const isActuallyRiichi = (is_riichi && is_riichi[viewerSeatId]) ? true : false;

    if (activeRoomId && socketReady) {
      const ack = await emitSocketAck('game:action', {
        token: authToken,
        room_id: activeRoomId,
        expected_version: roomVersion,
        action: {
          type: 'tsumo',
          win_tile: lastDrawnTile,
          is_riichi: isActuallyRiichi,
        },
      });
      if (!ack || !ack.ok) {
        alert('エラー: ' + ((ack && ack.error) ? ack.error : 'アガリ判定に失敗しました。'));
        await requestLatestState();
      } else if (ack.result) {
        showAgariResult(ack.result);
      }
      return;
    }

    const res = await fetch('/check_agari', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        player_id: viewerSeatId,
        win_tile: lastDrawnTile,
        is_tsumo: true,
        is_riichi: isActuallyRiichi,
        room_id: activeRoomId || undefined
      })
    });

    if (!res.ok) {
      alert('エラー: ' + await parseErrorMessage(res, 'アガリ判定に失敗しました。'));
      return;
    }

    const data = await res.json();
    applyCommonStateFromData(data);
    showAgariResult(data);
  }

  function showAgariResult(data) {
    if (data && data.is_game_over) {
      return;
    }

    if (data.action === 'ryukyoku') {
      const tenpai = Array.isArray(data.tenpai_players) ? data.tenpai_players.map((p) => 'P' + p).join(', ') : 'なし';
      const noten = Array.isArray(data.noten_players) ? data.noten_players.map((p) => 'P' + p).join(', ') : 'なし';
      let message = '流局しました。\n\n';
      message += 'テンパイ: ' + tenpai + '\n';
      message += 'ノーテン: ' + noten;
      if (Array.isArray(data.point_movements) && data.point_movements.length > 0) {
        const movementLines = data.point_movements.map((m) => `Player ${m.from} -> Player ${m.to}: ${m.amount}点`);
        message += `\n\n点数移動:\n${movementLines.join('\n')}`;
      }
      alert(message);
      return;
    }

    if (!data.agari) {
      alert('アガっていません');
      return;
    }
    const value = data.value;
    if (!value || !value.valid) {
      alert('アガリが成立していません: ' + (value ? value.error : 'Unknown error'));
      return;
    }

    let message = `★ アガり成功！\n\n翻数: ${value.han}翻\n符数: ${value.fu}符\n点数: ${value.cost.main}点（全員から合計 ${value.cost.total}点）\n限度: ${value.limit}\n役: ${value.yaku.join(', ')}`;
    message += `\n裏ドラ表示牌: ${data.ura_dora_indicator ? data.ura_dora_indicator : 'なし'}`;

    if (Array.isArray(data.point_movements) && data.point_movements.length > 0) {
      const movementLines = data.point_movements.map((m) => `Player ${m.from} -> Player ${m.to}: ${m.amount}点`);
      message += `\n\n点数移動:\n${movementLines.join('\n')}`;
    }
    if (Array.isArray(data.points_after)) {
      message += `\n\n持ち点: ${data.points_after.map((pt, i) => `P${i}=${pt}`).join(' / ')}`;
    }
    if (data.final_settlement && Array.isArray(data.final_settlement.ranking)) {
      const rankingText = data.final_settlement.ranking
        .map((r) => `${r.rank}位: P${r.player_id} ${r.points}点 (差分 ${r.delta >= 0 ? '+' : ''}${r.delta})`)
        .join('\n');
      message += `\n\n=== 終局精算 ===\n${rankingText}`;
    }
    alert(message);
  }

  function setTileClickHandlers() {
    const riichiBtn = document.getElementById('riichi-btn');
    if (typeof can_riichi !== 'undefined' && riichiBtn) {
      if (can_riichi) {
        riichiBtn.style.display = '';
      } else {
        riichiBtn.style.display = 'none';
        riichiMode = false;
      }
    }

    const isViewerRiichi = (typeof is_riichi !== 'undefined') ? is_riichi[viewerSeatId] : false;
    const isViewerTurn = (currentTurn === viewerSeatId);
    const currentTurnVisual = actualToVisualSeat(currentTurn);

    document.querySelectorAll('img[data-player][data-index]').forEach((img) => {
      const visualPlayer = parseInt(img.getAttribute('data-player'), 10);
      const actualPlayer = visualToActualSeat(visualPlayer);
      const isActive = (gamePhase !== 'call_wait') && (visualPlayer === 0) && (currentTurnVisual === 0) && (actualPlayer === currentTurn) && !(isViewerRiichi && isViewerTurn);
      img.classList.toggle('clickable', isActive);
      img.style.opacity = isActive ? '1' : '0.72';
      img.title = isActive ? '打牌できます' : ('現在の手番は Player ' + currentTurn + ' です');

      img.onclick = function () {
        if (!isActive) return;
        if (gamePhase === 'call_wait') {
          alert('鳴き判定中です。ポン/チー/スルーを選択してください。');
          return;
        }
        const clickedVisualPlayer = parseInt(this.getAttribute('data-player'), 10);
        const clickedPlayer = visualToActualSeat(clickedVisualPlayer);
        const idx = parseInt(this.getAttribute('data-index'), 10);
        if (clickedPlayer !== currentTurn) {
          alert('現在の手番は Player ' + currentTurn + ' です。');
          return;
        }
        discardTile(clickedPlayer, idx, riichiMode);
      };
    });
  }

  function emitSocketAck(eventName, payload) {
    return new Promise((resolve) => {
      if (!socket || !socketReady) {
        resolve(null);
        return;
      }
      socket.timeout(6000).emit(eventName, payload, (err, response) => {
        if (err) {
          resolve({ ok: false, error: 'Socket timeout' });
          return;
        }
        resolve(response || null);
      });
    });
  }

  function updateRoomPanel() {
    const roomText = document.getElementById('room-code-value');
    const seatText = document.getElementById('viewer-seat-value');
    const statusText = document.getElementById('room-status-value');
    const versionText = document.getElementById('room-version-value');
    const startBtn = document.getElementById('room-start-btn');
    if (roomText) roomText.textContent = activeRoomId || '-';
    if (seatText) seatText.textContent = String(viewerSeatId);
    if (statusText) statusText.textContent = roomStatus;
    if (versionText) versionText.textContent = String(roomVersion);
    if (startBtn) startBtn.disabled = !(activeRoomId && roomStatus === 'waiting' && currentUserId && hostUserId === currentUserId);
  }

  async function requestLatestState() {
    if (!activeRoomId || !socketReady) return;
    const ack = await emitSocketAck('game:request_state', {
      token: authToken,
      room_id: activeRoomId,
    });
    if (ack && ack.ok && ack.state) {
      applyCommonStateFromData(ack.state);
    }
  }

  function initSocket() {
    if (typeof io !== 'function') {
      return;
    }
    socket = io({ auth: authToken ? { token: authToken } : {} });
    socket.on('connect', () => {
      socketReady = true;
      emitSocketAck('auth:issue', {}).then((ack) => {
        if (!ack || !ack.ok) return;
        if (ack.token) {
          authToken = ack.token;
          localStorage.setItem('mahjong_auth_token', authToken);
        }
        if (ack.user_id) {
          currentUserId = ack.user_id;
          updateRoomPanel();
        }
      });
      updateRoomPanel();
    });
    socket.on('disconnect', () => {
      socketReady = false;
      updateRoomPanel();
    });
    socket.on('game:state', (state) => {
      applyCommonStateFromData(state);
    });
  }

  async function createRoom() {
    if (!socketReady) {
      alert('Socket接続待機中です。');
      return;
    }
    const ack = await emitSocketAck('room:create', { token: authToken });
    if (!ack || !ack.ok) {
      alert('卓作成に失敗: ' + ((ack && ack.error) ? ack.error : 'unknown'));
      return;
    }
    if (ack.token) {
      authToken = ack.token;
      localStorage.setItem('mahjong_auth_token', authToken);
    }
    currentUserId = ack.user_id || currentUserId;
    activeRoomId = ack.room_id;
    roomVersion = Number.isInteger(ack.version) ? ack.version : roomVersion;
    if (ack.state) applyCommonStateFromData(ack.state);
    updateRoomPanel();
  }

  async function joinRoom() {
    if (!socketReady) {
      alert('Socket接続待機中です。');
      return;
    }
    const input = document.getElementById('room-join-input');
    const roomCode = input ? String(input.value || '').trim().toUpperCase() : '';
    if (!roomCode) {
      alert('room_id を入力してください。');
      return;
    }
    const ack = await emitSocketAck('room:join', { token: authToken, room_id: roomCode });
    if (!ack || !ack.ok) {
      alert('卓参加に失敗: ' + ((ack && ack.error) ? ack.error : 'unknown'));
      return;
    }
    if (ack.token) {
      authToken = ack.token;
      localStorage.setItem('mahjong_auth_token', authToken);
    }
    currentUserId = ack.user_id || currentUserId;
    activeRoomId = ack.room_id;
    roomVersion = Number.isInteger(ack.version) ? ack.version : roomVersion;
    if (ack.state) applyCommonStateFromData(ack.state);
    updateRoomPanel();
  }

  async function startRoomGame() {
    if (!socketReady || !activeRoomId) {
      alert('卓に参加してください。');
      return;
    }
    const ack = await emitSocketAck('room:start_game', { token: authToken, room_id: activeRoomId });
    if (!ack || !ack.ok) {
      alert('開始に失敗: ' + ((ack && ack.error) ? ack.error : 'unknown'));
      return;
    }
    roomStatus = ack.status || roomStatus;
    roomVersion = Number.isInteger(ack.version) ? ack.version : roomVersion;
    await requestLatestState();
    updateRoomPanel();
  }

  function disableTileClickHandlers() {
    document.querySelectorAll('img[data-player][data-index]').forEach((img) => {
      img.onclick = null;
      img.classList.remove('clickable');
      img.style.opacity = '0.72';
    });
  }

  function init() {
    initSocket();

    const createBtn = document.getElementById('room-create-btn');
    const joinBtn = document.getElementById('room-join-btn');
    const startBtn = document.getElementById('room-start-btn');
    if (createBtn) createBtn.addEventListener('click', createRoom);
    if (joinBtn) joinBtn.addEventListener('click', joinRoom);
    if (startBtn) startBtn.addEventListener('click', startRoomGame);

    if (document.querySelectorAll('img[data-player][data-index]').length > 0) {
      setTileClickHandlers();
    }

    refreshTurnInfo();
    updatePlayerStatusBadges(is_riichi, ippatsu_eligible, furiten_list);
    displayAllMelds(Array.isArray(bootstrap.melds) ? bootstrap.melds : [[], [], [], []]);
    renderAgariTiles((bootstrap.agari_tiles && bootstrap.agari_tiles[viewerSeatId]) ? bootstrap.agari_tiles[viewerSeatId] : []);
    renderDoraIndicators(getDoraIndicatorsForRender(bootstrap));
    renderActionArea(bootstrap.pending_calls || [], bootstrap.last_discarded || null);

    for (let p = 0; p < discards.length; ++p) {
      renderDiscards(p);
    }
    updateRoomPanel();
  }

  window.handleImageError = handleImageError;
  window.toggleRiichi = toggleRiichi;

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
