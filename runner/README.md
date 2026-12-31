# The simulator's installer

Runs suppressor simulations in **your own [Modal](https://modal.com) account**. Your designs, results and bill stay there.

Install [uv](https://docs.astral.sh/uv/) and run:

```sh
uvx --from https://github.com/jjjrmy/suppressor-sim/releases/download/v1.14.0/gcbench_simulate-1.14.0-py3-none-any.whl gcbench-simulate install
```

It signs you in to Modal, installs the solver and prints a link. The link opens [GunCAD Bench](https://guncadbench.com/simulate), whose Mac app can also set all this up for you. Any other app can use the same link, and so can [your own](../README.md#build-your-own-ui). Keep it private, because anyone with it can start runs you pay for.

Put the same `uvx --from …` in front of the commands below. To update, use the address of the newest [release](https://github.com/jjjrmy/suppressor-sim/releases).

- **Update:** `gcbench-simulate update`
- **Disconnect every device:** `gcbench-simulate reset-key` changes the key and prints a new link. Do this if the link got out. Runs you shared stay shared.
- **Remove:** `gcbench-simulate remove` keeps your runs and files. Add `--files` to delete them too.

Modal needs a payment method before it lets an account use GPUs. Each run has a time limit, and an app can set a lower limit in dollars.
