#!/usr/bin/python3
"""Builds the Nexus setup guide: A4 landscape, black and white, German on
page 1 and English on page 2, for double-sided printing.

    make_guide.py -o guide.pdf                       blank: a field for the password,
                                                     a frame for the QR code sticker
    make_guide.py -o guide.pdf --password K7M3P-X9WQ4
                                                     for one board: password printed,
                                                     QR code that opens the panel and
                                                     logs in
    make_guide.py --csv boards.csv --outdir guides/  one PDF per board from the
                                                     installer station's boards.csv
                                                     (/var/lib/nexus-installer/)

Needs Python with playwright and qrcode, and Google Chrome or Chromium
(--chrome /path/to/chrome if it is not found). The pictures of the pages
(img/) are made by make_shots.py.

The password is the one the eMMC installer gave the board. The QR code holds
http://<host>/#k=<password>; the panel logs in with it and removes it from
the address.
"""

import argparse
import base64
import csv
import html
import io
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def qr_data_uri(text, border=2):
    import qrcode
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=12, border=border)
    qr.add_data(text)
    qr.make(fit=True)
    buf = io.BytesIO()
    qr.make_image(fill_color="black", back_color="white").save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


T = {
    "de": {
        "title": "Einrichtung", "tag": "Schritt für Schritt, alles am Handy",
        "steps": [
            ("WLAN-QR-Code öffnen",
             "Am Handy die <b>Einstellungen</b> öffnen {1}, auf <b>WLAN</b> und dann auf dein Netz tippen {2}. "
             "<b>Teilen</b> oder <b>QR-Code</b> wählen {3}: Das Handy zeigt den QR-Code deines WLANs.",
             "iPhone: App „Passwörter“ › WLAN › dein Netz › QR-Code anzeigen. "
             "Das Handy muss selbst in diesem WLAN sein."),
            ("Vor eine Kamera halten",
             "Nexus einschalten, warten bis der Lichtring <b>langsam blinkt</b>. Den QR-Code auf dem Handy "
             "eine Handbreit <b>vor eine Kamera halten</b>. Der Ring blitzt dreimal und "
             "leuchtet dann dauerhaft: verbunden."),
            ("Diesen Code scannen",
             "Mit der Kamera-App des Handys scannen und den Link antippen. Die Nexus-Seite öffnet sich, "
             "du bist sofort angemeldet. Das Handy bleibt im selben WLAN wie Nexus."),
            ("Autodarts-Seite öffnen",
             "Auf der Nexus-Seite <b>Autodarts-Seite öffnen</b> antippen {1}. Autodarts darf nicht "
             "vorinstalliert sein, deshalb installierst du es einmal selbst."),
            ("Befehl kopieren",
             "Auf der Autodarts-Seite ganz nach unten wischen bis <b>Terminal Install</b>. "
             "<b>Headless</b> antippen {1}, dann das Kopier-Symbol {2}."),
            ("Einfügen und ausführen",
             "Zurück zur Nexus-Seite wechseln. Das Feld antippen und halten, <b>Einfügen</b> wählen {1}. "
             "Dann <b>Ausführen</b> antippen {2}."),
            ("Auf „Fertig“ warten",
             "Die Installation dauert ein paar Minuten. Die Seite offen lassen, bis <b>Fertig</b> "
             "erscheint {1}."),
            ("Autodarts starten",
             "Auf der Nexus-Seite nach oben wischen. <b>Immer automatisch starten</b> antippen {1}: "
             "Autodarts läuft jetzt und startet künftig bei jedem Einschalten."),
            ("Öffnen und anmelden",
             "<b>Öffnen</b> antippen {1} und mit deinem Autodarts-Konto anmelden. Das war alles!"),
        ],
        "login": ("Ohne Code:", "Benutzer:", "Passwort:"),
        "draw": ("WLAN", "Dein Handy", "Kamera im Lichtring", "Kamera"),
        "open": ("Einstellungen", "Dein WLAN", "QR-Code", "Teilen"),
        "qr_missing": "QR-Code-Aufkleber",
        "ring_title": "Lichtring, Status-LED",
        "ring": [("aus", "startet oder verbindet sich"),
                 ("blinkt langsam", "wartet auf die Einrichtung (Schritt 1 und 2)"),
                 ("blitzt dreimal", "WLAN-QR-Code gelesen, oder Reset ausgelöst"),
                 ("leuchtet dauerhaft", "verbunden (Ring im Panel abschaltbar)")],
        "hot_title": "Ohne WLAN-QR-Code",
        "hot": "Am Handy das WLAN <b>Nexus-…</b> wählen (ohne Passwort). Die Einrichtungsseite öffnet sich von selbst, "
               "sonst <b>10.41.0.1</b> im Browser eingeben. Dein WLAN in der Liste antippen, WLAN-Passwort eingeben, "
               "<b>Verbinden</b>. Danach weiter mit Schritt 3. "
               "Oder ein <b>Netzwerkkabel</b> mit Internet einstecken: Dann braucht Nexus kein WLAN.",
        "reset_title": "Zurücksetzen (Reset)",
        "reset": "Neues WLAN oder Passwort vergessen? Den Reset-Taster 3 Sekunden halten, bis der Ring dreimal blitzt, dann loslassen. Nexus vergisst "
                 "das WLAN, setzt das Passwort auf das von dieser Seite zurück und startet neu: weiter mit Schritt 1. "
                 "Autodarts bleibt installiert.",
        "adv_title": "Für Fortgeschrittene",
        "adv": [("Terminal und SSH", "Auf der Nexus-Seite unten <b>Terminal öffnen</b>, oder "
                 "<span class='mono'>ssh tridex@{host}</span>. Passwort von oben, <b>sudo -i</b> macht dich zu root."),
                ("Passwort ändern", "Nur im Terminal: <span class='mono'>passwd</span>. Der QR-Code oben gilt dann "
                 "nicht mehr; ein Reset stellt das Passwort von dieser Seite wieder her.")],
    },
    "en": {
        "title": "Setup", "tag": "Step by step, all on your phone",
        "steps": [
            ("Open your Wi-Fi QR code",
             "On your phone open the <b>Settings</b> {1}, tap <b>Wi-Fi</b> and then your network {2}. "
             "Choose <b>Share</b> or <b>QR code</b> {3}: the phone shows your Wi-Fi's QR code.",
             "iPhone: Passwords app › Wi-Fi › your network › Show Network QR Code. "
             "The phone itself must be on that Wi-Fi."),
            ("Hold it in front of a camera",
             "Switch Nexus on, wait until the light ring <b>blinks slowly</b>. Hold the QR code on your "
             "phone <b>in front of a camera</b>, a hand's width away. The ring flashes "
             "three times, then stays on: connected."),
            ("Scan this code",
             "Scan it with your phone's camera app and tap the link. The Nexus page opens and you are "
             "logged in. Keep the phone on the same Wi-Fi as Nexus."),
            ("Open the Autodarts page",
             "On the Nexus page tap <b>Autodarts-Seite öffnen</b> {1}. Autodarts must not be "
             "pre-installed, so you install it once yourself."),
            ("Copy the command",
             "On the Autodarts page swipe all the way down to <b>Terminal Install</b>. "
             "Tap <b>Headless</b> {1}, then the copy symbol {2}."),
            ("Paste and run",
             "Switch back to the Nexus page. Tap and hold the field, choose <b>Paste</b> {1}. "
             "Then tap <b>Ausführen</b> (run) {2}."),
            ("Wait for “Fertig”",
             "The installation takes a few minutes. Leave the page open until <b>Fertig</b> (done) "
             "appears {1}."),
            ("Start Autodarts",
             "Swipe up on the Nexus page. Tap <b>Immer automatisch starten</b> {1}: Autodarts runs "
             "now and starts with every power-on."),
            ("Open and sign in",
             "Tap <b>Öffnen</b> (open) {1} and sign in with your Autodarts account. That is all!"),
        ],
        "login": ("Without the code:", "User:", "Password:"),
        "draw": ("Wi-Fi", "Your phone", "Camera in the light ring", "Camera"),
        "open": ("Settings", "Your Wi-Fi", "QR code", "Share"),
        "qr_missing": "QR code sticker",
        "ring_title": "Light ring, status LED",
        "ring": [("off", "starting or connecting"),
                 ("slow blink", "waiting to be set up (steps 1 and 2)"),
                 ("three flashes", "Wi-Fi QR code read, or reset triggered"),
                 ("steadily on", "connected (ring can be switched off in the panel)")],
        "hot_title": "Without a Wi-Fi QR code",
        "hot": "On your phone join the Wi-Fi <b>Nexus-…</b> (no password). The setup page opens by itself; if not, enter "
               "<b>10.41.0.1</b> in the browser. Tap your Wi-Fi in the list, enter its password, <b>Verbinden</b> "
               "(connect). Then continue with step 3. "
               "Or plug in a <b>network cable</b> with internet: Nexus then needs no Wi-Fi.",
        "reset_title": "Reset",
        "reset": "New Wi-Fi, or password forgotten? Hold the reset button for 3 seconds until the ring flashes three times, then release. Nexus forgets the "
                 "Wi-Fi, puts the password back to the one on this page and restarts: continue with step 1. "
                 "Autodarts stays installed.",
        "adv_title": "Advanced",
        "adv": [("Terminal and SSH", "At the bottom of the Nexus page, <b>Terminal öffnen</b>, or "
                 "<span class='mono'>ssh tridex@{host}</span>. Password from above; <b>sudo -i</b> makes you root."),
                ("Change the password", "Only in the terminal: <span class='mono'>passwd</span>. The QR code above "
                 "stops working then; a reset restores the password on this page.")],
    },
}

