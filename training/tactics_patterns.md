# Chess Tactics Patterns

## Forcing Moves Hierarchy
When calculating, check:
1. Checks
2. Captures
3. Threats

Always look for your opponent's forcing moves too.

---

## Pattern Library

### 1. Back Rank Mate
**Signature**: Rook or queen delivers checkmate on the 8th/1st rank; king blocked by own pawns.
**Prevention**: Create a "luft" (escape square) by moving h3/g3 for a kingside-castled king.
**Pattern**: Qxd8+ Rxd8 Rxd8#

---

### 2. Smothered Mate
**Signature**: Knight delivers checkmate to a king surrounded by its own pieces.
**Classic sequence**: Qh5+ Kf8 (forced) Ng6+ Kg8 Ne7++ Kh8 Qg8+!! Rxg8 Nf7#
**Key**: Queen sacrifice forces the king to a corner blocked by its own rook.

---

### 3. Arabian Mate
**Signature**: Rook and knight cooperate — rook cuts off files, knight delivers mate.
**Pattern**: Knight on f6, rook on h8, king on h7 → Rh7#? No — rook on g7, knight on f5, king on h8 → Rh8#.

---

### 4. Scholar's Mate
**Signature**: 4-move checkmate: 1.e4 e5 2.Bc4 Nc6 3.Qh5 Nf6?? 4.Qxf7#
**Defence**: 3...g6 4.Qf3 Nf6 — always develop and block the Queen's diagonal.

---

### 5. Discovered Check / Attack
**Signature**: Move a piece to reveal an attack by a piece behind it.
**Most powerful**: The moving piece also creates its own threat → double attack.
**Example**: White bishop on d3, queen on g6, pawn on e4 moves to e5 revealing bishop check + queen attacks.

---

### 6. Windmill
**Signature**: Alternating discovered checks and regular checks — rook seizes multiple pawns.
**Example**: Rxg7+ Kh8 Rxf7+ Kg8 Rg7+ Kh8... each check allows the rook to capture a pawn.

---

### 7. Greek Gift Sacrifice
**Signature**: Bxh7+ — bishop sacrifice on h7 (or h2 for black) to strip the king's pawn cover.
**Winning condition**: Must have knight ready for Ng5+, queen for Qh5, and king not yet able to escape.
**Classic continuation**: 1.Bxh7+ Kxh7 2.Ng5+ Kg8 (or Kg6) 3.Qh5 → unstoppable mate threats.

---

### 8. Zwischenzug (In-between Move)
**Signature**: An intermediate move (usually a check or strong threat) inserted before an expected recapture.
**Example**: Instead of recapturing immediately, play a check that forces the opponent to react, then recapture with tempo.

---

### 9. X-Ray Attack
**Signature**: A piece attacks through another piece.
**Common**: Queen and rook on the same file/rank — moving one reveals the other's attack.
**Defensive use**: Two rooks on the same file defend each other through the enemy piece.

---

### 10. Overloaded Piece
**Signature**: A single piece is defending two things simultaneously.
**Tactic**: Attack both targets — the defender can only save one.
**Example**: Rook defending both a passed pawn and a back-rank mate threat — cannot do both.

---

## Calculation Framework (CCTV)

**C**hecks — list all checks, order by most forcing
**C**aptures — list all captures
**T**hreats — list all threats (mates, piece wins)
**V**erify — after finding a candidate, calculate 2-3 more moves deep; look for refutations

---

## Pattern Recognition Drills

Practice these positions regularly:
- Back rank weakness identification (look for weak back rank before sacrifices)
- Knight fork geometry (L-shape attacks on key squares)
- Pin along diagonals (queen/bishop vs undefended piece + king)
- Removing the defender (capture or deflect the only piece guarding a weakness)
- Mating net construction (coordinate queen + bishop, or queen + rook)
