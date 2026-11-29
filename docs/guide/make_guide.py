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
(--chrome /path/to/chrome if it is not found).

The password is the one the eMMC installer gave the board. The QR code holds
http://<host>/#k=<password>; the panel logs in with it and removes it from
the address.
"""

import argparse
import base64
import csv
import html
import io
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
        "title": "Einrichtung", "tag": "In 4 Schritten startklar",
        "s1": ("WLAN-QR-Code zeigen",
               "Nexus einschalten und warten, bis der Lichtring <b>langsam blinkt</b>. Am Handy den "
               "QR-Code deines WLANs anzeigen und <b>vor eine Kamera halten</b>, etwa eine Handbreit "
               "entfernt.",
               "Der Ring <b>blitzt dreimal</b>: Code gelesen. Er <b>leuchtet dauerhaft</b>: Nexus ist im WLAN.",
               "Android: Einstellungen › WLAN › dein Netz › Teilen<br>iPhone: App „Passwörter“ › WLAN › dein Netz"),
        "s2": ("Diesen Code scannen",
               "Handy wieder mit deinem WLAN verbinden und den Code mit der Kamera-App scannen. "
               "Die Nexus-Seite öffnet sich und meldet dich an.",
               ("Ohne Code:", "Benutzer:", "Passwort:")),
        "qr_missing": "QR-Code-Aufkleber",
        "s3": ("Autodarts installieren",
               "Autodarts darf nicht vorinstalliert werden, deshalb installierst du es einmal selbst: "
               "Im Panel <b>Autodarts-Seite öffnen</b> tippen, dort ganz unten den Befehl der <b>Headless</b>-Version "
               "kopieren, im Panel bei <b>Befehl ausführen</b> einfügen und <b>Ausführen</b> tippen. Warten, bis „Fertig“ erscheint."),
        "s4": ("Autodarts starten",
               "<b>Immer automatisch starten</b> tippen: Autodarts läuft und startet künftig bei jedem "
               "Einschalten. Über <b>Öffnen</b> meldest du dich mit deinem Autodarts-Konto an."),
        "ring_title": "Lichtring und WLAN-LED",
        "ring": [("aus", "Nexus startet oder verbindet sich"),
                 ("blinkt langsam", "Einrichtung: bereit für den WLAN-QR-Code, Hotspot „Nexus-…“ aktiv"),
                 ("blitzt dreimal", "Bestätigung: WLAN-QR-Code gelesen, oder Reset per Reset-Taster erfolgreich"),
                 ("leuchtet dauerhaft", "mit dem WLAN (oder per Kabel) verbunden (im Panel abschaltbar bis zum nächsten Neustart)")],
        "hot_title": "Ohne QR-Code: über den Hotspot",
        "hot": "Am Handy das WLAN <b>Nexus-…</b> wählen (ohne Passwort). Die Einrichtungsseite öffnet sich von selbst, "
               "sonst <b>10.41.0.1</b> im Browser eingeben. Dein WLAN in der Liste antippen, WLAN-Passwort eingeben, "
               "<b>Verbinden</b>. Danach weiter mit Schritt 2.",
        "reset_title": "Neues WLAN oder Passwort vergessen",
        "reset": "Den Reset-Taster 3 Sekunden halten, bis der Ring dreimal blitzt, dann loslassen. Nexus vergisst "
                 "das WLAN, setzt das Passwort auf das von dieser Seite zurück und startet neu: weiter mit Schritt 1. "
                 "Autodarts bleibt installiert.",
        "adv_title": "Für Fortgeschrittene",
        "adv": [("Terminal im Browser", "Im Panel unten <b>Terminal öffnen</b> oder <b>http://{host}:7681</b>. Passwort "
                 "von tridex eingeben, <b>sudo -i</b> macht dich zu root."),
                ("SSH", "<span class='mono'>ssh tridex@{host}</span>, gleiches Passwort."),
                ("Passwort ändern", "Nur im Terminal: <span class='mono'>passwd</span>. Der QR-Code oben gilt dann nicht "
                 "mehr; ein Reset stellt das Passwort von dieser Seite wieder her."),
                ("LAN-Kabel statt WLAN", "Mit Netzwerkkabel (Internet) braucht Nexus kein WLAN: Der Ring leuchtet dauerhaft, "
                 "weiter mit Schritt 2. WLAN später einrichten: Kabel abziehen, dann Schritt 1."),
                ("Board und Updates", "Im Panel: Lichtring aus- und einschalten und die erkannten Kameras je USB-Port. Die "
                 "Nexus-Software aktualisiert sich selbst.")],
        "foot": "Screenshots für den Druck in Schwarzweiß umgekehrt; auf dem Bildschirm ist die Oberfläche dunkel.",
    },
    "en": {
        "title": "Setup", "tag": "Ready in 4 steps",
        "s1": ("Show your Wi-Fi QR code",
               "Switch Nexus on and wait until the light ring <b>blinks slowly</b>. Show your Wi-Fi's QR code "
               "on your phone and <b>hold it in front of a camera</b>, about a hand's width away.",
               "The ring <b>flashes three times</b>: code read. It <b>stays on</b>: Nexus is on your Wi-Fi.",
               "Android: Settings › Wi-Fi › your network › Share<br>iPhone: Passwords app › Wi-Fi › your network"),
        "s2": ("Scan this code",
               "Reconnect your phone to your Wi-Fi and scan the code with the camera app. The Nexus page "
               "opens and logs you in.",
               ("Without the code:", "User:", "Password:")),
        "qr_missing": "QR code sticker",
        "s3": ("Install Autodarts",
               "Autodarts must not be shipped pre-installed, so you install it once yourself: in "
               "the panel tap <b>Autodarts-Seite öffnen</b>, copy the command of the <b>Headless</b> version at "
               "the very bottom of that page, paste it in the panel under "
               "<b>Befehl ausführen</b> and tap <b>Ausführen</b> (run). Wait for “Fertig” (done)."),
        "s4": ("Start Autodarts",
               "Tap <b>Immer automatisch starten</b> (always start automatically): Autodarts runs and starts with "
               "every power-on from now on. <b>Öffnen</b> (open) takes you to the Autodarts sign-in."),
        "ring_title": "Light ring and Wi-Fi LED",
        "ring": [("off", "Nexus is starting or connecting"),
                 ("slow blink", "setup: ready for the Wi-Fi QR code, hotspot “Nexus-…” is up"),
                 ("three flashes", "confirmation: Wi-Fi QR code read, or reset by reset button successful"),
                 ("steadily on", "connected to Wi-Fi or by cable (can be switched off in the panel until the next restart)")],
        "hot_title": "Without a QR code: through the hotspot",
        "hot": "On your phone join the Wi-Fi <b>Nexus-…</b> (no password). The setup page opens by itself; if not, enter "
               "<b>10.41.0.1</b> in the browser. Tap your Wi-Fi in the list, enter its password, <b>Verbinden</b> "
               "(connect). Then continue with step 2.",
        "reset_title": "New Wi-Fi, or password forgotten",
        "reset": "Hold the reset button for 3 seconds until the ring flashes three times, then release. Nexus forgets the "
                 "Wi-Fi, puts the password back to the one on this page and restarts: continue with step 1. "
                 "Autodarts stays installed.",
        "adv_title": "Advanced",
        "adv": [("Terminal in the browser", "At the bottom of the panel, <b>Terminal öffnen</b>, or <b>http://{host}:7681</b>. "
                 "Enter the tridex password; <b>sudo -i</b> makes you root."),
                ("SSH", "<span class='mono'>ssh tridex@{host}</span>, same password."),
                ("Change the password", "Only in the terminal: <span class='mono'>passwd</span>. The QR code above stops "
                 "working then; a reset restores the password on this page."),
                ("Network cable instead of Wi-Fi", "With a network cable (internet) Nexus needs no Wi-Fi: ring on, go to step 2. "
                 "Wi-Fi later: unplug the cable, then step 1."),
                ("Board and updates", "In the panel: light ring on/off and the cameras detected per USB port. The Nexus "
                 "software updates itself.")],
        "foot": "Screenshots inverted to black and white for print; on screen the interface is dark, and in German.",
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

.steps { position: absolute; left: 8mm; right: 8mm; top: 21.5mm; height: 105mm; display: grid; grid-template-columns: 1fr 1fr 1fr 1fr; gap: 4mm; }
.step { position: relative; min-width: 0; display: flex; flex-direction: column; }
.pic { position: relative; height: 61mm; background: #ededed; border-radius: 2.2mm; overflow: hidden; flex: none; }
.pic img.shot { width: 100%%; height: 100%%; object-fit: cover; object-position: top center; display: block; }
.pic img.shot.whole { object-fit: contain; object-position: center 38%%; padding: 3mm; }
/* number tag, like the flyer's price tags; next to the heading, never on the
   picture: there it would cover what the picture is for (password, command) */
.title { display: flex; align-items: center; gap: 2.2mm; margin: 2.4mm 0 1.2mm; }
.num { flex: none; width: 11mm; height: 7mm; background: #000; color: #fff; font-weight: 800; font-size: 12.5pt;
       display: flex; align-items: center; justify-content: center; padding-right: 1.6mm; clip-path: polygon(0 0, 100%% 0, 74%% 100%%, 0 100%%); }
.pic.dark { background: #000; color: #fff; }
.step h2 { font-size: 11pt; font-weight: 800; margin: 0; line-height: 1.12; min-width: 0; }
.step p { font-size: 7.6pt; }
.step p + p { margin-top: 1.4mm; }
.step .small { font-size: 6.6pt; color: #333; }

/* step 1: phone showing a Wi-Fi code, in front of a camera */
.scene { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; gap: 5mm; padding-bottom: 4mm; }
.phone { width: 24mm; height: 43mm; border: .7mm solid #fff; border-radius: 2.6mm; padding: 2.2mm 1.6mm; display: flex; flex-direction: column; align-items: center; gap: 1.4mm; }
.phone img { width: 18mm; height: 18mm; background: #fff; border-radius: .6mm; }
.phone span { font-size: 5pt; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; }
.phone .bar { width: 7mm; height: .7mm; background: #fff; border-radius: 1mm; margin-top: auto; }
.waves { display: flex; gap: 1.1mm; align-items: center; }
.waves i { display: block; width: 1mm; height: 1mm; border-radius: 50%%; background: #fff; }
.cam { width: 15mm; height: 15mm; border: .7mm solid #fff; border-radius: 50%%; display: flex; align-items: center; justify-content: center; }
.cam i { width: 6mm; height: 6mm; border-radius: 50%%; background: #fff; }

/* step 2: the board's own code and password */
.login { position: absolute; inset: 0; display: grid; grid-template-columns: 41mm 1fr; grid-template-rows: 41mm auto; gap: 2.5mm 3.5mm; padding: 4mm 3mm 0 4.5mm; }
.login .qr { width: 41mm; height: 41mm; background: #fff; border-radius: 1.2mm; display: flex; align-items: center; justify-content: center; }
.login .qr img { width: 100%%; height: 100%%; display: block; border-radius: 1.2mm; }
.login .qr.empty { border: .35mm dashed #888; color: #777; font-size: 6.6pt; text-align: center; padding: 3mm; }
.login .side { min-width: 0; font-size: 7pt; color: #333; align-self: center; overflow-wrap: anywhere; }
.login .side b { color: #000; display: block; font-size: 7.6pt; white-space: nowrap; }
.login .side .lbl { display: block; margin-top: 1.6mm; }
.login .pw { grid-column: 1 / -1; display: flex; align-items: baseline; gap: 2.5mm; font-size: 7pt; color: #333; }
.pw .value { font-family: "DejaVu Sans Mono", monospace; font-size: 12pt; font-weight: 700; color: #000; letter-spacing: .05em; white-space: nowrap; }
.pw .line { flex: 1; height: 6.5mm; border-bottom: .35mm solid #000; }

.lower { position: absolute; left: 8mm; right: 8mm; top: 130mm; bottom: 9mm; display: grid; grid-template-columns: 0.92fr 1.02fr 1.06fr; gap: 4mm; }
.col { min-width: 0; display: flex; flex-direction: column; gap: 3mm; }
.sec { font-size: 9.6pt; font-weight: 800; text-transform: uppercase; letter-spacing: .05em; display: flex; align-items: center; gap: 2mm; margin-bottom: 1.5mm; }
.sec::before { content: ""; width: 7mm; height: .9mm; background: #000; flex: none; }
.card { background: #ededed; border-radius: 2.2mm; padding: 2.6mm 3mm; }
.adv dt { font-weight: 800; margin-top: 1.4mm; }
.adv dt:first-child { margin-top: 0; }
.mono { font-family: "DejaVu Sans Mono", monospace; font-size: 6.8pt; background: #fff; padding: 0 .8mm; border-radius: .6mm; white-space: nowrap; }
table.led { border-collapse: collapse; width: 100%%; }
table.led td { padding: .8mm 0; border-top: .25mm solid #bbb; vertical-align: top; }
table.led tr:first-child td { border-top: 0; padding-top: 0; }
table.led td:first-child { font-weight: 800; white-space: nowrap; padding-right: 3mm; }
.foot { position: absolute; left: 8mm; right: 8mm; bottom: 3.4mm; font-size: 5.8pt; color: #555; display: flex; justify-content: space-between; }
"""


