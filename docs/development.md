# Development

## Pull request checks

Pull requests and pushes to main run Ruff, offline tests on Python 3.11 and
3.14, and a deterministic rebuild of the three saved scenarios. CI uses no
model credentials. Run the same checks from a clean working tree.

```sh
uvx ruff@0.17.8 check .
uvx ruff@0.17.8 format --check .
python3 -m unittest discover -v
python3 -m prem.scenarios
git diff --exit-code -- prem/snapshots
```
## Optional Harbor runner

Use [Harbor with Docker](../harbor_prem/README.md) to run and independently
verify the same benchmark. The default two-match check uses a script and
requires no model credentials. You can also export the task for Harbor's CLI
or run the manager with your local Codex subscription or OpenRouter.

```sh
python3 -m harbor_prem
```
