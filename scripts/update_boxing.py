import json, urllib.request, datetime, re

ESPN_URL = "https://api.espn" + "com/apis/site/v2/sports/boxing/scoreboard?limit=50"
BOXLIVE_URL = "https://box.live"

def fetch_text(url):
    try:
        return _fetch_raw(url)
    except Exception as e:
        print(f'Skipping {url}: {e}')
        return ''

def _fetch_raw(url):
    req = urllib.request.Request(url, headers={"User-Agent": "WatchBeacon-BoxingUpdater/1.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read().decode("utf-8", errors="ignore")

def parse_espn():
    out = []
    try:
        data = json.loads(fetch_text(ESPN_URL))
    except Exception as e:
        print("ESPN fetch warning:", e)
        return out

    for idx, ev in enumerate(data.get("events", [])):
        comps = ev.get("competitions", [])
        if not comps:
            continue
        bouts = []
        for c in comps:
            names = [comp.get("athlete", {}).get("displayName", "").strip() for comp in c.get("competitors", []) if comp.get("athlete", {}).get("displayName")]
            if len(names) >= 2:
                title = f"{names[0]} vs. {names[1]}"
                status = c.get("status", {}).get("type", {})
                if status.get("completed"):
                    winner = next((comp.get("athlete", {}).get("displayName") for comp in c.get("competitors", []) if comp.get("winner")), None)
                    loser = next((n for n in names if n != winner), names[1])
                    detail = status.get("shortDetail", "Final")
                    if winner:
                        title = f"{winner} def. {loser} ({detail})"
                bouts.append(title)
        if not bouts:
            continue

        # ESPN orders main card fights with Main Event last (or first depending on card)
        main_bout = bouts[-1] if len(bouts) > 1 else bouts[0]
        earlier = list(reversed(bouts[:-1])) if len(bouts) > 1 else []
        iso_date = ev.get("date", "")[:10]
        if not iso_date:
            continue

        is_done = ev.get("status", {}).get("type", {}).get("completed", False)
        if is_done and not main_bout.startswith("RESULT:"):
            main_bout = f"RESULT: {main_bout}"

        # Convert UTC timestamp to UK time
        uk_time = "FINAL RESULT" if is_done else "22:00 GMT"
        if not is_done and "T" in ev.get("date", ""):
            try:
                dt = datetime.datetime.fromisoformat(ev["date"].replace("Z", "+00:00"))
                uk_time = dt.strftime("%H:%M GMT")
                if dt.hour < 7:
                    uk_time += " (Early Sun AM)"
            except Exception:
                pass

        venue_obj = comps[-1].get("venue", {})
        city = venue_obj.get("address", {}).get("city", "")
        venue = f"{venue_obj.get('fullName', 'TBA')}, {city}".strip(", ")
        bcast = ", ".join(b.get("names", [""])[0] for b in comps[-1].get("broadcasts", []) if b.get("names")) or "DAZN / Sky Sports"

        out.append({
            "id": int(ev.get("id", 9100 + idx)),
            "title": main_bout,
            "undercard": " • ".join(earlier),
            "date": iso_date,
            "ukTime": uk_time,
            "venue": venue or "TBA",
            "broadcaster": bcast,
            "ppvPrice": "Completed" if is_done else ("PPV" if "PPV" in bcast.upper() else "TV / Stream")
        })
    return out

def main():
    existing = []
    try:
        existing = json.load(open("boxing_ppv.json")).get("events", [])
    except Exception:
        pass

    live_events = fetch_text(BOXLIVE_URL)
    espn_events = parse_espn()
    merged = {e["id"]: e for e in existing}

    for ev in espn_events:
        # Match existing card on same date + surname to upgrade its full undercard without duplicating
        surname = re.sub(r"[^a-zA-Z ]", "", ev["title"]).split()[-1].lower() if ev["title"] else ""
        dup_id = next((k for k, v in merged.items() if v["date"] == ev["date"] and surname and surname in v["title"].lower()), None)
        if dup_id is not None:
            if len(ev["undercard"]) > len(merged[dup_id].get("undercard", "")):
                merged[dup_id]["undercard"] = ev["undercard"]
            if ev["title"].startswith("RESULT:"):
                merged[dup_id]["title"] = ev["title"]
                merged[dup_id]["ukTime"] = "FINAL RESULT"
                merged[dup_id]["ppvPrice"] = "Completed"
        else:
            merged[ev["id"]] = ev

    final_list = sorted(merged.values(), key=lambda x: x["date"])
    with open("boxing_ppv.json", "w") as f:
        json.dump({"events": final_list}, f, indent=2)
    print(f"Updated boxing_ppv.json with {len(final_list)} total events ({len(espn_events)} from ESPN).")

if __name__ == "__main__":
    main()