CSS = """
@font-face { font-family: Montserrat; font-weight: 100 900; src: url('%(font)s') format('woff2'); }
@page { size: A4 landscape; margin: 0; }
* { box-sizing: border-box; margin: 0; padding: 0; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: Montserrat, sans-serif; color: #000; font-size: 7.6pt; line-height: 1.32; }
b { font-weight: 700; }
.page { width: 297mm; height: 210mm; position: relative; overflow: hidden; page-break-after: always; background: #fff; }
.page:last-child { page-break-after: auto; }

/* header: black bar with the flyer's slanted cut */
.head { position: absolute; left: 0; top: 0; width: 297mm; height: 17mm; background: #000; color: #fff; }
.head .left { position: absolute; left: 0; top: 0; height: 17mm; width: 112mm; display: flex; align-items: center; padding-left: 9mm; }
.head img { height: 6.4mm; filter: grayscale(1) brightness(1.6); }
.head .cut { position: absolute; left: 104mm; top: 0; width: 9mm; height: 17mm; background: #fff; clip-path: polygon(0 0, 28%% 0, 100%% 100%%, 72%% 100%%); }
.head .right { position: absolute; left: 118mm; right: 9mm; top: 0; height: 17mm; display: flex; align-items: center; justify-content: space-between; }
.head h1 { font-size: 17pt; font-weight: 800; letter-spacing: .06em; text-transform: uppercase; }
.head h1 span { font-weight: 300; }
.head .tag { font-size: 9pt; font-weight: 600; letter-spacing: .12em; text-transform: uppercase; }

.steps { position: absolute; left: 8mm; right: 8mm; top: 20mm; height: 144mm; display: grid;
          grid-template-columns: repeat(5, 1fr); grid-template-rows: 75mm 1fr; gap: 2.5mm 3.5mm; }
.step { position: relative; min-width: 0; min-height: 0; display: flex; flex-direction: column; overflow: hidden; }
.pic { position: relative; aspect-ratio: 67.25 / 42; background: #ededed; border-radius: 2.2mm; overflow: hidden; flex: none; }
/* a picture of a page: all of it, never cut, so no arrow gets lost */
.pic img.shot { width: 100%%; height: 100%%; object-fit: contain; display: block; padding: 1.2mm; }
/* number tag, like the flyer's price tags; next to the heading, never on the
   picture: there it would cover what the picture is for (password, command) */
.title { display: flex; align-items: center; gap: 2mm; margin: 1.8mm 0 1mm; }
.num { flex: none; width: 9.5mm; height: 6mm; background: #000; color: #fff; font-weight: 800; font-size: 11pt;
       display: flex; align-items: center; justify-content: center; padding-right: 1.4mm; clip-path: polygon(0 0, 100%% 0, 74%% 100%%, 0 100%%); }
.pic.dark { background: #000; color: #fff; }
.step h2 { font-size: 9.4pt; font-weight: 800; margin: 0; line-height: 1.1; min-width: 0; }
.step p { font-size: 8.2pt; line-height: 1.32; }
.nw { white-space: nowrap; }
.step p + p { margin-top: 1mm; }
.step .small { font-size: 6.8pt; color: #333; line-height: 1.25; }
/* the number of an arrow in the picture, in the text */
.n { display: inline-block; width: 3.1mm; height: 3.1mm; border-radius: 50%%; background: #000; color: #fff; font-size: 5.6pt;
     font-weight: 800; line-height: 3.1mm; text-align: center; vertical-align: .15mm; }

/* steps 1 and 2: drawings of who scans what, in millimetres of the picture */
svg.draw { position: absolute; inset: 0; width: 100%%; height: 100%%; }
svg.draw text { font-weight: 700; text-anchor: middle; letter-spacing: .06em; }
svg.draw .line { fill: none; stroke-width: .7; stroke-linejoin: round; stroke-linecap: round; }
svg.draw .sight { stroke-width: .35; stroke-dasharray: 1.1 .9; }

/* step 2: the board's own code and password */
/* laid out for a picture 67.25 mm wide, shown at the width of a column */
.login { position: absolute; left: 0; top: 0; width: 67.25mm; height: 42mm; transform: scale(.794); transform-origin: 0 0; }
.login .qr { position: absolute; left: 3.5mm; top: 2.2mm; width: 26mm; height: 26mm; background: #fff; border-radius: 1.2mm; display: flex; align-items: center; justify-content: center; }
.login .qr img { width: 100%%; height: 100%%; display: block; border-radius: 1.2mm; }
.login .qr.empty { border: .35mm dashed #888; color: #777; font-size: 6.6pt; text-align: center; padding: 3mm; }
.login .info { position: absolute; left: 3.5mm; right: 2mm; top: 29.4mm; font-size: 6.4pt; color: #333; white-space: nowrap; }
.login .info b { color: #000; margin-right: 2mm; }
.login .pw { position: absolute; left: 3.5mm; right: 3mm; top: 33.2mm; display: flex; align-items: baseline; gap: 2.5mm; font-size: 6.4pt; color: #333; }
.pw .value { font-family: "DejaVu Sans Mono", monospace; font-size: 11.5pt; font-weight: 700; color: #000; letter-spacing: .05em; white-space: nowrap; }
.pw .line { flex: 1; height: 5.5mm; border-bottom: .35mm solid #000; }

.lower { position: absolute; left: 8mm; right: 8mm; top: 166.5mm; bottom: 9.5mm; display: grid; grid-template-columns: repeat(3, 1fr); gap: 4mm; font-size: 6.9pt; line-height: 1.28; }
.col { min-width: 0; display: flex; flex-direction: column; }
.sec { font-size: 8pt; font-weight: 800; text-transform: uppercase; letter-spacing: .05em; display: flex; align-items: center; gap: 2mm; margin-bottom: 1.2mm; }
.sec::before { content: ""; width: 5mm; height: .9mm; background: #000; flex: none; }
.card { background: #ededed; border-radius: 2.2mm; padding: 2.2mm 2.6mm; flex: 1; min-height: 0; overflow: hidden; }
.step.ref { font-size: 7.2pt; line-height: 1.28; }
.step.ref .sec { font-size: 7.4pt; letter-spacing: .02em; }
.step.ref .card { flex: none; }
.adv dt { font-weight: 800; margin-top: 1.4mm; }
.adv dt:first-child { margin-top: 0; }
.mono { font-family: "DejaVu Sans Mono", monospace; font-size: 6.2pt; background: #fff; padding: 0 .8mm; border-radius: .6mm; white-space: nowrap; }
table.led { border-collapse: collapse; width: 100%%; }
table.led td { padding: .8mm 0; border-top: .25mm solid #bbb; vertical-align: top; }
table.led tr:first-child td { border-top: 0; padding-top: 0; }
table.led td:first-child { font-weight: 800; white-space: nowrap; padding-right: 2mm; }
.foot { position: absolute; left: 8mm; right: 8mm; bottom: 3.4mm; font-size: 5.8pt; color: #555; display: flex; justify-content: space-between; }
"""


