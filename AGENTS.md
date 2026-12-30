# AGENTS.md

## Code taste

Before you finish, ask:

- What can I delete until nothing cannot be deleted?
- Would a newcomer read this without help?
- Did I solve the real problem?
- Did I followed YAGNI (You ain't gonna need it)?
- Does it match its neighbours?

Trust your discomfort. If something feels ugly, find out why and fix it. Check what means not ugly:

* **Is simple.** Remove parts until nothing more can go. As few concepts and branches as possible.
* **Solves the right problem.** Check the problem first. A neat answer to the wrong question is waste.
* **Looks easy.** Hard work hides behind a clear result. Keep refining until it 
* **Is timeless.** Prefer designs that will still make sense in ten years over fashion.
* **Uses symmetry.** Make similar things look and behave alike. Break the pattern only for a reason.
* **Fits its parts to the whole.** Follow how the system already works. Do not fight it.
* **Is suggestive.** A good core makes the next feature obvious. Prefer general tools over special cases.
* **Is strong, not fussy.** Skip needless ornament, config, comment and abstration.
* **Is redesigned.** Expect the first draft/implementation to be wrong. Rewrite it when you see better.
* **Can borrow.** Copy good designs, then adopt. Imitation teaches taste.
* **May be odd.** A bold or unusual choice is fine when it is simpler or truer.
* **Keep stable, strong, and speedy.** API stability, rock solid testing and verification, and high performance are features.
* **Polishing.** Good code does not yield once at a time. They come after iterations until no extra can be simplified or trimmed.

These preferences do not authorize sending messages, publishing, or pushing
changes. Routine local implementation, testing, and documentation are authorized
by the task and do not require repeated confirmation.

## Workflow

* `make check` must pass before push: pytest, ruff, pyright.
* Published numbers come only from CI (`arena.yml`). Do not commit
  `results/`, and do not publish a local run.
* The arena is about other people's checkers, and the numbers must be
  fair to each of them. Every checker runs with the same settings, against the
  same inputs. No checker is an oracle. The ranking uses disagreement with TLC
  as provisional evidence. A finding settles a dispute, and a settled finding
  where TLC is wrong removes the count from the checker. A change to how an
  outcome is classified, or how a metric is computed, changes
  `docs/methodology.md` in the same commit.
* Outcomes are defined once, in `outcome.py`, and both correctness tracks
  use them. A new track maps its verdicts to them; it does not add its own.
* Conformance agreement shares, `per_1k` rates, and segmented bars use
  `compared` modules as the denominator (including every checker's own crashes,
  timeouts, out-of-memory failures, and unsupported inputs). Excluded modules
  (where TLC could not check or only one side ran) are shown in the `Total` and
  `Excluded` table columns only, never inside another checker's bar or share.
* A checker's revision and build belong to FuzzTLA. Move them there, then move
  the `fuzztla` submodule here.
  The exception, which the maintainer allowed on 2026-12-28: a checker whose
  table in `checkers.toml` has a `url` comes as a release archive, pinned there
  by digest and commit. These are the checkers FuzzTLA does not pin, from
  tlaplus-mc-standalone, and Manyan and sTLA+, from their own releases.
* Say what a number does not show on the page that shows it, such as the
  noise of hosted runners or a dispute not yet being a defect.
* Pages show the analysis; the design principles behind it, such as no
  oracle and no ratios, belong in `docs/methodology.md` only.
* Say "every checker", not "every checker, TLC included": TLC is one of them.
