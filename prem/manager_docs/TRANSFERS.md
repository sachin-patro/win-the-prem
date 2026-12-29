
## In a transfer window (`window`)

A window opens before the matches in weeks 1 and 20. Players move only
between the 20 league clubs. Money is in whole millions of pounds.

First you are asked whether to enter. The players for sale and their prices
appear once you enter. Entering is free and doesn't commit you to a deal. If
you decline, you keep your squad and rivals trade without you.

{"week":1,"enter":true}

After entering you get up to three rounds. Each round can hold any number
of bids and answers. It ends when you submit it. Copy `week` and `round`
from the observation. Set `done` to true to leave after this round.
Leaving is final. You can't bid again this window, even if a bid fails.

{"week":1,"round":1,"buy":[{"id":"m12","bid":38}],"sell":[{"id":"7","ask":30},{"id":"19","accept":true}],"done":false}

**Market list.** `window.market.clubs` lists each club's players as rows.
`columns` names the values. `price` is the club's asking price and `out` is
weeks unavailable. Ages are whole years. Market ids such as `m12` work only in
`buy`. A player who joins you gets a squad number. The list leaves out players
whose club can't spare anyone in that position or has ended talks with you, and
players who have already moved.

**Buying.** `bid` is your offer for one player. Each club has a secret lowest
price, from 80% to 100% of the asking price, fixed for the window.

- At or above the lowest price, the club agrees to your bid. A bid above
  the asking price counts as the asking price.
- Up to 15% below the lowest price, the club rejects it and names a `counter`
  it would accept. You can bid again next round, but the club holds nothing
  for you. A rival can buy the player first, or enough of the player's
  teammates that the club can't spare anyone else in that position.
- Lower than that, talks for the player end until the next window.

Rivals pay each other the full asking price, and they buy most in the first
round. Every club's deals in a round settle together, so a listed player can
still slip away. The club refuses if other sales leave it short in that
position. The player refuses if they are in their club's best eleven and that
eleven averages at least five rating points more than yours. If several clubs
agree a fee, the player prefers the one where fewer teammates in the same role
are rated as high, then the higher-placed club. Your bids settle in the order
you list them, until your money or squad places run out.

**Selling.** You can sell only players listed in `window.offers`, using their
squad number. Accept the offer, or ask for more. Most clubs start below the
most they will pay. If you ask up to 15% over that limit the club improves its
offer for the next round. If you ask for more, it leaves. An offer you don't
answer lapses. Sales settle before purchases, so you can spend that money in
the same round.

**Limits.** You need a squad place for each player aged 22 or over. `seniors`
counts them and `senior_limit` is your limit. Younger players need no place. A
player can move once per season. Nothing limits how many players you sell, or
stops you from selling ones you need. Youth players fill in only if you cannot
field a team.

`window.results` reports your last round and `window.deals` lists every
transfer this window. Unspent money carries over to week 20 and has no value
after that.
