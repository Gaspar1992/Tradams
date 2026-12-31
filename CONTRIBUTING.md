# Contributing to TradAms

Thank you for contributing to **TradAms**. Please follow these guidelines to keep `master` green during parallel pull request waves and preserve the Amstrad CPC Low-RAM budget.

## Low-RAM Headroom Floor Guardrail

`TradAms/cfg/build_config.mk` defines the Low-RAM ceiling (`LOW_RAM_CEILING ?= 0x9700`) and the minimum headroom floor (`LOW_RAM_HEADROOM_MIN`) enforced in CI via `STRICT_HEADROOM_FLOOR=1` (`TradAms/Makefile` `check-ceiling` target and `.github/workflows/ci.yml`).

- **Do not raise `LOW_RAM_HEADROOM_MIN` inside feature, bugfix, or refactor pull requests.** Feature and optimization PRs must leave `LOW_RAM_HEADROOM_MIN` unchanged.
- **Ship `LOW_RAM_HEADROOM_MIN` increases in a dedicated post-wave pull request.** Once active parallel Z80 pull requests have finished merging into `master`, open a standalone PR that only updates `LOW_RAM_HEADROOM_MIN` in `TradAms/cfg/build_config.mk` so `build-and-test` verifies the tightened floor against the latest `master`.
- **Keep CI headroom enforcement intact.** Do not weaken `STRICT_HEADROOM_FLOOR=1`, skip `check-ceiling` in `.github/workflows/ci.yml`, or change `LOW_RAM_CEILING` (`0x9700`) and `check-ceiling` failure behavior in `TradAms/Makefile`.

Decoupling headroom floor bumps from parallel Z80 PR waves prevents stale-base PRs from landing against a newly tightened floor, breaking `master`, and blocking unrelated `web/` pull requests.

## Branch Freshness and Required Checks

- Keep your PR branch up to date with `master` before merging.
- Wait for the required `build-and-test` workflow (`.github/workflows/ci.yml`) to pass on the updated branch before merging.

### Local Verification Commands

```bash
# Verify DEBUG=1 build and strict Low-RAM headroom floor
make -C TradAms DEBUG=1
make -C TradAms DEBUG=1 STRICT_HEADROOM_FLOOR=1 check-ceiling

# Verify DEBUG=0 (Release) build and strict Low-RAM headroom floor
make -C TradAms DEBUG=0
make -C TradAms DEBUG=0 STRICT_HEADROOM_FLOOR=1 check-ceiling

# Run headless Z80 test suite (against DEBUG=0 build)
cd TradAms && pytest -v tests
```

## Maintainer Repository Settings

To enforce up-to-date status checks and one-click branch updates on GitHub (without requiring Merge Queue or altering merge methods/review rules):

1. **Require branches to be up to date before merging** in ruleset `Protect master` (id `30408985`):
   - Set `strict_required_status_checks_policy: true` on the `required_status_checks` rule (with `build-and-test` required), preserving existing merge methods (`merge`, `squash`, `rebase`) and review rules.
   - Via GitHub CLI (fetches the current ruleset and updates only `strict_required_status_checks_policy`):
     ```bash
     gh api repos/Gaspar1992/Tradams/rulesets/30408985 \
       | jq '{
           name,
           target,
           enforcement,
           bypass_actors,
           conditions,
           rules: (.rules | map(
             if .type == "required_status_checks" then
               .parameters.strict_required_status_checks_policy = true
             else . end
           ))
         }' \
       | gh api -X PUT repos/Gaspar1992/Tradams/rulesets/30408985 --input -
     ```
2. **Enable "Always suggest updating pull request branches"** in **Settings → General → Pull Requests** (`allow_update_branch: true`):
   ```bash
   gh api -X PATCH repos/Gaspar1992/Tradams -F allow_update_branch=true
   ```
3. **Verify both settings**:
   ```bash
   gh api repos/Gaspar1992/Tradams/rulesets/30408985 \
     --jq '.rules[] | select(.type=="required_status_checks") | .parameters'
   gh api repos/Gaspar1992/Tradams --jq '{allow_update_branch}'
   ```