def page(lang, password, host):
    t = T[lang]
    f = lambda s: s.format(host=host)          # noqa: E731
    if password:
        qr = f'<div class="qr"><img src="{qr_data_uri(f"http://{host}/#k={password}")}" alt=""></div>'
        pw = f'<span class="value">{html.escape(password)}</span>'
    else:
        qr = f'<div class="qr empty">{html.escape(t["qr_missing"])}</div>'
        pw = '<span class="line"></span>'
    led = "".join(f"<tr><td>{html.escape(a)}</td><td>{html.escape(b)}</td></tr>" for a, b in t["ring"])
    adv = "".join(f"<dt>{html.escape(k)}</dt><dd>{f(v)}</dd>" for k, v in t["adv"])
    login = t["login"]

    def hint(x, y, w):
        """A QR code only hinted at, for the drawn phones: its three corner
        marks and a few blocks. Deliberately nothing a camera can read: a
        guide held in front of the board must not send it anywhere."""
        u = w / 9
        box = lambda cx, cy, n: (f'<rect x="{x + cx * u:.2f}" y="{y + cy * u:.2f}" '      # noqa: E731
                                 f'width="{n * u:.2f}" height="{n * u:.2f}"/>')
        marks = "".join(f'<rect x="{x + (cx + .5) * u:.2f}" y="{y + (cy + .5) * u:.2f}" width="{2 * u:.2f}" '
                        f'height="{2 * u:.2f}" fill="none" stroke="#000" stroke-width="{u:.2f}"/>'
                        for cx, cy in ((0, 0), (6, 0), (0, 6)))
        blocks = "".join(box(cx, cy, n) for cx, cy, n in
                         ((4, 0, 1), (4, 2, 1), (0, 4, 1), (2, 4, 2), (5, 4, 1), (7, 4, 2),
                          (4, 6, 1), (6, 6, 2), (4, 8, 1), (8, 8, 1)))
        return f'<g fill="#000">{marks}{blocks}</g>'

    wifi, phone, camera, app = (html.escape(x) for x in t["draw"])
    corners = lambda x, y, w, d=2.2: (                                         # noqa: E731
        f"M{x},{y + d}V{y}H{x + d} M{x + w - d},{y}H{x + w}V{y + d} "
        f"M{x + w},{y + w - d}V{y + w}H{x + w - d} M{x + d},{y + w}H{x}V{y + w - d}")
    settings, network, code, share = (html.escape(x) for x in t["open"])

    def screen(x, number, caption, inside):
        """A small phone of the way to the Wi-Fi's code: its number, what is on it."""
        return (f'<rect class="line" x="{x}" y="4" width="15" height="26" rx="2.2" stroke="#fff"/>{inside}'
                f'<circle cx="{x + .4}" cy="4.4" r="2.3" fill="#fff"/>'
                f'<text x="{x + .4}" y="5.3" font-size="2.6" font-weight="800" fill="#000" style="letter-spacing:0">{number}</text>'
                f'<text x="{x + 7.5}" y="36" font-size="2" fill="#fff">{caption}</text>')

    arcs = "".join(f'<path class="line" d="M{33.6 - r * .707:.2f},{12.4 - r * .707:.2f} A{r},{r} 0 0 1 '
                   f'{33.6 + r * .707:.2f},{12.4 - r * .707:.2f}" stroke="#fff" stroke-width=".6"/>' for r in (1.6, 3.2, 4.8))
    arrow = lambda x: f'<path class="line" d="M{x},15.4 l2.4,1.6 l-2.4,1.6" stroke="#fff" stroke-width=".6"/>'   # noqa: E731
    pictures = [
        # 1: on the phone: settings, the Wi-Fi, its code
        f"""<div class="pic dark"><svg class="draw" viewBox="0 0 67.25 42">
        {screen(4.5, 1, settings, '<circle class="line" cx="12" cy="15.5" r="3.5" stroke="#fff" stroke-width="1.5" '
                'stroke-dasharray="1.375 1.374" stroke-linecap="butt"/>'
                '<circle class="line" cx="12" cy="15.5" r="2.5" stroke="#fff" stroke-width="1.2"/>'
                '<rect x="8" y="23" width="8" height=".7" rx=".35" fill="#fff" fill-opacity=".5"/>')}
        {arrow(21.5)}
        {screen(26.1, 2, network, arcs + '<circle cx="33.6" cy="12.6" r=".7" fill="#fff"/>'
                '<rect x="28.3" y="16" width="10.6" height="3.4" rx=".8" fill="#fff"/>'
                '<rect x="29.5" y="17.3" width="6" height=".8" rx=".4" fill="#000"/>'
                '<rect class="line" x="28.3" y="20.6" width="10.6" height="3.4" rx=".8" stroke="#fff" stroke-width=".3" stroke-opacity=".5"/>'
                '<rect class="line" x="28.3" y="25.2" width="10.6" height="3.4" rx=".8" stroke="#fff" stroke-width=".3" stroke-opacity=".5"/>')}
        {arrow(43.1)}
        {screen(47.7, 3, code, '<rect x="49.7" y="8.3" width="11" height="11" rx=".5" fill="#fff"/>' + hint(50.6, 9.2, 9.2)
                + '<rect class="line" x="49.7" y="22" width="11" height="4.4" rx="2.2" stroke="#fff" stroke-width=".4"/>'
                f'<text x="55.2" y="24.9" font-size="1.7" fill="#fff">{share}</text>')}
      </svg></div>""",
        # 2: the phone shows the Wi-Fi's code, a camera of the board looks at it
        f"""<div class="pic dark"><svg class="draw" viewBox="0 0 67.25 42">
        <rect class="line" x="6" y="2.6" width="19" height="31" rx="2.6" stroke="#fff"/>
        <text x="15.5" y="7.4" font-size="1.9" fill="#fff">{wifi.upper()}</text>
        <rect x="8.5" y="9.6" width="14" height="14" rx=".6" fill="#fff"/>
        {hint(9.5, 10.6, 12)}
        <rect x="12" y="30.2" width="7" height=".7" rx=".35" fill="#fff"/>
        <path d="M43.6,18.1 L23.4,9.6 V23.6 Z" fill="#fff" fill-opacity=".28"/>
        <path class="line sight" d="M23.4,9.6 L43.6,18.1 L23.4,23.6" stroke="#fff"/>
        <path class="line" d="{corners(7.3, 8.4, 16.4)}" stroke="#fff" stroke-width=".5"/>
        <circle class="line" cx="96" cy="18.1" r="36" stroke="#fff" stroke-width="2.2" stroke-opacity=".45"/>
        <rect x="49" y="12.1" width="12" height="12" rx="1.6" fill="#fff"/>
        <path d="M49.4,15.4 L44,13.6 V22.6 L49.4,20.8 Z" fill="#fff"/>
        <circle cx="55" cy="18.1" r="2.6" fill="#000"/>
        <text x="15.5" y="39" font-size="2" fill="#fff">{phone}</text>
        <text x="50" y="39" font-size="2" fill="#fff">{camera}</text>
      </svg></div>""",
        # 3: the phone's camera looks at the code printed here
        f"""<div class="pic"><div class="login">{qr}
        <svg class="draw" viewBox="0 0 67.25 42">
          <path d="M47.6,15.2 L30.2,3 V27.4 Z" fill="#000" fill-opacity=".1"/>
          <path class="line sight" d="M30.2,3 L47.6,15.2 L30.2,27.4" stroke="#000"/>
          <rect class="line" x="48" y="2.2" width="15.5" height="26" rx="2.2" stroke="#000" fill="#fff"/>
          <text x="55.75" y="6.4" font-size="1.7" fill="#000">{app.upper()}</text>
          {hint(51.5, 9, 8.5)}
          <path class="line" d="{corners(50.3, 7.8, 10.9, 1.8)}" stroke="#000" stroke-width=".45"/>
          <circle class="line" cx="55.75" cy="23.4" r="1.9" stroke="#000" stroke-width=".5"/>
          <circle cx="55.75" cy="23.4" r="1.2" fill="#000"/>
        </svg>
        <div class="info">{html.escape(login[0])} <b>{html.escape(host)}</b>{html.escape(login[1])} <b>tridex</b></div>
        <div class="pw"><span>{html.escape(login[2])}</span>{pw}</div>
      </div></div>""",
    ] + [f'<div class="pic"><img class="shot" src="img/{name}.png" alt=""></div>'
         for name in ("open-autodarts", "copy", "paste", "done", "start", "open")]
    # {1}: the number of an arrow in the picture; kept on the line of the word before it,
    # together with the punctuation after it
    mark = lambda text: re.sub(r"([^\s<>]+)((?:</b>)?) ?\{(\d)\}([.,:]?)",                    # noqa: E731
                               r'<span class="nw">\1&nbsp;<span class="n">\3</span>\4</span>\2', text)
    steps = ""
    for number, (picture, (title, text, *small)) in enumerate(zip(pictures, t["steps"]), 1):
        steps += (f'<div class="step">{picture}<div class="title"><div class="num">{number}</div>'
                  f'<h2>{html.escape(title)}</h2></div><p>{mark(text)}</p>'
                  + "".join(f'<p class="small">{x}</p>' for x in small) + "</div>\n")
    return f"""
<section class="page" lang="{lang}">
  <div class="head">
    <div class="left"><img src="{(HERE / 'logo.svg').as_uri()}" alt="Tridex"></div>
    <div class="cut"></div>
    <div class="right"><h1>Nexus <span>{html.escape(t['title'])}</span></h1><div class="tag">{html.escape(t['tag'])}</div></div>
  </div>
  <div class="steps">
{steps}    <div class="step ref"><div class="sec">{html.escape(t['ring_title'])}</div><div class="card"><table class="led">{led}</table></div></div>
  </div>
  <div class="lower">
    <div class="col"><div class="sec">{html.escape(t['hot_title'])}</div><div class="card"><p>{t['hot']}</p></div></div>
    <div class="col"><div class="sec">{html.escape(t['reset_title'])}</div><div class="card"><p>{t['reset']}</p></div></div>
    <div class="col"><div class="sec">{html.escape(t['adv_title'])}</div><div class="card"><dl class="adv">{adv}</dl></div></div>
  </div>
  <div class="foot"><span></span><span>tridexdarts.com</span></div>
</section>"""


