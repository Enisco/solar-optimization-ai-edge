"""Figure F6: a screenshot of the decision-support page (brief, sections 6.8 and 10).

It starts the Streamlit app (src/dss_app.py) in the background, opens it in a headless
browser (Playwright, using an installed Microsoft Edge, or Playwright's own Chromium if
Edge is missing), waits until the plan is drawn, and saves a screenshot of the whole page
to results/report_pack/figures/F6_dss_view.png. The page opens at config.DSS's default
scenario and hour. The screenshot is a real browser rendering of the running app.

Run: python -m src.dss_screenshot      (about 10-20 s)
If neither browser is installed: playwright install chromium
"""

import socket
import subprocess
import sys
import time

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from src import config

SHOT = config.DSS["screenshot"]
APP = config.ROOT / "src" / "dss_app.py"


def start_app(port):
    """Start the Streamlit server headless on `port`; returns the process."""
    cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(APP),
        "--server.headless=true",
        f"--server.port={port}",
        "--browser.gatherUsageStats=false",
        "--theme.base=light",
        "--client.toolbarMode=viewer",  # no "Deploy" button in the picture
    ]
    return subprocess.Popen(
        cmd, cwd=config.ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )


def wait_for_port(port, timeout_s):
    """Wait until something listens on localhost:port."""
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.5)
    raise TimeoutError(f"the app did not start on port {port}")


def launch_browser(p):
    """Headless Edge if installed, else Playwright's bundled Chromium. Returns (browser,
    name) so that the methods log can say which one made the picture."""
    try:
        return p.chromium.launch(channel=SHOT["browser_channel"]), SHOT["browser_channel"]
    except PlaywrightError:
        return p.chromium.launch(), "playwright chromium"


def screenshot(url, path):
    """Open `url`, wait for the plan (chart drawn, no script running) and save the page
    down to the end of its content. Returns the name of the browser used."""
    timeout_ms = 1000 * SHOT["timeout_s"]
    with sync_playwright() as p:
        browser, name = launch_browser(p)
        page = browser.new_page(
            # Streamlit scrolls inside its own panel, so the window is made tall enough
            # for the whole page and the picture is cut at the end of the content.
            viewport={"width": SHOT["page_width_px"], "height": SHOT["page_height_px"]},
            device_scale_factor=SHOT["scale"],
        )
        page.goto(url, timeout=timeout_ms)
        page.get_by_text("Expected cost, next 24 h").wait_for(timeout=timeout_ms)
        page.locator("[data-testid='stImage'] img, [data-testid='stPyplot'] img").first.wait_for(
            timeout=timeout_ms
        )
        page.wait_for_selector("[data-testid='stStatusWidget']", state="detached")
        page.wait_for_timeout(1000)  # let the last images finish painting
        content = page.locator("[data-testid='stMainBlockContainer']").bounding_box()
        height = content["y"] + content["height"]
        page.screenshot(
            path=str(path), clip={"x": 0, "y": 0, "width": SHOT["page_width_px"], "height": height}
        )
        browser.close()
    return name


def main():
    port = SHOT["port"]
    path = config.REPORT_DIR / "figures" / SHOT["file"]
    path.parent.mkdir(parents=True, exist_ok=True)
    app = start_app(port)
    try:
        wait_for_port(port, SHOT["timeout_s"])
        browser = screenshot(f"http://localhost:{port}", path)
    finally:
        app.terminate()
        app.wait()
    print(f"saved {path} (browser: {browser})")


if __name__ == "__main__":
    main()
