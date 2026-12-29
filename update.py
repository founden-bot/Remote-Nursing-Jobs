#!/usr/bin/env python3
"""Rebuilds the public list of remote nursing jobs in the US from the file NursingJobs.Now publishes: README.md, one page per
license, per kind of work, per state and per employer with several, and the same rows as data. Standard library only.

    LIST=remote python3 update.py

Which jobs are on it, their pay and their addresses come from that file (https://nursingjobs.now/remote-nursing-jobs.json).
This script only lays them out, and writes nothing when the file looks broken.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request

SOURCE = os.environ.get("SOURCE", "https://nursingjobs.now/remote-nursing-jobs.json")
SITE = "https://nursingjobs.now"
OWNER = "founden-bot"
ROOT = os.environ.get("ROOT", os.path.dirname(os.path.abspath(__file__)))
LISTS = {"remote": {"repo": "Remote-Nursing-Jobs", "title": "Remote Nursing Jobs", "tag": "utm_source=github&utm_medium=remote-nursing-list"}}
FEWEST = 40       # fewer jobs than this is a broken file, not a list
OWN_PAGE = 3      # a state or an employer has its own page from this many jobs
NEW_DAYS = 7
README_CHARS = 90_000   # an AI assistant reads a page's first 100,000 characters and no more; the other pages hold every row
KINDS = {
    "nurses": ("RNs and LPNs", "Remote RN and LPN Jobs", "rn-and-lpn"),
    "nurse-practitioners": ("Nurse practitioners and other advanced practice nurses", "Remote Nurse Practitioner Jobs", "nurse-practitioner-and-advanced-practice"),
    "nursing-assistants": ("Nursing assistants and patient care technicians", "Remote Nursing Assistant Jobs", "nursing-assistant"),
}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
STATES = dict(p.split(":") for p in ("AL:Alabama,AK:Alaska,AZ:Arizona,AR:Arkansas,CA:California,CO:Colorado,CT:Connecticut,DE:Delaware,DC:District of Columbia,FL:Florida,GA:Georgia,HI:Hawaii,ID:Idaho,IL:Illinois,IN:Indiana,IA:Iowa,KS:Kansas,KY:Kentucky,LA:Louisiana,ME:Maine,MD:Maryland,MA:Massachusetts,MI:Michigan,MN:Minnesota,MS:Mississippi,MO:Missouri,MT:Montana,NE:Nebraska,NV:Nevada,NH:New Hampshire,NJ:New Jersey,NM:New Mexico,NY:New York,NC:North Carolina,ND:North Dakota,OH:Ohio,OK:Oklahoma,OR:Oregon,PA:Pennsylvania,RI:Rhode Island,SC:South Carolina,SD:South Dakota,TN:Tennessee,TX:Texas,UT:Utah,VT:Vermont,VA:Virginia,WA:Washington,WV:West Virginia,WI:Wisconsin,WY:Wyoming").split(","))


def text(value):
    return re.sub(r"\s+", " ", re.sub(r"\s*\u2014\s*", " - ", str(value or ""))).replace("|", ", ").replace("[", "(").replace("]", ")").replace("<", "").replace(">", "").strip()


def day(iso, year=True):
    return f"{MONTHS[int(iso[5:7]) - 1][:3]} {int(iso[8:10])}" + (f", {iso[:4]}" if year else "")


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def dollars(n):
    return f"${n:,.2f}".replace(".00", "")


def capital(name):
    return name[:1].upper() + name[1:]


def headed(name):
    """A kind of work as a title writes it: "Hospice Nurse"."""
    return re.sub(r"(?<![A-Za-z])(?!and |of )[a-z]", lambda m: m.group().upper(), name)


def pay(job):
    p = job["pay"]
    if not p:
        return ""
    return f"{dollars(p['low'])} an hour" if p["low"] == p["high"] else f"{dollars(p['low'])} to {dollars(p['high'])} an hour"


def where(job):
    """The posting's own place. One that names several states (boards write such lists in every order) reads as those states."""
    places = [x.strip() for p in job["places"] for x in text(p).split(";") if x.strip()]
    parts = [x.strip() for p in places for x in re.split(r"[,;]", p) if x.strip() and x.strip() not in ("United States", "USA", "US", "Remote")]
    named = list(dict.fromkeys(STATES.get(x, x) for x in parts))
    if len(named) > 1 and all(n in STATES.values() for n in named):
        return ", ".join(named) if len(named) <= 5 else f"{', '.join(named[:4])} and {len(named) - 4} more"
    # "Maryland, United States, Baltimore, MD, Frederick, MD": the state, then towns in it.
    places = [m[1] if (m := re.match(r"([A-Z][A-Za-z ]+), United States, .", p)) and m[1] in STATES.values() else p for p in places]
    places = [re.sub(r", (United States|USA|U\.S)$", "", p) for p in places]
    # "Remote, United States, Juneau, Alaska, ...": towns of every state under one word.
    if not places or re.match(r"Remote, United States, .", places[0]):
        return "Remote"
    return places[0] if len(places) == 1 else f"{places[0]} and {len(places) - 1} more"


