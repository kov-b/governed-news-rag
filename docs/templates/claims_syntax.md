# Claims syntax (verified by scripts/claims.py)

A claim is a displayed number immediately followed by a source tag:

    <display>[src:<expr>]
    <display><!--[src:<expr>]-->        the same, hidden from the reader (README, BENCHMARKS)

<display> examples: 0.812 · 81.2% · +4.3 pp · −18.0% · 142 ms · 1.8 s · $0.42 · 3,214 · 2.1×
<expr> forms:
    path#json.path                          value
    path#a.b - path2#c.d                    difference (e.g. after − before)
    path#a.b / path2#c.d                    ratio
    rel(path#a.b, path2#c.d)                relative change (a − b) / b
Paths are relative to the repo root. JSON paths are dotted; list items use [i].

Display rules:
- "%" with a stored fraction (0–1) multiplies by 100. "pp" means percentage points of a
  difference between fractions. "×" is a ratio. ms/s/$ are taken as stored (ms stored as ms).
- The stored value, rounded to the displayed number of decimals, must equal the display.
- Thousands separators are allowed. A leading +/− must match the sign.

Commands:
    scripts/claims.py verify <files…>   # exit 1 on any mismatch, missing file or key
    scripts/claims.py lint <files…>     # exit 1 on untagged numbers with units (%, pp, ms, s, $, ×)
                                        # outside code blocks and outside <!-- claims:ignore --> regions
    scripts/claims.py strip <file>      # print the file without tags (only if verify passes)
Targets and thresholds that are not measurements go inside <!-- claims:ignore --> … <!-- /claims:ignore -->.
Text inside fenced code blocks, indented code blocks and inline `code spans` is ignored by both
verify and lint, so documentation examples (like the ones above) never fail. Lint also ignores
confidence-level phrases that are not measurements ("95% CI", "95% upper bound", "95% confidence").
