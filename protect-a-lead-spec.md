# Protect a 1–0 Lead

## Goal

Build a small soccer simulator and use it to fine-tune an open-weight language model on Prime Intellect. The model plays the closing 15 minutes of a match while leading 1–0 with ten players. Find out whether training helps it hold the lead more often than the same model before training and a coach that always sits deep.

Build and verify the local simulator first. Then prepare one short hosted RL run with a saved checkpoint. The scope of the experiment is tactical decision-making inside this simulator.

## The game

Each episode starts at minute 75, with our team up 1–0, down a player, and with one substitution left. The coach makes one decision at minutes 75, 80, and 85. At each decision, show the score, remaining substitution, wide defender fatigue, and a short match report with clues about where the opponent is creating pressure. The opponent favors either wide attacks or central overloads. Keep its underlying strategy and the simulation probabilities private. Include occasional misleading clues so the coach can use observations across turns.

For example, at 80 minutes the score is still 1–0. The opposing winger has reached the byline twice, our fullback is fading, and their midfielders have started making late runs. The coach must decide whether to reinforce the flank, close the middle, keep an outlet high, sit deep, or use the last sub.

| Action | Effect |
| --- | --- |
| `SIT_DEEP` | Reduces both kinds of threat moderately and offers few counterattacks. |
| `PROTECT_WIDE` | Reduces wide threat and leaves more space in the middle. |
| `PACK_MIDDLE` | Reduces central threat and gives up more space out wide. |
| `KEEP_OUTLET_HIGH` | Increases our counterattacking chance at the cost of some defensive cover. |
| `FRESH_LEGS` | Uses the last sub to reduce wide defender fatigue while retaining the current tactic. Available once per episode. |

After a legal action, simulate five minutes, return a short account of what happened, and update the score, fatigue, and time. Continue after an equalizer or a second goal. End at minute 90. The simulator alone decides the result. Award **1 for a win, ⅓ for a draw, and 0 for a loss**. Report the win rate separately. An illegal action or a rollout that ends before full time scores 0 and is logged separately. Track provider or runner failures separately from tactical losses.

### Simulator defaults

- Use synthetic scenarios and a standard-library Python simulator. Sample initial wide defender fatigue from 35–75 on a 0–100 scale. Increase it each segment, with extra fatigue when defending wide pressure. A substitution removes 35 fatigue, floored at zero. Start in `SIT_DEEP`.
- For each five-minute segment, choose a pressure lane that matches the opponent’s preference 80% of the time. Use separate random draws for opponent pressure, clues, and each team scoring. Make the most recent clue favor the upcoming lane about 75% of the time. Keep fatigue effects, scoring rates, and clue accuracy in one readable configuration.
- Start with a 0.28 opponent goal probability per segment before adjustments. Use wide/central multipliers of `0.82/0.82` for `SIT_DEEP`, `0.48/1.16` for `PROTECT_WIDE`, `1.16/0.48` for `PACK_MIDDLE`, and `1.06/1.06` for `KEEP_OUTLET_HIGH`. For wide attacks, add up to 0.10 as fatigue approaches 100. Start with respective scoring probabilities of `0.025`, `0.045`, `0.045`, and `0.12` for our team. Clamp probabilities to valid ranges. These are starting values for gameplay calibration.
- Give every scenario a stable ID and seed. For a given seed and turn, reuse the same exogenous random draws across policies, even when they choose different tactics. A seed plus an action sequence must reproduce the same match. Never expose seeds, hidden lane choices, or future draws in model observations.

## Local implementation and checks

Deliver a playable terminal demo, automated tests, and a script that evaluates policies without a model API. Run at least a fixed `SIT_DEEP` coach, fixed `PROTECT_WIDE` and `PACK_MIDDLE` coaches, a fixed `KEEP_OUTLET_HIGH` coach, and a scripted coach that responds to the visible clues and fatigue. Report wins, draws, losses, average reward, and results by opponent style. Save at least one readable match replay.

Use disjoint development, training, and held-out seed ranges. Reserve 400 held-out matches, balanced across opponent styles. Calibrate only on development matches. On development seeds, check that `PROTECT_WIDE` beats `PACK_MIDDLE` against wide opponents and that the ordering reverses against central opponents. The scripted coach should beat the best fixed tactic on average reward across both styles before a paid run is worth attempting. If it cannot, revise the game locally and show the baseline comparisons. Cover deterministic replay, one-sub enforcement, three-turn termination, exact reward mapping, and isolation between concurrent episodes in tests.

## Prime Intellect integration

1. **Wrap the simulator in a Verifiers v1 taskset.** Read Prime’s [environment-authoring skill](https://github.com/PrimeIntellect-ai/verifiers/blob/main/skills/create-environments/SKILL.md) before writing the wrapper. Try the built-in `null` harness with a stateful `choose_tactic` tool that accepts one allowed action and returns the next observation. Keep match state per episode and finalize the score from simulator state. Verify that the selected model and runtime support this multi-turn tool loop before dispatch. Reuse the simulator unchanged in local and hosted runs. [Building environments](https://docs.primeintellect.ai/verifiers/building-environments) · [Harnesses](https://docs.primeintellect.ai/verifiers/harnesses)
2. **Prepare a small Hosted RL run.** Use a supported small instruction model with verified tool calling, `mode = "rl"`, one trainer GPU and one inference GPU, a short step limit, and `[ckpt]` configured to save the final checkpoint. Generate scenario seeds in the taskset. Prepare a *private* Environments Hub package for the run and pin its version in the config after publication is approved. Run a local scripted or mock-model integration check first. [Hosted RL configuration](https://docs.primeintellect.ai/hosted-training/hosted-rl)
3. **Preflight on the personal workspace.** Check `prime train gpus`, confirm on-demand access and available funds, and use `prime train validate <config>` against the published package before dispatch. Present the GPU type, two-GPU hourly rate, step limit, proposed maximum billed runtime, and expected charge for approval. The last observed rate was **$3.89 per GPU-hour** on an RTX Pro 6000, or **$7.78/hour** for two GPUs. At that rate, ten billed minutes costs about **$1.30** in GPU time. This is a cost example. Refresh the rate and account for model startup, evaluation time, and any trace storage. Get explicit approval before publishing the package or starting any paid training, evaluation, or deployment. [Training billing](https://docs.primeintellect.ai/hosted-training/billing)
4. **Measure improvement.** Compare the starting weights and the final checkpoint on the same held-out scenarios with the same action protocol and sampling settings. Run this comparison inside the training job if the supported configuration can evaluate both checkpoints, or price and approve the separate evaluation path. Keep the held-out scenarios out of training and tuning. Compare the model with the scripted baselines and report invalid-action rates alongside win, draw, and loss rates. Treat improvement as a result to measure. A completed run can be informative even if win rate stays flat.

If the user chooses the lower-cost managed training path, generate prompt/action demonstrations by simulating each candidate action over multiple continuations and selecting the best by expected reward. Train on those examples with one-GPU Hosted SFT and score the resulting model in the same three-turn game. Use the separately approved SFT volume and training budget for that path. [Hosted SFT](https://docs.primeintellect.ai/hosted-training/hosted-sft)

## Handoff and completion

- Provide a README with exact local play, evaluation, test, and Prime commands. Include the simulator, the Verifiers package, the training config, and the results of the local calibration checks.
- For an approved hosted run, provide the run ID and dashboard link, model and environment versions, terminal status, checkpoint step and readiness, measured usage where available, before/after metrics, and one match replay that illustrates a decision the model made.
- If approval, account access, or runtime compatibility blocks cloud execution, finish the local deliverables and record the specific blocker and verified preflight results.
