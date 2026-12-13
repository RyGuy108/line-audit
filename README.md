# line-audit

Two lists that should agree, a rulebook that says why a difference matters,
and a person who needs every finding with its dollars and its source. One
engine, two uses:

- **Collision supplements:** a body shop's estimate against the insurer's.
  Every short pay, the money behind it, the kind of source a shop cites, a
  supplement draft and follow-up dates.
- **Coverage gaps:** a customer contract's insurance requirements against
  quoted policies. Missing lines, short limits, missing contract terms and AI
  exclusions hidden as form numbers, with quotes ranked by what still blocks.

Standard library only. Python 3.9+.

## Why these two

**Body shops.** Shops lose money on lines they never dispute: the published
labor times leave out operations like blending, feather-prime-block, scans
and calibrations, and insurers often don't pay them unless the shop asks
with a source. The yearly "Who Pays for What?" surveys keep showing large
gaps between what shops ask for and what insurers pay. A short pay under a
few hundred dollars usually costs more estimator time to fight than it
recovers, so it gets eaten. A check that lists every line in seconds changes
that math.

**Frontier-tech insurance.** From January 2026, ISO made three optional
generative AI exclusions available for commercial general liability
(CG 40 47, CG 40 48, CG 35 08). They are attached account by account, so the
same robot can be covered at one insurer and excluded at the next, and the
only sign is a form number on the endorsement list. Customer contracts add
their own limits and terms on top.

## Collision

```bash
pip install .
line-audit collision --shop examples/shop.csv --insurer examples/insurer.csv \
    --rates examples/rates.json --system CCC --claim 26-114882 \
    --sent 2026-12-14 --draft supplement.txt
```

Each estimate row is `operation, description, labor_type, hours, part_type,
part_price, other`. Lines pair on operation and description.

| Rule | Finds |
|---|---|
| C-NOTINC | A not-included operation (blend, scans, calibration, flex additive, ...) left off |
| C-OMIT | Any other line or charge left off |
| C-HOURS | Labor hours cut |
| C-RATE | Labor rate below the shop's posted rate |
| C-PART | OEM part written as aftermarket or used |
| C-PRICE | Same part type, lower price |
| C-ADDED | A line only on the insurer's side (info, often a renamed line) |

Hours and rate findings on one line add up to that line's gap, so nothing is
counted twice. The built-in citations name the kind of source; a rulebook
JSON (`--rules`) swaps in the exact guide page or OEM document per rule.
`--paid` reconciles a payment against what was asked.

The supplement draft is a draft. It never leaves the tool; the shop checks
each line and sends it under its own name.

## Coverage

```bash
line-audit coverage --requirements examples/requirements.json \
    --quote examples/quote_a.json --quote examples/quote_b.json --strict
```

| Rule | Finds |
|---|---|
| V-MISSING | A required line not quoted |
| V-LIMIT | A limit below the contract; info when an umbrella fills it |
| V-TERM | Additional insured, waiver of subrogation or primary and non-contributory missing |
| V-DEDUCT | Deductible above the contract's cap |
| V-AIEXCL | An ISO AI exclusion form in any spelling, or an endorsement titled as an AI or autonomy exclusion |

An umbrella only counts toward a primary limit when `umbrella_fills` is on,
and only with room above what the contract asks the umbrella itself to
carry. If the umbrella has its own AI exclusion, the fill drops to a medium
finding, since it may not respond to the claims that matter. The umbrella's
room is compared per limit, which is a simplification for aggregates.

`--strict` exits 2 when even the best quote has a blocking gap, so it can
gate a renewal checklist.

## Design notes

- Rules are data. Severity and citation come from a rulebook that a shop or
  broker can edit without touching code.
- The engine pairs, it doesn't guess. Fuzzy matching would hide a renamed
  line; an unpaired line on each side is shown instead.
- Findings carry amounts, so a report always says what a fight is worth.

## Tests

```bash
python -m unittest discover -s tests -t . -v
```
