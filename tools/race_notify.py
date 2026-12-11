# Race-day backup notifier: reads the race picks from the website's data and sends each
# race's bets to the ntfy channel 10 minutes before the jump (and again if a clearly better
# bet turns up before the jump). Used while the PC helper can't read Betcha's race times.
import json, os, sys, time, urllib.request, datetime
from zoneinfo import ZoneInfo

NZ = ZoneInfo("Pacific/Auckland")
DATA = "https://te-rapa-races.fluni.workers.dev/races.json"
TOPIC = os.environ.get("TOPIC", "te-rapa-races-5951")
SITE = "https://te-rapa-races.pages.dev"
DAY = datetime.date(2026, 12, 12)
TIMES = {1: "12:25", 2: "13:00", 3: "13:35", 4: "14:09", 5: "14:52", 6: "15:28", 7: "16:02", 8: "16:37", 9: "17:13"}
FIRST, LAST = int(os.environ.get("FIRST", "1")), int(os.environ.get("LAST", "9"))
STOP = os.environ.get("STOP", "17:30")
STATE = "/tmp/race_notify_state.json"

def jump(n):
    h, m = map(int, TIMES[n].split(":"))
    return datetime.datetime.combine(DAY, datetime.time(h, m), NZ)

def at(hhmm):
    h, m = map(int, hhmm.split(":"))
    return datetime.datetime.combine(DAY, datetime.time(h, m), NZ)

def fetch():
    req = urllib.request.Request(DATA + "?t=%d" % time.time(), headers={"Cache-Control": "no-cache", "User-Agent": "race-notify"})
    return json.load(urllib.request.urlopen(req, timeout=30))

def pct(p): return "%d%%" % round(100 * p)

def line(b):
    if b["kind"] == "Quinella box":
        return "Quinella box %s (%s) · %s chance · tote, pays about $%.2f–$%.2f per $1 combination" % (
            "-".join(map(str, b["horses"])), ", ".join(b["names"]), pct(b["chance"]), b["odds"] * 3, b.get("odds_hi", b["odds"]) * 3)
    return "%s #%d %s @ $%.2f · %s chance" % (b["kind"], b["horses"][0], b["names"][0], b["odds"], pct(b["chance"]))

def hhmm(n):
    h, m = map(int, TIMES[n].split(":"))
    return "%d:%02d%s" % (h % 12 or 12, m, "pm" if h >= 12 else "am")

def message(r, change):
    bets = r.get("bets") or []
    word = "bet" if len(bets) == 1 else "bets"
    title = ("🔁 Te Rapa R%d %s · better bet found" if change else "🏇 Te Rapa R%d %s · " + "%d %s" % (len(bets), word)) % (r["no"], hhmm(r["no"]))
    body = []
    for b in bets:
        body.append(line(b))
        if b.get("why"):
            body.append("   ↳ " + "; ".join(b["why"][:2]))
    if not bets:
        body.append("Nothing worth betting between $2 and $100 in this race. Skip it.")
    body.append("%s · %s · %s" % (r.get("dist", ""), r.get("cond", ""), r.get("name", "")))
    return title, "\n".join(body)

def send(title, body):
    data = json.dumps({"topic": TOPIC, "title": title, "message": body, "tags": ["horse_racing"], "click": SITE}).encode()
    req = urllib.request.Request("https://ntfy.sh/", data=data, headers={"Content-Type": "application/json"})
    print("ntfy", urllib.request.urlopen(req, timeout=30).status, title, flush=True)

def sig(r): return ";".join("%s:%s" % (b["kind"], sorted(b["horses"])) for b in (r.get("bets") or []))
def tot(r): return sum(b["chance"] for b in (r.get("bets") or []))

if os.environ.get("DRY") == "1":
    d = fetch()
    for r in d.get("races", []):
        t, b = message(r, False)
        print(t + "\n" + b + "\n", flush=True)
    sys.exit(0)

state = json.load(open(STATE)) if os.path.exists(STATE) else {}
while datetime.datetime.now(NZ) < at(STOP):
    now = datetime.datetime.now(NZ)
    due = [n for n in range(FIRST, LAST + 1) if jump(n) - datetime.timedelta(minutes=11) <= now < jump(n)]
    if due:
        try:
            d = fetch()
            races = {r["no"]: r for r in d.get("races", [])}
            for n in due:
                r = races.get(n)
                if not r:
                    continue
                k = str(n)
                if k not in state:
                    send(*message(r, False)); state[k] = [sig(r), tot(r)]
                elif sig(r) != state[k][0] and tot(r) >= state[k][1] + 0.05:
                    send(*message(r, True)); state[k] = [sig(r), tot(r)]
            json.dump(state, open(STATE, "w"))
        except Exception as e:
            print("error", e, flush=True)
    if all(str(n) in state or now >= jump(n) for n in range(FIRST, LAST + 1)) and now > jump(LAST):
        break
    time.sleep(60)
print("done", state)
