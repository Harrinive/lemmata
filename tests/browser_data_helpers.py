import json
import os
import threading
from contextlib import contextmanager
from pathlib import Path
from tempfile import gettempdir
from urllib.request import Request, urlopen

import lemmata_cli.view_server as view_server
from lemmata_core import ParameterSplit, RunCard, ToleranceCheck
from lemmata_runs import LemmataRunStore

CHROME = os.environ.get("LEMMATA_CHROME_BIN")
mac_chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
if not CHROME and mac_chrome.is_file():
    CHROME = str(mac_chrome)


def emit(case, **record):
    print(json.dumps({"case": case, **record}), flush=True)


def open_studies_flyout(page, timeout: int = 10000) -> None:
    panel = page.locator('[data-testid="studies-sidebar"]')
    if panel.count() == 0:
        btn = page.locator('[data-testid="toggle-studies-sidebar-btn"]')
        btn.wait_for(timeout=timeout)
        btn.click()
        panel.wait_for(timeout=timeout)
        page.wait_for_timeout(180)


def close_studies_flyout(page, timeout: int = 4000) -> None:
    panel = page.locator('[data-testid="studies-sidebar"]')
    if panel.count() > 0:
        page.locator('[data-testid="toggle-studies-sidebar-btn"]').click()
        panel.wait_for(state="detached", timeout=timeout)


def select_study(page, study_id: str, timeout: int = 10000) -> None:
    open_studies_flyout(page, timeout=timeout)
    card = page.locator(f'[data-study-id="{study_id}"]')
    card.wait_for(timeout=timeout)
    card.click()
    page.locator(f'[data-study-id="{study_id}"][aria-pressed="true"]').wait_for(timeout=timeout)
    assert page.locator('[data-testid="studies-sidebar"]').count() == 1


def open_datasets_flyout(page, timeout: int = 10000) -> None:
    panel = page.locator('[data-testid="datasets-sidebar"]')
    if panel.count() == 0:
        btn = page.locator('[data-testid="toggle-datasets-sidebar-btn"]')
        btn.wait_for(timeout=timeout)
        btn.click()
        panel.wait_for(timeout=timeout)
        page.wait_for_timeout(180)


def close_datasets_flyout(page, timeout: int = 4000) -> None:
    panel = page.locator('[data-testid="datasets-sidebar"]')
    if panel.count() > 0:
        page.keyboard.press("Escape")
        panel.wait_for(state="detached", timeout=timeout)


def assert_worktree_source() -> None:
    root = Path(__file__).resolve().parent.parent
    module = Path(view_server.__file__).resolve()
    bundle = Path(view_server.BUNDLE_PATH).resolve()
    assert module.is_relative_to(root), module
    assert bundle.is_relative_to(root), bundle
    assert bundle.is_file(), bundle
    emit("source", module=str(module), bundle=str(bundle))


@contextmanager
def serve(workspace: Path):
    assert workspace.resolve().is_relative_to(Path(gettempdir()).resolve()), workspace
    prev_acpira_home = os.environ.get("ACPIRA_HOME")
    os.environ["ACPIRA_HOME"] = str(workspace / ".acpira-isolated")
    try:
        with view_server.create_view_server(workspace, port=0) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                yield f"http://127.0.0.1:{server.server_port}"
            finally:
                server.shutdown()
                worker.join()
    finally:
        if prev_acpira_home is None:
            os.environ.pop("ACPIRA_HOME", None)
        else:
            os.environ["ACPIRA_HOME"] = prev_acpira_home


def rpc(base: str, method: str, **params):
    request = Request(
        f"{base}/api/rpc/{method}",
        data=json.dumps(params).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=15) as response:
        return json.load(response)["result"]


def populate(workspace: Path) -> None:
    assert workspace.resolve().is_relative_to(Path(gettempdir()).resolve()), workspace
    store = LemmataRunStore(workspace)

    def log(study, run, physical, numerical, value, *, checked=True, data_files=()):
        checks = [ToleranceCheck(name="tail", value=0.01, tolerance=0.02, status="pass")]
        store.log_run(
            RunCard(
                run_id=run,
                name=run,
                parameters=ParameterSplit(physical=physical, numerical=numerical),
                tags=[f"study:{study}"],
                observables={"signal": value},
                observable_labels={"signal": "Signal"},
                health_checks=checks if checked else [],
                overall_health="pass" if checked else "unverified",
                data_files=list(data_files),
            )
        )

    for run, bias, gain, method, cutoff, value in (
        ("s1", 0, 1, "diag", 32, 10),
        ("s2", 0, 1, "diag", 32, 14),
        ("s3", 1, 1, "diag", 64, 40),
        ("s4", 0, 2, "perturb", 32, 80),
    ):
        log(
            "Sparse spectroscopy",
            run,
            {"bias": bias, "gain": gain, "method": method},
            {"cutoff": cutoff},
            value,
            data_files=[],
        )
    log("Unchecked", "unchecked", {"bias": 0}, {}, 7, checked=False)
    for study, points in (
        ("Solver A", [("a1", 0, 64, 100), ("a2", 0, 32, 10), ("a3", 1, 64, 3)]),
        ("Solver B", [("b1", 0, 64, 100), ("b2", 0, 32, 20), ("b3", 2, 64, 8)]),
    ):
        for run, bias, cutoff, value in points:
            log(study, run, {"bias": bias}, {"cutoff": cutoff}, value)
