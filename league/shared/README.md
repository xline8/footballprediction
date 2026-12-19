# Shared league engine modules

Some per-league engines were copied league to league until several leagues
ran byte-identical code under different directories. Where the copies are
provably identical, the implementation can live once here, with a thin
re-export shim left at each league's original engine path so the daily
runner (which loads engines by file path from `league/runner/active.yaml`)
and each league's harness (which imports from its engine directory) keep
working unchanged. No league configuration changes when a family migrates:
`active.yaml`, harnesses, data builders, and gate verdict files are not
touched.

## Change rule

**Changing a shared module is a new method, never a refactor.** The leagues
that import it were gated on exactly this code. Any edit — constants, decay,
shrinkage, probability mechanics, even a "cleanup" that changes behaviour —
requires Gate Zero and a re-gate for every importing league, or a fork back
to a per-league module for the leagues that do not re-gate. It must never
ride along in a refactoring commit.

`tests/test_shared_cards_model.py` hash-pins `cards_model.py` so an edit
cannot land silently; updating the pin is only legitimate together with the
gate evidence for the new method.

## cards_model.py — provenance manifest

Docstring-stripped AST hash (md5 of `ast.dump` with docstrings removed):
`7544846abb68a88b4cdfee83a5a0f353`. The shared file is byte-identical to the
original per-league modules apart from its module docstring.

| League | Original `engine/cards/model.py` md5 | Original docstring tag | Cards arm |
|---|---|---|---|
| BE-FirstDivisionA | `d4e95eeca8ca93cb4d71943d0c7a53ea` | Frozen K-J1 state and probability mechanics. | gate_zero |
| DK-1Division | `d4e95eeca8ca93cb4d71943d0c7a53ea` | Frozen K-J1 state and probability mechanics. | gate_zero |
| CN-SuperLeague | `2bfa403899080810e94f190bc40a2c83` | Frozen CN cards state and probability mechanics. | gate_zero |
| NO-Eliteserien | `d4e95eeca8ca93cb4d71943d0c7a53ea` | Frozen K-J1 state and probability mechanics. | gate_zero |
| KR-KLeague1 | `d4e95eeca8ca93cb4d71943d0c7a53ea` | Frozen K-J1 state and probability mechanics. | gate_zero |

Each league's `engine/cards/model.py` is now an identical re-export shim
(md5 `a1ce9db484d2ec38b133679db80e4cd1`) that loads
`league/shared/cards_model.py` by path relative to its own file and
re-exports `HL`, `K_PRIOR`, `K_REF`, `FB_MU_H`, `FB_MU_A`, `Decayed`,
`Team`, `State`, `nb_over`, `estimate_r`, and `Online`. In particular the
runner's dispatch probes keep their answers: `Online.__init__` takes no
argument beyond `self`, instances expose `prediction(row, arm)`, and the
module exposes `estimate_r`, so the runner takes the same branch as before
the migration. Migration was verified by a golden capture of
`predict_cards` output (full-repr floats) for all five leagues before and
after, with an empty byte diff, and gate verdict files
(`league/*/reports/`, `league/PROGRAM_STATUS.md`,
`fitted_params_virgin.json`) hash-identical before and after.

## Migration pattern for the next family

1. Prove identity first: group the active engines by docstring-stripped AST
   hash. Only a group whose members are exactly identical — same constants,
   same interface shape — is a candidate. Record each original file md5 and
   docstring tag in a manifest like the one above before touching anything.
2. Capture a golden before migrating: stub network imports, load the runner,
   parse `active.yaml` with its own reader, build pseudo-upcoming fixtures
   from committed match data, and record the relevant `predict_*` output at
   full float precision. Never run the daily run or a harness sealed-window
   evaluation to produce the golden.
3. Extract one shared module here, byte-identical apart from the docstring,
   and leave an identical thin shim at each league's engine path that
   re-exports every name the runner and harnesses probe. Path resolution
   must work from both entry points: the runner loading by file path, and a
   harness importing from inside the engine directory.
4. Re-run the golden and require an empty byte diff; verify the shared
   module's AST hash equals each original; hash-check gate verdict files
   before and after. Any diff aborts the migration.
5. Hash-pin the shared module in tests, add shim import tests, and document
   the family here in the same commit.

## Why this pattern does not auto-generalize

Identity is the whole licence, and most engine families do not have it:

- Cards itself has other active variants that must not be folded in: the
  x8 referee engines (AR-PrimeraBNacional, CO-PrimeraA) differ from each
  other and from this family, FO-PremierLeague's shrink engine takes its
  prior as an `Online(k)` constructor argument and exposes `predict(row)`
  instead of `prediction(row, arm)`, ID-SuperLeague's x5 arm blends the
  model mean with a trailing mean in the runner, and AU-ALeague is its own
  variant. The runner dispatches on exactly these interface differences;
  a shared module that papered over them would be a config adapter, which
  is a method change in disguise.
- Total shots has 13 AST variants among its 33 active leagues and four
  runner arms (A, B, C, x5), with per-league fitted-parameter files beside
  the engine (`fitted_params.json`, `fitted_params_virgin.json`). The
  engine-directory/params seam means the file alone is not the method;
  each arm and params pairing needs its own identity proof.
- Corners has 22 AST variants among its 40 active leagues (largest group
  11). Each group is a separate candidate family needing its own manifest,
  golden, and gate-file check — not one sweep.
- Dormant copies prove nothing about the active method. This cards family
  also exists in many league directories that are not active for cards;
  they were left untouched. Migrating a dormant copy is only safe once its
  league's gate status is checked, because a dormant engine may be the
  frozen record of a verdict rather than live code.

In short: migrate one proven-identical family at a time, with its own
golden, or do not migrate it.
