#!/usr/bin/python3
"""Makes the pictures of the setup guide (img/*.png): every page the user
has to open, with a numbered arrow at every place to tap or paste into.

    make_shots.py --nexus ../../../nexus        # the checkout of the nexus repository

The panel's pages come from that checkout (web-panel/static), shown in a
browser with its API answered here, so each picture shows exactly the state
its step is about and no board is needed. The picture of the Autodarts page
is taken from https://autodarts.com/downloads as it is today. All pictures
are turned to black on white for print; the arrows are drawn afterwards.

Run it again whenever the panel or the Autodarts page changes, look at the
pictures, then run make_guide.py. Needs Python with playwright and Pillow,
and Google Chrome.
"""

import argparse
import io
import json
import mimetypes
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
ASPECT = 67 / 42          # of a picture in the guide
SCALE = 2                 # device pixels per CSS pixel
COMMAND = "curl -fsSL autodarts.sh | bash -s -- --headless"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# Every page as a phone shows it: that is what nearly all users set Nexus up with.
PHONE = {"device_scale_factor": SCALE, "is_mobile": True, "has_touch": True,
         "user_agent": "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/126.0.0.0 Mobile Safari/537.36"}

# What /api/apps says about a program besides its entry in apps.json.
RUNTIME = {"auto_install": False, "app_service": False, "can_update": True, "busy": False}
PUBLIC = ("id", "name", "port", "install_note", "install_url", "install_text", "recommended")
STATES = {
    "missing": {"installed": False, "version": None, "enabled": False, "active": "inactive"},
    "stopped": {"installed": True, "version": "2.1.1", "enabled": False, "active": "inactive"},
    "running": {"installed": True, "version": "2.1.1", "enabled": True, "active": "active"},
}


def panel(browser, nexus, state):
    """The panel, logged in, with Autodarts in the given state."""
    static = {"": nexus / "web-panel/static/index.html",
              "css/panel.css": nexus / "web-panel/static/css/panel.css",
              "css/portal.css": nexus / "captive-portal/templates/css/portal.css",
              "css/montserrat-latin.woff2": nexus / "captive-portal/templates/css/montserrat-latin.woff2",
              "img/logo.svg": nexus / "captive-portal/templates/images/logo.svg",
              "img/icon.svg": nexus / "captive-portal/templates/images/icon.svg"}
    entry = json.loads((nexus / "web-panel/apps.json").read_text(encoding="utf-8"))[0]
    app = {**{k: entry.get(k) for k in PUBLIC}, **RUNTIME, **STATES[state]}
    answers = {"api/session": {"user": "tridex"},
               "api/apps": [app],
               "api/board": {"ring": True, "cameras": [{"port": f"USB {n}", "camera": True} for n in (1, 2, 3)]},
               "api/actions": []}

    def serve(route):
        path = route.request.url.split("://", 1)[1].split("/", 1)[1].split("?")[0].split("#")[0]
        if path in static:
            kind = mimetypes.guess_type(str(static[path]))[0] or "application/octet-stream"
            route.fulfill(body=static[path].read_bytes(), content_type=kind)
        elif path in answers:
            route.fulfill(body=json.dumps(answers[path]), content_type="application/json")
        elif path == "api/exec":
            out = ("Autodarts wird installiert …\nautodarts 2.1.1 installed to ~/.local/bin/autodarts\n"
                   "\x1e" + json.dumps({"exit": 0}))
            route.fulfill(body=out, content_type="text/plain; charset=utf-8")
        else:
            route.abort()

    page = browser.new_page(viewport={"width": 380, "height": 1500}, **PHONE)
    page.route("http://nexus.local/**", serve)
    page.goto("http://nexus.local/")
    page.wait_for_selector(".app", timeout=15000)
    page.wait_for_timeout(700)
    return page


def box(page, where, nth=0):
    """Where an element is on the page (not in the window): x0, y0, x1, y1."""
    locator = page.locator(where).nth(nth) if isinstance(where, str) else where
    b = locator.bounding_box()
    sx, sy = page.evaluate("[scrollX, scrollY]")
    return (b["x"] + sx, b["y"] + sy, b["x"] + b["width"] + sx, b["y"] + b["height"] + sy)


R, GAP, LENGTH = 15, 6, 39     # CSS pixels: the number's circle, its arrow to the box


def mark_geometry(target, side, along=0.5):
    """Tip and tail of the arrow and the centre of the number, for a box.
    `along`: where on the box's edge the arrow points, 0 = start, 1 = end."""
    x0, y0, x1, y1 = target
    cx, cy = x0 + (x1 - x0) * along, y0 + (y1 - y0) * along
    if side == "right":
        return (x1 + GAP, cy), (x1 + GAP + LENGTH, cy), (x1 + GAP + LENGTH + R, cy)
    if side == "left":
        return (x0 - GAP, cy), (x0 - GAP - LENGTH, cy), (x0 - GAP - LENGTH - R, cy)
    if side == "below":
        return (cx, y1 + GAP), (cx, y1 + GAP + LENGTH), (cx, y1 + GAP + LENGTH + R)
    return (cx, y0 - GAP), (cx, y0 - GAP - LENGTH), (cx, y0 - GAP - LENGTH - R)