def page(lang, password, host):
    t = T[lang]
    f = lambda s: s.format(host=host)          # noqa: E731
    # The picture on the phone in step 1. Deliberately not a Wi-Fi code: a
    # guide held in front of a camera must not send the board anywhere.
    sample = qr_data_uri("https://tridexdarts.com/", border=1)
    if password:
        qr = f'<div class="qr"><img src="{qr_data_uri(f"http://{host}/#k={password}")}" alt=""></div>'
        pw = f'<span class="value">{html.escape(password)}</span>'
    else:
        qr = f'<div class="qr empty">{html.escape(t["qr_missing"])}</div>'
        pw = '<span class="line"></span>'
    s1, s2, s3, s4 = t["s1"], t["s2"], t["s3"], t["s4"]
    led = "".join(f"<tr><td>{html.escape(a)}</td><td>{html.escape(b)}</td></tr>" for a, b in t["ring"])
    adv = "".join(f"<dt>{html.escape(k)}</dt><dd>{f(v)}</dd>" for k, v in t["adv"])
    return f"""
<section class="page" lang="{lang}">
  <div class="head">
    <div class="left"><img src="{(HERE / 'logo.svg').as_uri()}" alt="Tridex"></div>
    <div class="cut"></div>
    <div class="right"><h1>Nexus <span>{html.escape(t['title'])}</span></h1><div class="tag">{html.escape(t['tag'])}</div></div>
  </div>
  <div class="steps">
    <div class="step">
      <div class="pic dark"><div class="scene">
        <div class="phone"><span>WLAN</span><img src="{sample}" alt=""><div class="bar"></div></div>
        <div class="waves"><i></i><i></i><i></i></div>
        <div class="cam"><i></i></div>
      </div></div>
      <div class="title"><div class="num">1</div><h2>{html.escape(s1[0])}</h2></div><p>{s1[1]}</p><p>{s1[2]}</p><p class="small">{s1[3]}</p>
    </div>
    <div class="step">
      <div class="pic"><div class="login">{qr}
        <div class="side"><span class="lbl">{html.escape(s2[2][0])}</span><b>{html.escape(host)}</b>
          <span class="lbl">{html.escape(s2[2][1])}</span><b>tridex</b></div>
        <div class="pw"><span>{html.escape(s2[2][2])}</span>{pw}</div>
      </div></div>
      <div class="title"><div class="num">2</div><h2>{html.escape(s2[0])}</h2></div><p>{s2[1]}</p>
    </div>
    <div class="step">
      <div class="pic"><img class="shot" src="img/install.png" alt=""></div>
      <div class="title"><div class="num">3</div><h2>{html.escape(s3[0])}</h2></div><p>{s3[1]}</p>
    </div>
    <div class="step">
      <div class="pic"><img class="shot whole" src="img/start.png" alt=""></div>
      <div class="title"><div class="num">4</div><h2>{html.escape(s4[0])}</h2></div><p>{s4[1]}</p>
    </div>
  </div>
  <div class="lower">
    <div class="col">
      <div><div class="sec">{html.escape(t['ring_title'])}</div><div class="card"><table class="led">{led}</table></div></div>
    </div>
    <div class="col">
      <div><div class="sec">{html.escape(t['hot_title'])}</div><div class="card"><p>{t['hot']}</p></div></div>
      <div><div class="sec">{html.escape(t['reset_title'])}</div><div class="card"><p>{t['reset']}</p></div></div>
    </div>
    <div class="col">
      <div><div class="sec">{html.escape(t['adv_title'])}</div><div class="card"><dl class="adv">{adv}</dl></div></div>
    </div>
  </div>
  <div class="foot"><span>{html.escape(t['foot'])}</span><span>tridexdarts.com</span></div>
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
            over = pg.evaluate("""() => [...document.querySelectorAll('.page')].map(p => {
                const bottom = (sel) => Math.max(...[...p.querySelectorAll(sel)].map(e => e.getBoundingClientRect().bottom));
                return [p.lang, Math.round(bottom('.step > *') - p.querySelector('.steps').getBoundingClientRect().bottom),
                        Math.round(bottom('.lower .card') - p.querySelector('.lower').getBoundingClientRect().bottom)]; })""")
            for lang, steps, lower in over:
                if steps > 0 or lower > 0:
                    print(f"warning: page {lang}: text runs over by {max(steps, lower)} px", file=sys.stderr)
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
