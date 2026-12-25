# Disciplinary calibration

Engine 1.1 keeps one incident draw per minute. A straight red occupies the
first 0.0008 of that draw. The booking interval is 0.046 plus 0.013 when
pressing high. A player already on a yellow gets 12% of that booking
interval, a modelling assumption for more cautious play. A repeat booking
sends the player off. A direct red remains a direct red even if the player
was already booked. No cards are added or removed to meet a quota.

## Development check

The [same audit](quality.md) ran for 200 seasons on development seeds 1–10.
For incident counts, use one league per seed with Fulham assigned the
reference manager. The [new rows](discipline.json) cover 3,800 fixtures.

| Per 380 matches | Engine 1.0 | Engine 1.1 |
|---|---:|---:|
| Straight red flag | 30.8 | 27.2 |
| Second yellow flag | 155.4 | 19.9 |
| All dismissals | 186.2 | 47.1 |
| Emergency responses | 10.7 | 4.3 |
| Injuries | 214.8 | 214.5 |
| Goals | 1,006.1 | 1,005.4 |

The old log classified all dismissals of previously booked players as
second yellows, so compare the total across versions. The new leagues
ranged from 38 to 53 dismissals. For historical context, the Premier
League averaged 45.5 per season from 2018/19 to 2021/22.
[Premier League disciplinary figures](https://www.premierleague.com/en/news/3533373)

The coefficients are tuned on development simulations. This comparison
does not validate player-specific discipline or determine a future season's
rate. Cross-match suspensions remain outside the model.

Use a fresh experiment root for new runs. Historical season manifests
select the old rules on replay. The three touchline studies preserve
their original histories up to the decision and use current rules for
new continuations. The published historical choices are tested on 1.0.
