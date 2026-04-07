/**
 * Chess Tutor — frontend app.js
 *
 * Chess logic: chess.js (jhlywa/chess.js ~9.7k stars, top non-AI chess JS project)
 * Board UI: custom CSS grid with unicode pieces
 */

import { Chess } from '/static/chess.bundle.js';

// ── Piece unicode map ──────────────────────────────────────────────────────
const PIECES = {
  P: '♙', N: '♞', B: '♝', R: '♜', Q: '♛', K: '♚',
  p: '♙', n: '♞', b: '♝', r: '♜', q: '♛', k: '♚',
};

function escapeHtml(s) {
  return String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function stripMarkdown(s) {
  return s
    .replace(/^#{1,6}\s+/gm, '')           // headings
    .replace(/\*\*(.+?)\*\*/g, '$1')       // **bold**
    .replace(/\*(.+?)\*/g, '$1')           // *italic*
    .replace(/__(.+?)__/g, '$1')           // __bold__
    .replace(/_(.+?)_/g, '$1')             // _italic_
    .replace(/~~(.+?)~~/g, '$1')           // ~~strike~~
    .replace(/`([^`]+)`/g, '$1')           // `code`
    .replace(/```[\s\S]*?```/g, '')        // code blocks
    .replace(/^\s*[-*+]\s+/gm, '- ')      // normalize bullets
    .replace(/^\s*\d+\.\s+/gm, '')        // numbered lists
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1'); // [links](url)
}

// ── State ──────────────────────────────────────────────────────────────────
let chess       = new Chess();
let flipped     = false;
let selected    = null;   // selected square e.g. "e2"
let legalMoves  = {};     // { from_sq: [to_sq, ...] }
let lastMove    = null;   // { from, to }
let gameActive  = false;
let playerColor = 'white';
let pendingMove = null;   // pawn promotion pending

// ── DOM refs ───────────────────────────────────────────────────────────────
const $board       = document.getElementById('board');
const $moveList    = document.getElementById('move-list');
const $status      = document.getElementById('status-label');
const $evalDisp    = document.getElementById('eval-display');
const $evalBar     = document.getElementById('eval-bar-white');
const $playerLbl   = document.getElementById('player-label');
const $opponentLbl = document.getElementById('opponent-label');
const $btnNew      = document.getElementById('btn-new');
const $btnResign   = document.getElementById('btn-resign');
const $btnFlip     = document.getElementById('btn-flip');
const $btnSend     = document.getElementById('btn-send');
const $chatInput   = document.getElementById('chat-input');
const $chatLog     = document.getElementById('chat-log');

// Modals
const $modalNew     = document.getElementById('modal-new');
const $modalHistory = document.getElementById('modal-history');
const $modalMemory  = document.getElementById('modal-memory');

// ── Board rendering ────────────────────────────────────────────────────────
function buildBoard() {
  $board.innerHTML = '';
  const ranks = flipped ? [1,2,3,4,5,6,7,8] : [8,7,6,5,4,3,2,1];
  const files = flipped ? ['h','g','f','e','d','c','b','a'] : ['a','b','c','d','e','f','g','h'];

  for (const rank of ranks) {
    for (const file of files) {
      const sq = `${file}${rank}`;
      const div = document.createElement('div');
      const isLight = (file.charCodeAt(0) + rank) % 2 === 0;
      div.className = `sq ${isLight ? 'light' : 'dark'}`;
      div.dataset.sq = sq;

      // Coordinate labels
      if (file === (flipped ? 'h' : 'a')) {
        const c = document.createElement('span');
        c.className = 'coord rank';
        c.textContent = rank;
        div.appendChild(c);
      }
      if (rank === (flipped ? 8 : 1)) {
        const c = document.createElement('span');
        c.className = 'coord file';
        c.textContent = file;
        div.appendChild(c);
      }

      div.addEventListener('click', () => handleSquareClick(sq));
      $board.appendChild(div);
    }
  }
}

function renderPieces() {
  const boardData = chess.board();
  for (const el of $board.querySelectorAll('.sq')) {
    const sq = el.dataset.sq;
    // Remove old piece
    const old = el.querySelector('.piece');
    if (old) old.remove();

    const file = sq.charCodeAt(0) - 97; // a=0
    const rank = parseInt(sq[1]) - 1;    // 1=0
    const piece = boardData[7 - rank][file];

    if (piece) {
      const span = document.createElement('span');
      span.className = `piece ${piece.color === 'w' ? 'white' : 'black'}`;
      span.textContent = PIECES[piece.color === 'w' ? piece.type.toUpperCase() : piece.type];
      el.appendChild(span);
      // Mark occupied for hint ring styling
      if (el.classList.contains('hint')) el.classList.add('occupied');
    }
  }
}

function highlightSquares() {
  for (const el of $board.querySelectorAll('.sq')) {
    el.classList.remove('selected', 'hint', 'last-move', 'in-check', 'occupied');
  }

  // Last move
  if (lastMove) {
    getSq(lastMove.from)?.classList.add('last-move');
    getSq(lastMove.to)?.classList.add('last-move');
  }

  // Check
  if (chess.inCheck()) {
    const turn = chess.turn();
    const board = chess.board();
    for (let r = 0; r < 8; r++) {
      for (let f = 0; f < 8; f++) {
        const p = board[r][f];
        if (p && p.type === 'k' && p.color === turn) {
          const sq = `${'abcdefgh'[f]}${8 - r}`;
          getSq(sq)?.classList.add('in-check');
        }
      }
    }
  }

  // Selection & hints
  if (selected) {
    getSq(selected)?.classList.add('selected');
    const dests = legalMoves[selected] || [];
    for (const dest of dests) {
      const el = getSq(dest);
      if (el) {
        el.classList.add('hint');
        if (el.querySelector('.piece')) el.classList.add('occupied');
      }
    }
  }
}

function getSq(name) {
  return $board.querySelector(`[data-sq="${name}"]`);
}

function updateBoard(fen) {
  chess.load(fen);
  renderPieces();
  highlightSquares();
}

// ── Square click handler ───────────────────────────────────────────────────
function handleSquareClick(sq) {
  if (!gameActive) return;
  const turn = chess.turn();
  const myTurn = (turn === 'w' && playerColor === 'white') ||
                 (turn === 'b' && playerColor === 'black');
  if (!myTurn) return;

  const piece = chess.get(sq);

  if (selected) {
    // If clicking a valid destination → attempt move
    if (legalMoves[selected]?.includes(sq)) {
      attemptMove(selected, sq);
      return;
    }
    // Clicking another own piece → reselect
    if (piece && piece.color === turn[0]) {
      selected = sq;
      legalMoves = buildLegalMovesFrom(sq);
      highlightSquares();
      return;
    }
    // Deselect
    selected = null;
    legalMoves = {};
    highlightSquares();
    return;
  }

  // Nothing selected yet
  if (piece && piece.color === turn[0]) {
    selected = sq;
    legalMoves = buildLegalMovesFrom(sq);
    highlightSquares();
  }
}

function buildLegalMovesFrom(sq) {
  const moves = chess.moves({ square: sq, verbose: true });
  const map = {};
  for (const m of moves) {
    map[m.from] = map[m.from] || [];
    map[m.from].push(m.to);
  }
  return map;
}

async function attemptMove(from, to) {
  // Check for pawn promotion
  const piece = chess.get(from);
  const isPromo = piece?.type === 'p' &&
    ((piece.color === 'w' && to[1] === '8') || (piece.color === 'b' && to[1] === '1'));

  const uci = isPromo ? `${from}${to}q` : `${from}${to}`;  // auto-queen for now

  selected = null;
  legalMoves = {};
  highlightSquares();

  await sendMove(uci);
}

// ── API calls ──────────────────────────────────────────────────────────────
async function sendMove(uci) {
  $board.style.pointerEvents = 'none';
  try {
    const res = await fetch('/api/game/move', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ move: uci }),
    });
    if (!res.ok) {
      const err = await res.json();
      setStatus(`Illegal: ${err.detail || 'unknown error'}`);
      return;
    }
    const data = await res.json();
    applyServerState(data);

    if (data.player_move?.classification) {
      showClassificationFeedback(data.player_move.classification, data.player_move.san);
    }
  } catch (e) {
    setStatus('Connection error');
  } finally {
    $board.style.pointerEvents = '';
  }
}

function applyServerState(data) {
  chess.load(data.fen);
  gameActive = data.active;
  playerColor = data.player_color;

  // Track last move (engine move takes precedence for display)
  if (data.engine_move) {
    const uci = data.engine_move.uci;
    lastMove = { from: uci.slice(0, 2), to: uci.slice(2, 4) };
  } else if (data.player_move) {
    // Find from-square from the move list context — best effort from FEN diff
    // Use move_list last entry
    const ml = data.move_list;
    if (ml?.length >= 1) {
      // We don't have explicit from/to from server for player — use chess.js history
      const hist = chess.history({ verbose: true });
      if (hist.length > 0) {
        const last = hist[hist.length - 1];
        lastMove = { from: last.from, to: last.to };
      }
    }
  }

  renderPieces();
  highlightSquares();
  updateMoveList(data.move_list || []);
  updateEval(data.engine_move?.eval_cp ?? data.player_move?.eval_cp ?? null);

  if (data.is_checkmate) {
    const winner = data.turn === 'white' ? 'Black' : 'White';
    setStatus(`Checkmate — ${winner} wins`);
    gameActive = false;
    $btnResign.disabled = true;
  } else if (data.is_stalemate) {
    setStatus('Stalemate — Draw');
    gameActive = false;
    $btnResign.disabled = true;
  } else if (!data.active) {
    setStatus(`Game over — ${data.result || ''}`);
    $btnResign.disabled = true;
  } else if (data.is_check) {
    setStatus('Check!');
  } else {
    const myTurn = data.turn === data.player_color;
    setStatus(myTurn ? 'Your turn' : "Engine thinking…");
  }
}

function setStatus(msg) { $status.textContent = msg; }

function updateEval(cp) {
  if (cp == null) { $evalDisp.textContent = '?'; return; }
  const oriented = playerColor === 'black' ? -cp : cp;
  const pawn = (Math.abs(oriented) / 100).toFixed(1);
  $evalDisp.textContent = oriented >= 0 ? `+${pawn}` : `-${pawn}`;
  const pct = Math.max(5, Math.min(95, 50 + oriented / 10));
  $evalBar.style.height = `${pct}%`;
}

function updateMoveList(moves) {
  if (!moves.length) {
    $moveList.innerHTML = '<span class="move-list-empty">No moves yet</span>';
    return;
  }
  $moveList.innerHTML = '';
  let moveNum = 1;
  for (let i = 0; i < moves.length; i++) {
    const m = moves[i];
    if (i % 2 === 0) {
      const num = document.createElement('span');
      num.className = 'move-num';
      num.textContent = `${moveNum}.`;
      $moveList.appendChild(num);
      moveNum++;
    }
    const token = document.createElement('span');
    token.className = `move-token ${m.by === 'player' ? 'player' : 'engine'} ${m.class || ''}`;
    token.textContent = m.san;
    token.title = m.class ? `Classification: ${m.class}` : '';
    $moveList.appendChild(token);
  }
  $moveList.scrollLeft = $moveList.scrollWidth;
}

function showClassificationFeedback(cls, san) {
  if (!cls || cls === 'best' || cls === 'excellent' || cls === 'engine' || cls === 'unknown') return;
  const msgs = {
    good:        `Good move (${san})`,
    inaccuracy:  `Inaccuracy: ${san} — consider checking alternatives`,
    mistake:     `Mistake: ${san} — a better move was available`,
    blunder:     `Blunder: ${san}! Ask your tutor what went wrong`,
  };
  if (msgs[cls]) {
    addTutorMessage(msgs[cls]);
  }
}

// ── New Game ───────────────────────────────────────────────────────────────
let selectedColor = 'white';

function showNewGameModal() {
  $modalNew.classList.remove('hidden');
}

document.getElementById('btn-cancel-new').addEventListener('click', () => {
  $modalNew.classList.add('hidden');
});

document.getElementById('btn-start').addEventListener('click', async () => {
  const skill = parseInt(document.getElementById('skill-slider').value);
  $modalNew.classList.add('hidden');

  chess = new Chess();
  lastMove = null;
  selected = null;
  legalMoves = {};
  buildBoard();
  renderPieces();
  setStatus('Starting…');
  $btnResign.disabled = false;

  try {
    const res = await fetch('/api/game/new', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ color: selectedColor, skill }),
    });
    const data = await res.json();
    gameActive = true;
    playerColor = data.player_color;
    flipped = playerColor === 'black';
    buildBoard();

    $playerLbl.textContent = `You (${playerColor === 'white' ? 'White ♔' : 'Black ♚'})`;
    $opponentLbl.textContent = `Engine (Skill ${skill})`;

    applyServerState(data);

    // If engine played first
    if (data.engine_first_move) {
      const em = data.engine_first_move;
      lastMove = { from: em.uci.slice(0, 2), to: em.uci.slice(2, 4) };
      renderPieces();
      highlightSquares();
    }
  } catch (e) {
    setStatus('Error starting game');
  }
});

// Color choice buttons
for (const btn of document.querySelectorAll('#modal-new .choice')) {
  btn.addEventListener('click', () => {
    document.querySelectorAll('#modal-new .choice').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    selectedColor = btn.dataset.value;
  });
}

// Skill slider
const $skillSlider = document.getElementById('skill-slider');
const $skillLabel  = document.getElementById('skill-label');
$skillSlider.addEventListener('input', () => {
  $skillLabel.textContent = $skillSlider.value;
});

$btnNew.addEventListener('click', showNewGameModal);

// ── Resign ─────────────────────────────────────────────────────────────────
$btnResign.addEventListener('click', async () => {
  if (!gameActive) return;
  if (!confirm('Resign this game?')) return;
  const res = await fetch('/api/game/resign', { method: 'POST' });
  const data = await res.json();
  applyServerState(data);
  $btnResign.disabled = true;
  addTutorMessage('Game over. Ask me to review the game whenever you\'re ready!');
});

// ── Flip board ─────────────────────────────────────────────────────────────
$btnFlip.addEventListener('click', () => {
  flipped = !flipped;
  buildBoard();
  renderPieces();
  highlightSquares();
});

// ── Chat ───────────────────────────────────────────────────────────────────
$btnSend.addEventListener('click', sendChat);
$chatInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    sendChat();
  }
});

async function sendChat() {
  const msg = $chatInput.value.trim();
  if (!msg) return;
  $chatInput.value = '';

  // Add player bubble
  addChatBubble(msg, 'player');

  // Typing indicator
  const dots = addTypingDots();

  try {
    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: msg }),
    });

    dots.remove();
    const tutorMsg = addChatBubble('', 'tutor');
    let buffer = '';

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const text = decoder.decode(value);
        for (const line of text.split('\n')) {
          if (!line.startsWith('data:')) continue;
          try {
            const ev = JSON.parse(line.slice(5));
            if (ev.type === 'text') {
              buffer += ev.text;
              tutorMsg.querySelector('.msg-content').textContent = stripMarkdown(buffer);
              $chatLog.scrollTop = $chatLog.scrollHeight;
            } else if (ev.type === 'tool_use') {
              const note = document.createElement('div');
              note.className = 'msg-tool';
              note.textContent = `🔧 ${ev.name}(${JSON.stringify(ev.input).slice(0, 60)}…)`;
              tutorMsg.appendChild(note);
              $chatLog.scrollTop = $chatLog.scrollHeight;
            }
          } catch {}
        }
      }
    } finally {
      reader.releaseLock();
    }
  } catch (e) {
    dots.remove();
    addTutorMessage('Connection error — please try again.');
  }
}

function addChatBubble(text, role) {
  const div = document.createElement('div');
  div.className = `msg ${role}`;
  const content = document.createElement('div');
  content.className = 'msg-content';
  content.textContent = text;
  div.appendChild(content);
  $chatLog.appendChild(div);
  $chatLog.scrollTop = $chatLog.scrollHeight;
  return div;
}

function addTutorMessage(text) {
  addChatBubble(text, 'tutor');
}

function addTypingDots() {
  const div = document.createElement('div');
  div.className = 'typing-dots';
  div.innerHTML = '<span></span><span></span><span></span>';
  $chatLog.appendChild(div);
  $chatLog.scrollTop = $chatLog.scrollHeight;
  return div;
}

document.getElementById('btn-clear-chat').addEventListener('click', async () => {
  await fetch('/api/chat/history', { method: 'DELETE' });
  $chatLog.innerHTML = '';
  addTutorMessage('Chat cleared. How can I help?');
});

// ── Tutor panel expand/collapse (tap top bar to toggle) ──────────────────
{
  const $tutor = document.getElementById('tutor-panel');
  const $frame = document.querySelector('.phone-frame');

  function toggleExpand(e) {
    // Don't toggle if they clicked the clear-chat button
    if (e.target.closest('#btn-clear-chat')) return;
    $frame.classList.toggle('chat-expanded');
  }

  document.getElementById('tutor-drag-handle').addEventListener('click', toggleExpand);
  $tutor.querySelector('.tutor-header').addEventListener('click', toggleExpand);
}

// ── History modal ──────────────────────────────────────────────────────────
document.getElementById('btn-history').addEventListener('click', async () => {
  $modalHistory.classList.remove('hidden');
  const list = document.getElementById('history-list');
  list.innerHTML = 'Loading…';
  try {
    const res  = await fetch('/api/games');
    const games = await res.json();
    if (!games.length) {
      list.innerHTML = '<p style="color:var(--text-dim)">No games recorded yet.</p>';
      return;
    }
    list.innerHTML = games.map(g => `
      <div class="history-item">
        <div class="h-result">${escapeHtml(resultLabel(g.result, g.player_color))} — ${escapeHtml(g.opening_name || 'Unknown opening')}</div>
        <div class="h-detail">
          ${escapeHtml(g.created_at?.slice(0, 16) || '')} ·
          Blunders: ${escapeHtml(g.blunders)} · Mistakes: ${escapeHtml(g.mistakes)} · ${escapeHtml(g.moves_count)} moves
        </div>
      </div>
    `).join('');
  } catch {
    list.innerHTML = '<p>Failed to load.</p>';
  }
});

function resultLabel(result, color) {
  if (!result) return '?';
  if (result === '1/2-1/2') return 'Draw';
  const playerWon = (result === '1-0' && color === 'white') ||
                    (result === '0-1' && color === 'black');
  return playerWon ? '✅ Win' : '❌ Loss';
}

document.getElementById('btn-close-history').addEventListener('click', () => {
  $modalHistory.classList.add('hidden');
});

// ── Memory modal ───────────────────────────────────────────────────────────
document.getElementById('btn-memory').addEventListener('click', () => {
  $modalMemory.classList.remove('hidden');
  loadMemoryLayer('current');
});

async function loadMemoryLayer(layer) {
  const pre = document.getElementById('memory-pre');
  pre.textContent = 'Loading…';
  try {
    const res  = await fetch(`/api/memory/${layer}`);
    const data = await res.json();
    pre.textContent = data.content;
  } catch {
    pre.textContent = 'Failed to load.';
  }
}

for (const tab of document.querySelectorAll('.tab')) {
  tab.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    tab.classList.add('active');
    loadMemoryLayer(tab.dataset.layer);
  });
}

document.getElementById('btn-close-memory').addEventListener('click', () => {
  $modalMemory.classList.add('hidden');
});

// ── Close modals on backdrop click ─────────────────────────────────────────
for (const overlay of document.querySelectorAll('.modal-overlay')) {
  overlay.addEventListener('click', (e) => {
    if (e.target === overlay) overlay.classList.add('hidden');
  });
}

// ── Init ───────────────────────────────────────────────────────────────────
buildBoard();
renderPieces();