def main():
    me = LISTS["remote"]
    link = lambda url: f"{url}{'&' if '?' in url else '?'}{me['tag']}"
    if SOURCE.startswith("http"):
        req = urllib.request.Request(SOURCE, headers={"User-Agent": "nursingjobsnow-public-list/1.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=90) as r:
            doc = json.load(r)
    else:
        with open(SOURCE) as f:
            doc = json.load(f)
    kinds = {k["kind"]: sorted(k["jobs"], key=lambda j: j["posted"], reverse=True) for k in doc["kinds"] if k["kind"] in KINDS}
    jobs = sorted((j for some in kinds.values() for j in some), key=lambda j: j["posted"], reverse=True)
    if len(jobs) < FEWEST:
        sys.exit(f"{len(jobs)} jobs read: keeping the last list")
    read = day(doc["read"])
    since = (dt.date.fromisoformat(doc["read"]) - dt.timedelta(days=NEW_DAYS)).isoformat()
    new = [j for j in jobs if j["posted"] >= since]
    paid = [j for j in jobs if j["pay"]]
    employers, states, works = {}, {}, {}
    for j in jobs:
        if j.get("specialty"):
            key, name = j["specialty"]["slug"], j["specialty"]["name"]
            # A short form alone (PMHNP) is said in full, the way half the people write it.
            works.setdefault((key, f"{key.replace('-', ' ')} ({name})" if name.isupper() and len(key) > len(name) + 4 else name), []).append(j)
        employers.setdefault((j["employer"], j["employer_slug"]), []).append(j)
        # A job open in most of the country belongs to no one state's page.
        if len(j["states"]) <= 12:
            for code in j["states"]:
                states.setdefault(STATES.get(code, code), []).append(j)
    ranked = lambda d: sorted(d.items(), key=lambda x: (-len(x[1]), str(x[0])))

    def rows(some, employer=True):
        out = ["| Job | Employer | Where, in the posting | Pay in the posting | Posted on |", "|---|---|---|---|---|"] if employer else ["| Job | Where, in the posting | Pay in the posting | Posted on |", "|---|---|---|---|"]
        for j in some:
            out.append(f"| [{text(j['title'])}]({link(j['url'])}) |{' ' + text(j['employer']) + ' |' if employer else ''} {where(j)} | {pay(j)} | {day(j['posted'], False)} |")
        return out

    written = {}

    def page(path, title, description, lines):
        # GitHub Pages makes the README the home page only when it carries no front matter.
        head = [] if path == "README.md" else ["---", f"title: {json.dumps(title)}", f"description: {json.dumps(description)}", "---", ""]
        written[path] = "\n".join([*head, f"# {title}", "", *lines, ""])

    license_line = "Remote is the employer's own word, and a few of these jobs still include visits to patients near your home, so read the posting. Most of these jobs still ask for an active license in the state your patients are in, or a compact (multistate) license, and many hire only people who live in the states the posting names."
    note = f"\"Posted on\" is the day the job went up, never a last day to apply. Every job here was open when we last read it, on {read}."
    back = "[All remote nursing jobs](../README.md)"

    def fit(some, employer=True, room=README_CHARS - 2_000):
        """The rows of these jobs, newest first, as many as an assistant reads to the end."""
        out = rows(some, employer)
        while sum(len(x) + 1 for x in out) > room:
            out.pop()
        return out if len(out) == len(some) + 2 else [*out, "", f"The newest {len(out) - 2} of {len(some)}: [data/jobs.json](../data/jobs.json) has them all."]

    pay_said = lambda some: f", {n} with the pay in the posting" if (n := sum(bool(j["pay"]) for j in some)) else ""
    for k, some in kinds.items():
        if len(some) >= OWN_PAGE:
            name, title, key = KINDS[k]
            page(f"work/{key}.md", title, f"{len(some)} remote jobs for {name[0].lower() + name[1:] if not name.startswith('RN') else name}, with the pay each one states. Updated every day.",
                 [f"**{len(some)} open{pay_said(some)}. Updated {read}.**", "", note, "", license_line, "", *fit(some), "", back])
    for (key, name), some in ranked(works):
        if len(some) >= OWN_PAGE:
            page(f"work/{key}.md", f"Remote {headed(name)} Jobs", f"{len(some)} remote {name} jobs in the US, with the pay each one states. Updated every day.",
                 [f"**{len(some)} open{pay_said(some)}. Updated {read}.** The title of the posting names the work.", "", note, "", license_line, "", *fit(some), "",
                  f"[{capital(name)} pay, state by state]({link(SITE + '/salaries/' + key)}) · {back}"])
    for name, some in ranked(states):
        if len(some) >= OWN_PAGE:
            page(f"states/{slug(name)}.md", f"Remote Nursing Jobs in {name}", f"{len(some)} remote nursing jobs whose posting names {name}, with the pay each one states. Updated every day.",
                 [f"**{len(some)} remote jobs for nurses whose posting names {name}. Updated {read}.**", "", note, "", license_line, "", *fit(some), "", back])
    for (name, key), some in ranked(employers):
        if len(some) >= OWN_PAGE:
            page(f"employers/{key}.md", f"{name} Remote Nursing Jobs", f"{len(some)} remote nursing jobs open at {name}, with the pay each one states. Updated every day.",
                 [f"**{len(some)} remote jobs for nurses open at {text(name)}. Updated {read}.** Each opens its posting, from {text(name)}'s own job board.", "", note, "", *fit(some, False), "", back])

    has = lambda kind, name: f"{kind}/{name}.md" in written
    # The ways into the list stand before its jobs, and the jobs fill what an assistant still reads.
    front = [f"Nursing jobs you can do from home, at US hospitals, health plans and care companies: telephone triage, case management, utilization review, virtual visits and more.", "",
             f"**{len(jobs)} open jobs at {len(employers)} employers, {len(paid)} with the pay in the posting. Updated {read}.** {len(new)} went up in the last seven days.", "",
             f"[NursingJobs.Now]({link(SITE + '/remote-healthcare-jobs')}) reads the employers' own job boards every night, and this list follows. A job leaves it when the employer takes it down.", "",
             f"> {note}", "", license_line, "",
             "Jump to: [by work](#by-work), [by state](#by-state), [by employer](#by-employer), " + ", ".join(f"[{KINDS[k][0]}](#{slug(KINDS[k][0])}) ({len(v)})" for k, v in kinds.items() if v), "",
             "## By work", "",
             ", ".join([f"[{KINDS[k][0]}](work/{KINDS[k][2]}.md) ({len(v)})" for k, v in kinds.items() if has("work", KINDS[k][2])]), "",
             ", ".join(f"[{capital(n)}](work/{key}.md) ({len(v)})" for (key, n), v in ranked(works) if has("work", key)), "",
             "## By state", "",
             ", ".join(f"[{n}](states/{slug(n)}.md) ({len(s)})" if has("states", slug(n)) else f"{n} ({len(s)})" for n, s in ranked(states)), "",
             "## By employer", "",
             ", ".join(f"[{text(n)}](employers/{key}.md) ({len(s)})" if has("employers", key) else f"{text(n)} ({len(s)})" for (n, key), s in ranked(employers)), "",
             "## Other work for nurses", "",
             f"- Checking medical answers written by AI, paid by the hour or the task: [what it is, what it pays and who hires]({link(SITE + '/remote-clinical-ai-jobs')})",
             f"- New graduate? Few remote jobs take one. [New grad nurse jobs and residencies, 2027](https://github.com/{OWNER}/2027-New-Grad-Nurse-Jobs)",
             f"- [Nurse hiring events and job fairs](https://github.com/{OWNER}/Nurse-Hiring-Events), many of them online",
             f"- Jobs on site, by state: [registered nurses](https://github.com/{OWNER}/Registered-Nurse-Jobs-2027), [nurse practitioners](https://github.com/{OWNER}/Nurse-Practitioner-Jobs-2027), [LPNs and LVNs](https://github.com/{OWNER}/LPN-LVN-Jobs-2027), [travel nurses](https://github.com/{OWNER}/Travel-Nurse-Jobs-2027)", "",
             "## Before you give anyone your details", "",
             "Apply only where the employer itself takes applications. No real employer asks you to pay for a job, to buy equipment with a check it sends you, or to interview only by text message.", "",
             "The same list as data: [data/jobs.json](data/jobs.json), free to reuse with credit (CC BY 4.0).", ""]

    def lead(some, each):
        """The newest of these jobs, at most `each` of one employer."""
        seen, out = {}, []
        for j in some:
            seen[j["employer_slug"]] = seen.get(j["employer_slug"], 0) + 1
            if seen[j["employer_slug"]] <= each:
                out.append(j)
        return out

    def tables(each):
        out = []
        for k, v in kinds.items():
            few = lead(v, each)
            if few:
                all_of = f" [All {len(v)}](work/{KINDS[k][2]}.md)." if len(few) < len(v) else ""
                out += [f"## {KINDS[k][0]}", "", f"The newest first{f', at most {each} of each employer' if all_of else ''}.{all_of}", "", *rows(few), ""]
        return out

    # As many of each employer as the page has room for, the same number each.
    room = README_CHARS - len("\n".join(front)) - 200
    each = max((n for n in range(1, 61) if len("\n".join(tables(n))) <= room), default=0)
    page("README.md", me["title"], "", front + (tables(each) if each else []))
    if len(written["README.md"]) > README_CHARS:
        sys.exit(f"the front page is {len(written['README.md'])} characters")

    base = f"https://{OWNER}.github.io/{me['repo']}/"
    written["data/jobs.json"] = json.dumps({"source": doc["source"], "read": doc["read"], "jobs": [{**j, "kind": k} for k, v in kinds.items() for j in v]}, indent=1, ensure_ascii=False) + "\n"
    written["data/pages.txt"] = "\n".join([base] + sorted(base + p[:-3] + ".html" for p in written if p.startswith(("work/", "states/", "employers/")))) + "\n"
    for folder in ("work", "states", "employers"):
        old = os.path.join(ROOT, folder)
        for name in os.listdir(old) if os.path.isdir(old) else []:
            if f"{folder}/{name}" not in written:
                os.remove(os.path.join(old, name))
    for path, body in written.items():
        full = os.path.join(ROOT, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(body)
    print(f"{len(jobs)} jobs, {len(new)} new, {sum(p.startswith('work/') for p in written)} work pages, {sum(p.startswith('states/') for p in written)} state pages, {sum(p.startswith('employers/') for p in written)} employer pages")


if __name__ == "__main__":
    main()