def shot(page, name, around, marks, pad=16):
    """Screenshot of the area around the boxes `around`, widened to the
    guide's picture format, black on white, with a numbered arrow at every
    (box, side) of `marks`. The arrows are always inside the picture."""
    boxes = list(around)
    for target, side, *along in marks:
        _, _, (ax, ay) = mark_geometry(target, side, *along)
        boxes += [target, (ax - R, ay - R, ax + R, ay + R)]
    x0 = min(b[0] for b in boxes) - pad
    y0 = min(b[1] for b in boxes) - pad
    x1 = max(b[2] for b in boxes) + pad
    y1 = max(b[3] for b in boxes) + pad
    width = page.evaluate("document.documentElement.scrollWidth")
    w, h = x1 - x0, y1 - y0
    if w / h < ASPECT:                   # too narrow: widen, but stay on the page
        grow = min(h * ASPECT, width) - w
        x0, x1 = x0 - grow / 2, x1 + grow / 2
        if x0 < 0:
            x0, x1 = 0, x1 - x0
        if x1 > width:
            x0, x1 = max(0, x0 - (x1 - width)), width
    else:                                # too flat: more of the page above and below
        grow = w / ASPECT - h
        y0, y1 = max(0, y0 - grow / 2), y1 + grow / 2
    clip = {"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0}
    image = Image.open(io.BytesIO(page.screenshot(clip=clip, full_page=True)))
    image = ImageOps.invert(image.convert("L")).convert("L")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT, 17 * SCALE)
    px = lambda point: ((point[0] - x0) * SCALE, (point[1] - y0) * SCALE)     # noqa: E731
    for number, (target, side, *along) in enumerate(marks, 1):
        (bx0, by0), (bx1, by1) = px(target[:2]), px(target[2:])
        draw.rounded_rectangle((bx0 - 6, by0 - 6, bx1 + 6, by1 + 6), radius=10, outline=0, width=5)
        tip, tail, at = (px(p) for p in mark_geometry(target, side, *along))
        dx, dy = (tail[0] > tip[0]) - (tail[0] < tip[0]), (tail[1] > tip[1]) - (tail[1] < tip[1])
        head = [tip, (tip[0] + 30 * dx - 20 * dy, tip[1] + 30 * dy - 20 * dx),
                (tip[0] + 30 * dx + 20 * dy, tip[1] + 30 * dy + 20 * dx)]
        draw.line([tail, (tip[0] + 20 * dx, tip[1] + 20 * dy)], fill=0, width=10)
        draw.polygon(head, fill=0)
        r = R * SCALE
        draw.ellipse((at[0] - r, at[1] - r, at[0] + r, at[1] + r), fill=0)
        draw.text(at, str(number), font=font, fill=255, anchor="mm")
    out = HERE / "img" / f"{name}.png"
    image.save(out, optimize=True)
    print(out.name, image.size)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--nexus", type=Path, required=True, help="checkout of the nexus repository")
    args = ap.parse_args()
    nexus = args.nexus.resolve()
    (HERE / "img").mkdir(exist_ok=True)

    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")

        # 3: the panel says Autodarts is missing -> open the Autodarts page
        page = panel(browser, nexus, "missing")
        button = box(page, ".app-main a.button")
        shot(page, "open-autodarts", [box(page, "#apps .app-name"), box(page, "#apps .app-status"), button],
             [(button, "above", 0.8)])

        # 5: back in the panel -> paste the command, run it
        page.fill("#command", COMMAND)
        page.evaluate("document.activeElement.blur()")
        page.wait_for_timeout(300)
        field, run = box(page, "#command"), box(page, "#exec-form button[type=submit]")
        shot(page, "paste", [field, run], [(field, "above", 0.82), (run, "right")])

        # 6: wait until it says "Fertig"
        page.click("#exec-form button[type=submit]")
        page.wait_for_function("document.getElementById('status-text').textContent.includes('Fertig')", timeout=10000)
        page.wait_for_timeout(1200)      # the page scrolls to the result
        shot(page, "done", [box(page, "#result")], [(box(page, "#status-text"), "right")])
        page.close()

        # 7: Autodarts is installed -> start it, now and with every power-on
        page = panel(browser, nexus, "stopped")
        shot(page, "start", [box(page, "#apps .app")], [(box(page, "#apps .split > *", 1), "above")])
        page.close()

        # 8: it runs -> open it
        page = panel(browser, nexus, "running")
        shot(page, "open", [box(page, "#apps .app")], [(box(page, "#apps .split > *", 1), "above")])
        page.close()

        # 4: the Autodarts page: "Headless", then the copy button
        page = browser.new_page(viewport={"width": 380, "height": 900}, **PHONE)
        page.goto("https://autodarts.com/downloads", wait_until="networkidle", timeout=60000)
        tab = page.get_by_text("Headless", exact=True).first
        tab.scroll_into_view_if_needed()
        tab.click()
        page.wait_for_timeout(800)
        # the site's own bars that stay on the screen while scrolling would lie over the picture
        page.evaluate("""() => { for (const e of document.querySelectorAll('body *')) {
            const p = getComputedStyle(e).position; if (p === 'fixed' || p === 'sticky') e.style.display = 'none'; } }""")
        command = page.get_by_text("--headless", exact=False).first
        shown = " ".join(command.inner_text().split()).lstrip("$ ")
        if shown != COMMAND:
            print(f"NOTE: the Autodarts page now shows {shown!r}; this script and the guide say {COMMAND!r}")
        # the copy button: the button next to the command, in the same box
        copy = command.locator("xpath=ancestor::*[.//button][1]//button").last
        shot(page, "copy", [box(page, page.get_by_text("Terminal Install", exact=False).first), box(page, command)],
             [(box(page, tab), "above"), (box(page, copy), "below")], pad=20)
        browser.close()


if __name__ == "__main__":
    main()
