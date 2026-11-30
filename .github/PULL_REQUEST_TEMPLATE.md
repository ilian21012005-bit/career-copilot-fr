## Summary

Briefly describe the changes introduced by this PR.

## Type of Change

- [ ] Bug fix
- [ ] New feature
- [ ] Security / hardening
- [ ] Documentation / OSS maintenance

## Zero-PII & Quality Checklist

- [ ] No personal PII, real cities, personal emails/phones, `.env`, `*.db*`, or `candidate-profile.json` added
- [ ] `ruff format --check src tests scripts` passes
- [ ] `ruff check src tests scripts bot` passes
- [ ] `ty check src` passes
- [ ] `DISABLE_AI=1 STANDALONE_CAREER_MODE=1 pytest -q` passes
- [ ] `python3 scripts/verify_oss_export.py --source .` reports `CLEAN`
- [ ] Web UI changes (if any) keep zero `innerHTML`, zero inline `style=`, and respect file line budgets
