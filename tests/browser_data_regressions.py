"""Run with uv run python tests/browser_data_regressions.py (Chrome or Playwright Chromium required)."""

import json
import os
import sys
import threading
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

from lemmata_cli.view_server import create_view_server
from lemmata_core import ParameterSplit, RunCard, ToleranceCheck
from lemmata_runs import LemmataRunStore
from playwright.sync_api import sync_playwright

CHROME = os.environ.get("LEMMATA_CHROME_BIN")
mac_chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
if not CHROME and mac_chrome.is_file():
    CHROME = str(mac_chrome)
# None selects Playwright's installed Chromium; launch errors fail this check.



def emit(case, **record):
    print(json.dumps({"case": case, **record}), flush=True)


@contextmanager
def serve(workspace: Path):
    with create_view_server(workspace, port=0) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            worker.join()


def rpc(base: str, method: str, **params):
    request = Request(
        f"{base}/api/rpc/{method}",
        data=json.dumps(params).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=15) as response:
        return json.load(response)["result"]


def populate(workspace: Path) -> None:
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
                primary_observable="signal",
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


checks = []


def check(name, condition, observed):
    checks.append(condition)
    emit(name, passed=condition, observed=observed)


with TemporaryDirectory(prefix="lemmata-data-ui-") as tmp:
    ws = Path(tmp)
    assert ws.name.startswith("lemmata-data-ui-")
    populate(ws)
    with serve(ws) as base:
        groups = {s["title"]: s for s in rpc(base, "studies.list")["studies"]}
        sid = groups["Sparse spectroscopy"]["study_id"]
        rpc(
            base,
            "studies.save_view",
            view={
                "id": "duplicates",
                "study_match": sid,
                "title": "Duplicates",
                "kind": "heatmap",
                "x": "bias",
                "y": ["gain"],
                "z": "signal",
                "slice_fixed": {"method": "diag", "num.cutoff": 32},
            },
        )
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROME, headless=True)
            page = browser.new_page(viewport={"width": 1500, "height": 1000})
            page.set_default_timeout(5000)
            page.goto(base, wait_until="domcontentloaded")
            page.get_by_role("tab", name="Compute Matrix").click()
            page.locator(f'[data-study-id="{sid}"]').click()
            page.get_by_role("tab", name="2D Heatmap").click()
            hm = page.locator(".wb-heatmap-pane")
            page.get_by_label("Heatmap X axis").select_option("bias")
            page.get_by_label("Heatmap Y axis").select_option("gain")
            pins = hm.get_by_role("group", name="Pinned extra dimensions").locator("select")
            method, cutoff = pins.nth(0), pins.nth(1)
            method.select_option("s:diag")
            cutoff.select_option("n:32")
            cells = hm.locator("[data-heatmap-cell]")
            page.wait_for_timeout(100)
            check(
                "duplicate built-in mean", "12" in cells.first.inner_text(), cells.all_inner_texts()
            )
            method.select_option("s:perturb")
            page.wait_for_timeout(100)
            check(
                "nonempty pinned control",
                cells.count() == 1 and "80" in cells.first.inner_text(),
                cells.all_inner_texts(),
            )
            cutoff.select_option("n:64")
            page.wait_for_timeout(100)
            check("empty heatmap", cells.count() == 0, cells.all_inner_texts())
            page.get_by_role("tab", name="Slicer / Stepper").click()
            stepper = page.locator(".wb-stepper-pane")
            stepper.get_by_role("button", name="Bias", exact=True).click()
            pins = stepper.get_by_role("group", name="Pinned extra dimensions").locator("select")
            for i, val in enumerate(["n:1", "s:perturb", "n:64"]):
                pins.nth(i).select_option(val)
            page.wait_for_timeout(100)
            check(
                "empty stepper",
                stepper.locator(".wb-obs-chip-val").count() == 0
                and "0 runs" in stepper.inner_text(),
                stepper.inner_text(),
            )
            page.get_by_role("tab", name="Custom Views").click()
            saved = page.locator(".wb-custom-views-list [data-heatmap-cell]")
            page.wait_for_timeout(100)
            check(
                "saved mean and overlap",
                saved.count() == 1
                and "12" in saved.first.inner_text()
                and "2 overlapping" in (saved.first.get_attribute("title") or ""),
                saved.all_inner_texts(),
            )

            title = saved.first.get_attribute("title") or ""
            check(
                "aggregate retains IDs",
                "s1" in title
                and "s2" in title
                and "clickable" not in (saved.first.get_attribute("class") or ""),
                title,
            )
            unchecked_id = groups["Unchecked"]["study_id"]
            page.locator(f'[data-study-id="{unchecked_id}"]').click()
            page.wait_for_timeout(100)
            check(
                "unchecked is not converged",
                page.get_by_text("0/1 converged", exact=False).count() > 0,
                page.locator(f'[data-study-id="{unchecked_id}"]').inner_text(),
            )
            aid = groups["Solver A"]["study_id"]
            page.locator(f'[data-study-id="{aid}"]').click()
            page.get_by_role("tab", name="Compare & Diff").click()
            page.get_by_role("button", name="Controlled Compare").click()
            page.get_by_role("button", name="Study vs. Study").click()
            page.get_by_label("Study to compare against").select_option(label="Solver B")
            page.wait_for_timeout(200)
            ambiguous = page.get_by_role("status").filter(has_text="Ambiguous coordinate")
            text = ambiguous.all_inner_texts()
            check(
                "ambiguous comparison visible",
                bool(text) and all(rid in text[0] for rid in ["a1", "a2", "b1", "b2"]),
                text,
            )
            emit("browser", version=browser.version)
            browser.close()
emit("summary", failed=checks.count(False), total=len(checks))
sys.exit(0 if all(checks) else 1)
