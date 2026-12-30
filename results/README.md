# Chelsea results · 2026/27

Five models managed Chelsea in separate simulations. Each played the same
38 fixtures three times. Muse Spark Open and Gemini 4 Neon each won the
league once. Muse finished one point ahead of the reference manager over
114 matches.

[Download the leaderboard CSV](leaderboard.csv) · [Scoring rules](../benchmark-spec.md) · [Run the benchmark](../harbor_prem/README.md#run-the-official-three-seasons)

## Points and league finishes

Each seed column shows Chelsea’s points and final position. The score is
the average points gained or lost against the reference manager on the same
three seeds.

| Manager | 1001 | 1002 | 1003 | Mean points | Score | 95% interval |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Muse Spark Open | 91 (2nd) | 98 (1st) | 89 (2nd) | 92.67 | +0.33 | −2 to +2 |
| Claude Opus 5.6 | 85 (2nd) | 93 (2nd) | 91 (2nd) | 89.67 | −2.67 | −8 to +4 |
| Gemini 4 Neon | 81 (2nd) | 92 (2nd) | 96 (1st) | 89.67 | −2.67 | −12 to +9 |
| GPT-6.3 Astra | 77 (3rd) | 93 (2nd) | 78 (2nd) | 82.67 | −9.67 | −16 to −4 |
| DeepSeek V4.1 Flash 1214 | 70 (4th) | 84 (3rd) | 80 (3rd) | 78.00 | −14.33 | −23 to −7 |
| Reference policy (v4) | 93 (2nd) | 97 (2nd) | 87 (3rd) | 92.33 | — | — |

For example, Muse scored 2 fewer points than the reference on seed 1001,
then 1 and 2 more on the other seeds. Its score is (−2 + 1 + 2) / 3 = +0.33.
Opus and Neon tied on points despite their different title counts. The
intervals resample the three paired differences. With so few seasons,
small leads are uncertain.

## Run details

The [OpenRouter runner](../docs/models.md#compare-models-with-openrouter)
ran all five models at [revision 9b155a5](https://github.com/sachin-patro/win-the-prem/tree/9b155a5744524bc67a9dadd4adb6b0203b4cc163)
with full control, the standard preset, match engine 1.2 and reference
policy v4. All 15 pairs qualified. Both sides of each pair passed replay
verification. The CSV includes exact model IDs.

The [example replays](../docs/replay.md) use scripted managers. The
[engine checks](validation/) use separate development scenarios.
