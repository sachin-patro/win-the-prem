# Attribute checks · Chelsea vs Manchester United

Run `python3 -m tests.test_fc27` to reproduce the sweep. Each row compares
100 pairs of first halves on seeds 0–99. The same starting players use
4-3-3 and a high press, with the indicated Chelsea route and central
attacks for United. Both teams play without touchline adjustments. Only
one Chelsea attribute changes, from 55 to 85 for all starters in the
indicated role. Overall ratings, starting fitness, opponent and underlying
random draws stay fixed within each pair.

| Attribute | Role | Route | Mean per first half | 55 | 85 |
| --- | --- | --- | --- | ---: | ---: |
| Pace | Forward | Wide | Shots | 5.90 | 6.84 |
| Acceleration | Forward | Wide | Shots | 6.13 | 6.70 |
| Strength | Forward | Direct | Shots | 5.22 | 5.87 |
| Dribbling | Forward | Wide | Shots | 5.40 | 6.68 |
| Passing | Midfield | Central | Possessions | 18.89 | 23.18 |
| Vision | Midfield | Central | Shots | 6.10 | 6.82 |
| Positioning | Forward | Central | Shots | 6.31 | 6.86 |
| Finishing | Forward | Central | xG | 0.688 | 0.789 |
| Composure | Forward | Central | xG | 0.742 | 0.786 |
| Defending | Defender | Central | Opponent xG | 1.263 | 0.849 |
| Stamina | Midfield | Central | Remaining fitness | 71.82 | 76.32 |
| Kicking | Keeper | Direct | Shots | 5.24 | 5.66 |
| Handling | Keeper | Central | Opponent xG | 0.900 | 0.882 |
| Positioning | Keeper | Central | Opponent xG | 0.915 | 0.885 |
| Diving | Keeper | Central | Opponent xG | 0.913 | 0.883 |
| Reflexes | Keeper | Central | Opponent xG | 0.927 | 0.885 |

Here xG sums the simulator's goal probabilities, which include the
finisher and goalkeeper. These checks measure the direction of a change
inside the engine. Real-world effect sizes remain uncalibrated.

## A shot that changes the score

In the separate regression fixture on seed 241, Chelsea's Cole Palmer
takes a central shot in minute 22. With the former finishing estimate of
64 its goal probability is 9.2% and he misses. At his FC 27 finishing
rating of 82 it rises to 10.5% and he scores. At the next stop in
minute 31 the score is 0–0 versus 1–0. This seed was selected to show
the mechanism. The table above uses consecutive seeds.
