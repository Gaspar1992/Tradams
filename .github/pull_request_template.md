## Summary

<!-- Describe the changes in this pull request. -->

## Checklist

- [ ] `LOW_RAM_HEADROOM_MIN` in `TradAms/cfg/build_config.mk` is unchanged (floor increases must ship in a dedicated post-wave PR; see `CONTRIBUTING.md`).
- [ ] Branch is up to date with `master` and `CI Gate` passes (covering `web-test-and-build` and conditional `build-and-test` for both `DEBUG=1` and `DEBUG=0` with `STRICT_HEADROOM_FLOOR=1`).
- [ ] Relevant Z80 (`cd TradAms && pytest -v tests`) and/or `web/` checks pass locally.
