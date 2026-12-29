#!/usr/bin/env python3
"""Rebuilds the public list of remote nursing jobs in the US from the file NursingJobs.Now publishes: README.md, one page per
state and per employer with several, and the same rows as data. Standard library only.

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
KINDS = {
    "nurses": ("RNs and LPNs", "rn"),
    "nurse-practitioners": ("Nurse practitioners and other advanced practice nurses", "np"),
    "nursing-assistants": ("Nursing assistants and patient care technicians", "cna"),
}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
STATES = dict(p.split(":") for p in ("AL:Alabama,AK:Alaska,AZ:Arizona,AR:Arkansas,CA:California,CO:Colorado,CT:Connecticut,DE:Delaware,DC:District of Columbia,FL:Florida,GA:Georgia,HI:Hawaii,ID:Idaho,IL:Illinois,IN:Indiana,IA:Iowa,KS:Kansas,KY:Kentucky,LA:Louisiana,ME:Maine,MD:Maryland,MA:Massachusetts,MI:Michigan,MN:Minnesota,MS:Mississippi,MO:Missouri,MT:Montana,NE:Nebraska,NV:Nevada,NH:New Hampshire,NJ:New Jersey,NM:New Mexico,NY:New York,NC:North Carolina,ND:North Dakota,OH:Ohio,OK:Oklahoma,OR:Oregon,PA:Pennsylvania,RI:Rhode Island,SC:South Carolina,SD:South Dakota,TN:Tennessee,TX:Texas,UT:Utah,VT:Vermont,VA:Virginia,WA:Washington,WV:West Virginia,WI:Wisconsin,WY:Wyoming").split(","))


def text(value):
    return re.sub(r"\s+", " ", str(value or "")).replace("|", ", ").replace("[", "(").replace("]", ")").replace("<", "").replace(">", "").strip()


def day(iso, year=True):
    return f"{MONTHS[int(iso[5:7]) - 1][:3]} {int(iso[8:10])}" + (f", {iso[:4]}" if year else "")


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def dollars(n):
    return f"${n:,.2f}".replace(".00", "")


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
    employers, states = {}, {}
    for j in jobs:
        employers.setdefault((j["employer"], j["employer_slug"]), []).append(j)
        # A job open in most of the country belongs to no one state's page.
        if len(j["states"]) <= 12:
            for code in j["states"]:
                states.setdefault(STATES.get(code, code), []).append(j)
    ranked = lambda d: sorted(d.items(), key=lambda x: (-len(x[1]), str(x[0])))

    def rows(some, employer=True):
        out = ["| Job | Employer | Where, in the posting | Pay in the posting | Posted |", "|---|---|---|---|---|"] if employer else ["| Job | Where, in the posting | Pay in the posting | Posted |", "|---|---|---|---|"]
        for j in some:
            out.append(f"| [{text(j['title'])}]({link(j['url'])}) |{' ' + text(j['employer']) + ' |' if employer else ''} {where(j)} | {pay(j)} | {day(j['posted'], False)} |")
        return out

    written = {}

    def page(path, title, description, lines):
        # GitHub Pages makes the README the home page only when it carries no front matter.
        head = [] if path == "README.md" else ["---", f"title: {json.dumps(title)}", f"description: {json.dumps(description)}", "---", ""]
        written[path] = "\n".join([*head, f"# {title}", "", *lines, ""])

    license_line = "Remote is the employer's own word, and a few of these jobs still include visits to patients near your home, so read the posting. Most of these jobs still ask for an active license in the state your patients are in, or a compact (multistate) license, and many hire only people who live in the states the posting names."
    for name, some in ranked(states):
        if len(some) >= OWN_PAGE:
            page(f"states/{slug(name)}.md", f"Remote Nursing Jobs in {name}", f"{len(some)} remote nursing jobs whose posting names {name}, with the pay each one states. Updated every day.",
                 [f"**{len(some)} remote jobs for nurses whose posting names {name}. Updated {read}.**", "", license_line, "", *rows(some), "", "[All remote nursing jobs](../README.md)"])
    for (name, key), some in ranked(employers):
        if len(some) >= OWN_PAGE:
            page(f"employers/{key}.md", f"{name} Remote Nursing Jobs", f"{len(some)} remote nursing jobs open at {name}, with the pay each one states. Updated every day.",
                 [f"**{len(some)} remote jobs for nurses open at {text(name)}. Updated {read}.** Each opens its posting, from {text(name)}'s own job board.", "", *rows(some, False), "", "[All remote nursing jobs](../README.md)"])

    has = lambda kind, name: f"{kind}/{name}.md" in written
    page("README.md", me["title"], "",
         [f"Nursing jobs you can do from home, at US hospitals, health plans and care companies: telephone triage, case management, utilization review, virtual visits and more.", "",
          f"**{len(jobs)} open jobs at {len(employers)} employers, {len(paid)} with the pay in the posting. Updated {read}.**", "",
          f"[NursingJobs.Now]({link(SITE + '/remote-healthcare-jobs')}) reads the employers' own job boards every night, and this list follows. A job leaves it when the employer takes it down.", "",
          f"> {license_line}", "",
          "Jump to: " + ", ".join([f"[new this week](#new-this-week) ({len(new)})"] + [f"[{KINDS[k][0]}](#{slug(KINDS[k][0])}) ({len(v)})" for k, v in kinds.items() if v] + ["[by state](#by-state)", "[by employer](#by-employer)"]), "",
          "## New this week", "", *(rows(new) if new else ["Nothing new in the last seven days."]), "",
          *[line for k, v in kinds.items() if v for line in (f"## {KINDS[k][0]}", "", *rows(v), "")],
          "## By state", "",
          ", ".join(f"[{n}](states/{slug(n)}.md) ({len(s)})" if has("states", slug(n)) else f"{n} ({len(s)})" for n, s in ranked(states)), "",
          "## By employer", "",
          ", ".join(f"[{text(n)}](employers/{key}.md) ({len(s)})" if has("employers", key) else f"{text(n)} ({len(s)})" for (n, key), s in ranked(employers)), "",
          "## Other remote work for nurses", "",
          f"- Checking medical answers written by AI, paid by the hour or the task: [what it is, what it pays and who hires]({link(SITE + '/remote-clinical-ai-jobs')})",
          f"- New graduate? Few remote jobs take one. [New grad nurse jobs and residencies, 2027](https://github.com/{OWNER}/2027-New-Grad-Nurse-Jobs)",
          f"- [Nurse hiring events and job fairs](https://github.com/{OWNER}/Nurse-Hiring-Events), many of them online", "",
          "## Before you give anyone your details", "",
          "Apply only where the employer itself takes applications. No real employer asks you to pay for a job, to buy equipment with a check it sends you, or to interview only by text message.", "",
          "The same list as data: [data/jobs.json](data/jobs.json), free to reuse with credit (CC BY 4.0)."])

    base = f"https://{OWNER}.github.io/{me['repo']}/"
    written["data/jobs.json"] = json.dumps({"source": doc["source"], "read": doc["read"], "jobs": [{**j, "kind": k} for k, v in kinds.items() for j in v]}, indent=1, ensure_ascii=False) + "\n"
    written["data/pages.txt"] = "\n".join([base] + sorted(base + p[:-3] + ".html" for p in written if p.startswith(("states/", "employers/")))) + "\n"
    for folder in ("states", "employers"):
        old = os.path.join(ROOT, folder)
        for name in os.listdir(old) if os.path.isdir(old) else []:
            if f"{folder}/{name}" not in written:
                os.remove(os.path.join(old, name))
    for path, body in written.items():
        full = os.path.join(ROOT, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(body)
    print(f"{len(jobs)} jobs, {len(new)} new, {sum(p.startswith('states/') for p in written)} state pages, {sum(p.startswith('employers/') for p in written)} employer pages")


if __name__ == "__main__":
    main()
