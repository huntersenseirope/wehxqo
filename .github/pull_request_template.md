### Hypothesis
<!-- 1–2 sentences describing the structural, statistical, or calibration change -->

### Causality & Anti-Leakage Verification
- [ ] Ran `python3 verify_candidate.py` — Causality check is `PASS` (`max_abs_diff == 0.0`)
- [ ] `benchmark.py` scoring logic is unmodified
- [ ] Rows with `complete == False` are excluded from walk-forward scoring
- [ ] Any macroeconomic feature uses a realistic publication lag

### Paste Output of `python3 verify_candidate.py`
```markdown
<!-- Paste the Markdown table printed by `python3 verify_candidate.py` here -->
```

### Corridor & Milestone Impact
- Summary of `q10 / q50 / q90` shifts across 12M, 24M, 36M, 48M, 60M (or "unchanged").
