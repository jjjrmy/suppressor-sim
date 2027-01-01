# Contributing

Thanks for helping. Bug reports, checks against measurements, and corrections to the physics are as welcome as code.

## Reporting a problem

Open an issue and pick the form that fits:

- **Bug:** something crashes, refuses a good file or gives an obviously broken result.
- **Physics or accuracy:** a method, constant or claim looks wrong, or you have measurements that disagree.
- **Idea:** something it should do.

Good reports have the exact command, the solver version (`solver_version` in a `.gcsim` file's manifest, or the commit) and the full error text.

**Don't attach a can design you wouldn't want public.** `.gcsim` files contain the can's STL too. If the problem also shows on a made-up can from `uv run ssim geometry plain --out runs/plain`, use that. Remove keys and tokens from logs.

## Setting up

You need [uv](https://docs.astral.sh/uv/), and Node.js 22 or newer for the instant estimate.

```sh
uv sync
uv run pytest
cd rom && npm ci && npm test
```

The Python tests take a few minutes. They need no GPU, no Modal account and no real can.

Every pull request runs these on GitHub's runners, builds the CPU solver on Linux, macOS and Windows, and compiles the Metal build and the NVIDIA build for Windows ([ci.yml](.github/workflows/ci.yml)).

Building the solver is described in [solver/README.md](solver/README.md). Full 3D runs and the solver's own tests are meant for a rented GPU ([docs/modal.md](docs/modal.md)) and cost money. You don't need to pay for them to contribute: say in the pull request what you couldn't run, and a maintainer will.

## Making a change

1. For anything large, or anything that changes results, open an issue first.
2. Keep each pull request to one change.
3. Add or update a test when behaviour changes.
4. Update the page in `docs/` that describes what you changed.

**If results can change,** also:

- raise `SOLVER_VERSION` in `src/ssim/__init__.py`
- name the published source for the method or constant
- say which checks in [solver/VALIDATION.md](solver/VALIDATION.md) you ran and what they gave, including the ones that got worse
- don't tune a constant to match one can

**Data files** in `data/` need a source for every number. Mark a guess as an estimate.

**Code from elsewhere** needs a licence that allows it, and an entry in [THIRD_PARTY.md](THIRD_PARTY.md). It has to be compatible with the AGPL.

## Licence of your work

You keep the copyright. By opening a pull request you agree that your work is under this repo's licence, [AGPL 3.0 or later](LICENSE) with its [CUDA permission](LICENSE-EXCEPTION.md). Whatever ends up in `contract/`, including data generated into it, is also under the [MIT licence](contract/LICENSE). Only send work you have the right to share.

There is no separate agreement to sign. GunCAD Bench gets no special rights to your code: it runs the solver as a separate program.

## What never goes in

- Real can designs: STL, STEP, CAD files or `.gcsim` results. Tests use the made-up cans in `src/ssim/geometry/plain.py`.
- Keys, tokens and personal details.
- Run output. `runs/` is ignored for that reason.

## Style

- Match the code around you. Comments say why, in one line.
- Units are in field names: `_mm`, `_Pa`, `_m_per_s`.
- Plain words in docs and messages. Never present a simulated figure as a measured one.
- Commit messages are lowercase with a type, such as `fix: close a hole at the mount`. Pull request titles are in Title Case.

Working with a coding agent? [AGENTS.md](AGENTS.md) has the short version of these rules. You are responsible for what it writes.
