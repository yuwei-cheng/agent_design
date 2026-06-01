# Draft: Bug report for github.com/databricks/officeqa scorer (reward.py)

> Status: DRAFT — not filed. To be reviewed and submitted by a human after the
> hill-climbing campaign concludes.

## Summary

`extract_numbers_with_context()` in `reward.py` mis-parses ground-truth strings that
contain comma-separated number lists *without* a space after the comma. This makes at
least one OfficeQA Pro question (UID0120) unwinnable for any system that formats list
answers in the conventional `[a, b]` style, and creates a hidden coupling between
answer formatting and scoring correctness.

## The bug

The thousands-separator normalization regex (reward.py, ~line 47):

```python
text_no_commas = re.sub(
    r'\d{1,3}(?:,\d{3})+(?:\.\d+)?',
    lambda m: m.group().replace(',', ''),
    text,
)
```

treats any `<1-3 digits>,<3 digits>` sequence as a thousands separator. In a list answer
written without a space after the comma, the digits on both sides of the list comma
falsely match this pattern.

## Reproduction

UID0120's ground truth is `[44.00,231.52]` (no space after the comma):

```python
from reward import score_answer

gt = "[44.00,231.52]"
score_answer(gt, "[44.00, 231.52]")   # -> 0.0  (conventional formatting; should be 1.0)
score_answer(gt, "[44.00,231.52]")    # -> 1.0  (only an exact byte-level format mirror scores)
```

What happens internally: in the GT, `00,231.52` matches the thousands regex and the comma
is stripped, so the GT is parsed as the single number `44.00231.52` fragments rather than the
two numbers `44.00` and `231.52`. A prediction formatted with a space parses correctly into
two numbers, and the multi-number match then fails. Only a prediction that is mangled the
*same way* as the GT can match.

The same asymmetry exists in reverse: for GTs written *with* a space (`[a, b]`), predictions
written *without* a space score 0.0.

## Impact

- UID0120 is effectively unwinnable: the question text ("comma-separated values enclosed in
  square brackets") gives no hint about spacing, and 17 other questions' GTs use the
  `[a, b]` spaced style — so a system must guess the GT author's spacing per-question.
- Any benchmark consumer that doesn't reverse-engineer this scorer behavior loses points
  on formatting rather than on data/reasoning quality.

## Suggested fix

Exclude commas that are immediately followed by a digit-run that itself contains a decimal
point from thousands-separator stripping, or (simpler) only strip commas when the full
match is not adjacent to `[`, `]`, or another comma-number boundary. A minimal robust
option: parse bracketed lists by splitting on commas *first*, then extract numbers from each
element independently.

A second, related issue (already documented in the benchmark's own materials): `-$156.11`
parses as positive 156.11 because the `$` separates the minus sign from the digits in the
number regex `-?\d+\.?\d*%?`.

## Note on comparability

We have NOT modified reward.py in our local evaluation pipeline — all reported scores use
the official scorer as-is, so they remain comparable with other participants.
