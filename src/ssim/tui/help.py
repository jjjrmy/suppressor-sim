"""Every key of the screen it was opened from, and who and what this is built on, as README.md and THIRD_PARTY.md say it"""

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.screen import Screen
from textual.widgets import Footer, Static

from ssim.tui.frame import Heading, Stripe, titled

REPO = "https://github.com/jjjrmy/suppressor-sim"
SPONSORS = (("Sponsored by", "GunCAD Bench", "https://guncadbench.com/"), ("in conjunction with", "INFLK", "https://infolink.tech/inflk"), ("Compute partner", "Rend", "https://rend.ai/"))
# GitHub account and what they did
PEOPLE = (("jjjrmy", "Made suppressor-sim"), ("jackedtechbro", "The Apple GPU build and the automatic tests"), ("mtullos86-coder", "The .22 LR load"))
# Name, whose it is, what for, and where to find it
BUILT_ON = (
    ("Bad Idea Labs physics-core", "by Cameron Sutcliff", "The instant estimate is adapted from its chamber model.", "https://www.cameronsutcliff.com/"),
    ("AMReX", "", "The grid, refinement and GPU framework the 3D solver is built on.", "https://github.com/AMReX-Codes/amrex"),
    ("IBHVG2", "from the US Army's research laboratories", "The barrel model follows its published method.", ""),
    ("Turbulence Modeling Resource", "from NASA", "The jet measurements the solver is tested against.", "https://tmbwg.github.io/turbmodels/"),
    ("Cartridge, powder and velocity data", "", "SAAMI, Shooters World, PIBS, Gordon's Reloading Tool, JBM Ballistics and Ballistics by the Inch.", ""),
)
SOFTWARE = (
    ("AdaptiveCpp", "", "Compiles the solver for Apple GPUs.", "https://github.com/AdaptiveCpp/AdaptiveCpp"),
    ("NVIDIA's CUDA libraries", "", "Used on NVIDIA GPUs, under NVIDIA's own terms.", ""),
    ("Python packages", "", "They keep their own licences, and are listed in pyproject.toml. Textual draws these screens.", ""),
)


def link(text: str, url: str) -> Content:
    return Content.from_markup(f"[@click=app.visit('{url}')]$text[/]", text=text)


def entry(name: str, whose: str, what: str, url: str) -> Content:
    lines = [Content.assemble((name, "bold"), (f" {whose}", "$foreground-muted") if whose else ""), Content(what)]
    return Content("\n").join([*lines, *([link(url.removeprefix("https://").rstrip("/"), url)] if url else [])])


def keys_of(screen: Screen) -> Content:
    """One line for everything that can be done there, with all its keys. Those Textual gives every list go without saying."""
    found: dict[str, list[str]] = {}
    named: dict[str, str | None] = {}
    for one in screen.active_bindings.values():
        does = one.binding.description
        if does and one.enabled and any(does == ours.description for kind in type(one.node).__mro__ if kind.__module__.startswith("ssim.") for ours in vars(kind).get("BINDINGS", ())):
            # A name of its own, such as "1 2", stands for all of them.
            if does not in found or not (named.get(does) or one.binding.key_display):
                found.setdefault(does, []).append(screen.app.get_key_display(one.binding))
                named[does] = one.binding.key_display
    wide = max((len(" ".join(keys)) for keys in found.values()), default=0) + 3
    return Content("\n").join([Content.assemble((f"{' '.join(keys):<{wide}}", "bold $accent"), does) for does, keys in found.items()])


class Help(Screen):
    BINDINGS = [Binding("escape,question_mark", "app.pop_screen", "Back", key_display="esc"), Binding("g", f"app.visit('{REPO}')", "Open on GitHub")]
    AUTO_FOCUS = "#help"
    CSS = """
    Help #help { height: 1fr; margin: 0 1; padding: 0 1; }
    Help #columns { height: auto; }
    Help #columns > Vertical { height: auto; width: 1fr; }
    Help .panel { height: auto; padding: 1 2; margin-bottom: 1; }
    Help.-wide #right { margin-left: 2; }
    Help.-narrow #columns { layout: vertical; }
    Help.-narrow .panel, Help.-low .panel { padding: 0 1; }
    """

    def __init__(self, keys: Content) -> None:
        super().__init__()
        self.keys = keys

    def compose(self) -> ComposeResult:
        gap = Content("\n\n")
        yield Stripe()
        yield Heading("Help")
        with VerticalScroll(id="help"):
            with Horizontal(id="columns"):
                with Vertical():
                    yield titled(Static(self.keys), "Keys")
                    yield titled(Static(gap.join([entry(*one) for one in BUILT_ON])), "Built on")
                    yield titled(Static(gap.join([entry(*one) for one in SOFTWARE])), "Software it uses")
                with Vertical(id="right"):
                    yield titled(Static(Content("\n").join([Content.assemble((f"{how:<21}", "$foreground-muted"), (f"{name:<14}", "bold"), link(url.removeprefix("https://").rstrip("/"), url)) for how, name, url in SPONSORS])), "Sponsors")
                    yield titled(Static(Content("\n").join([Content("\n").join([link(f"@{who}", f"https://github.com/{who}"), Content(what).stylize("$foreground-muted")]) for who, what in PEOPLE])), "Contributors")
                    yield titled(Static(gap.join([
                        Content("Copyright 2026 The suppressor-sim authors.\nGNU AGPL 3.0 or later (AGPL-3.0-or-later)."),
                        Content("It comes with no warranty. Don't use its results to decide whether something is safe to build or fire."),
                        Content("None of these projects endorses this one."), link(REPO.removeprefix("https://"), REPO)])), "Licence")
        yield Footer()