def build(out, password, host, chrome):
    from playwright.sync_api import sync_playwright
    doc = ("<!doctype html><html><head><meta charset='utf-8'><title>Nexus setup guide</title><style>"
           + CSS % {"font": (HERE / "montserrat-latin.woff2").as_uri()} + "</style></head><body>"
           + page("de", password, host) + page("en", password, host) + "</body></html>")
    page_file = HERE / ".guide.html"
    page_file.write_text(doc, encoding="utf-8")
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=chrome, headless=True, args=["--allow-file-access-from-files"])
            pg = b.new_page()
            pg.goto(page_file.as_uri(), wait_until="load")
            pg.wait_for_timeout(600)
            # nothing may run out of its box
            over = pg.evaluate("""() => [...document.querySelectorAll('.page')].flatMap(p =>
                [...p.querySelectorAll('.step, .lower .card')].filter(e => e.scrollHeight > e.clientHeight + 1)
                    .map(e => `${p.lang}: "${(e.querySelector('h2') || e.previousElementSibling).textContent}" by ${e.scrollHeight - e.clientHeight} px`))""")
            for where in over:
                print(f"warning: text runs over, page {where}", file=sys.stderr)
            pg.pdf(path=str(out), format="A4", landscape=True, print_background=True, prefer_css_page_size=True)
            b.close()
    finally:
        page_file.unlink(missing_ok=True)
    print("written", out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-o", "--out", type=Path, help="PDF to write")
    ap.add_argument("--password", help="the board's password (from the installer)")
    ap.add_argument("--host", default="nexus.local", help="address in the QR code and the text (default: nexus.local)")
    ap.add_argument("--csv", type=Path, help="boards.csv from tools/nexus-installer-station: one PDF per board")
    ap.add_argument("--outdir", type=Path, default=Path("."), help="where the PDFs of --csv go")
    ap.add_argument("--chrome", default=shutil.which("google-chrome") or shutil.which("chromium")
                    or shutil.which("chromium-browser"), help="Chrome or Chromium executable")
    args = ap.parse_args()
    if not args.chrome:
        ap.error("no Chrome or Chromium found, pass --chrome")
    if args.csv:
        args.outdir.mkdir(parents=True, exist_ok=True)
        with open(args.csv, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                name = (row.get("cpu_serial") or row.get("emmc_serial") or "board").strip()
                build(args.outdir / f"nexus-guide-{name}.pdf", row["password"].strip(), args.host, args.chrome)
    elif args.out:
        build(args.out, args.password, args.host, args.chrome)
    else:
        ap.error("give -o FILE or --csv FILE")


if __name__ == "__main__":
    main()
