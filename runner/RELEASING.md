# Releasing

A release is two files on GitHub: a small **installer** (a Python wheel) and the **compiled solver**. The installer holds the solver's address and hash, and Modal fetches the solver itself. GunCAD Bench offers the newest installer from `latest.json`, a signed list on GitHub's latest release. Its users press Update themselves.

**Publishing and anything on Modal need the maintainer's go-ahead.** Modal bills them, and a release can't be quietly taken back.

## Which numbers change

| Number | Where | Goes up when |
|---|---|---|
| Installer version | `VERSION` in `runner/pack.py` | Every release |
| Solver version | `SOLVER_VERSION` in `src/ssim/__init__.py` | The same setup can give different figures |
| Contract | `VERSION` in `src/ssim/contract.py` | Something Bench relies on changes meaning or goes away. Bench then needs an app update too, so avoid it |

After changing the last two, or `data/`, run `uv run ssim contract`.

## Steps

1. **Raise `VERSION`,** and change the version in the install command in `README.md` and `runner/README.md`. Commit and push to `main`. The wheel copies files from your checkout, so it must be clean and match `main`.
2. **Build the solver:** `uv run modal run runner/compiled.py`. It lands in `runner/build/<commit>`, named after the last commit that changed `solver/src` or `solver/CMakeLists.txt`. Skip this if that folder already exists.
3. **Test the solver on an H100** if `ssim_solver` differs from the last release's (compare with `shasum -a 256`). The same file doesn't need testing again. All tests have to pass:

   ```sh
   uv run python -c "
   from ssim.cloud import app
   print(app.launch('solver_tests', 'h100', 0.5, [], True, 'release-tests').get()['tail'])"
   ```

4. **Pack both files,** with the address the solver is going to have:

   ```sh
   uv run python runner/pack.py runner/build/<commit> https://github.com/jjjrmy/suppressor-sim/releases/download/v<version>/gcbench-simulate-solver-<commit>.tar.gz
   ```

5. **Publish** both files from `runner/dist` with `gh release create v<version> --latest=false --target <pushed commit>`. GitHub's latest release must always have a signed list, so a new release only becomes the latest once it has one. The tag must hold the source the files were made from, because the AGPL requires it. Put both SHA-256 hashes in the notes. Under the files, the notes always say how to use a Mac's own GPU:

   > **On an Apple silicon Mac,** the solver can also run on the Mac's own GPU through Metal. This is experimental: most of the solver's tests have passed on it, but no whole can has been run to the end on it. It is much slower than a rented GPU and is built from source, so there is no download for it. [The guide](https://github.com/jjjrmy/suppressor-sim/blob/v<version>/README.md#d-your-own-mac-experimental) has the steps.
6. **Check it without a login:** download both files, compare the hashes, and run the installer with `--help`.
7. **Offer it to Bench's users.** The maintainer's signing step checks the published wheel and the contract, adds the signed `latest.json`, and only then makes the release GitHub's latest. Approval to publish covers this too, unless the contract is newer than Bench supports: Bench needs an update first then. Never mark a release as latest by hand, and never upload an unsigned or edited `latest.json`.

**Never replace a file in a published release.** Its hash is pinned in the installer and in Bench. Make a new version instead. `latest.json` is the only file added after publishing.

**Keep saved runs working.** A new solver commit with the same `SOLVER_VERSION` goes on using people's saved bare runs. Raise `SOLVER_VERSION` only when figures change, and say in the notes that bare runs have to be done again.

A stopped run never goes on with another solver, so an update that changes the solver's commit cancels it. Say so in the notes.
