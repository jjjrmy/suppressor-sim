# The simulator's installer

Runs suppressor simulations in **your own [Modal](https://modal.com) account**. Your designs, results and bill stay there.

Install [uv](https://docs.astral.sh/uv/) and run:

```sh
uvx --from https://github.com/jjjrmy/suppressor-sim/releases/download/v1.16.0/gcbench_simulate-1.16.0-py3-none-any.whl gcbench-simulate install
```

It signs you in to Modal, installs the solver and prints a link. The link opens [GunCAD Bench](https://guncadbench.com/simulate), whose Mac app can also set all this up for you. Any other app can use the same link, and so can [your own](../README.md#build-your-own-ui). Keep it private, because anyone with it can start runs you pay for.

Put the same `uvx --from …` in front of the commands below. To update, use the address of the newest [release](https://github.com/jjjrmy/suppressor-sim/releases).

- **Update:** `gcbench-simulate update`
- **Disconnect every device:** `gcbench-simulate reset-key` changes the key and prints a new link. Do this if the link got out. Runs you shared stay shared.
- **Remove:** `gcbench-simulate remove` keeps your runs and files. Add `--files` to delete them too.

Modal needs a payment method before it lets an account use GPUs. Each run has a time limit, and an app can set a lower limit in dollars. A run that hasn't started after about 20 minutes is stopped by itself. If its machine keeps failing to start, the whole simulator is switched off once no other run is going, to stop the bill. Your results are safe. To turn it on again, press Repair in GunCAD Bench (in the browser it is called Connect again), or run the install command. As a hard cap on your bill, set a monthly budget for your workspace at [modal.com/settings/usage](https://modal.com/settings/usage).
