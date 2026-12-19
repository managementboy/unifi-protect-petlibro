"""Compare public upstream metadata with reviewed versions. Never run upstream code here."""

import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess

CAMERA = "tannerln7/go2rtc"
CORE = "AlexxIT/go2rtc"
DECODER = "FFmpeg/FFmpeg"
# Reference projects have no stable GitHub releases. Track their default branches.
REFERENCES = {
    "mkaand/go2rtc": "535f9cb101fe4d09a253f1538bc1f13ee1014241",
    "tannerln7/Petlibro-Home-Assistant": "f698bee707d9e3c4b56b1ab76cce903766c9e599",
}
CORE_RELEASE = "v1.11.0"
DECODER_TAGS = ("n7.0.3", "n9.1")
SHA = re.compile("[0-9a-f]{40}")
TAG = re.compile(r"v([0-9]+\.[0-9]+\.[0-9]+)-petlibro\.[0-9]+")
WEEK = dt.timedelta(days=7)


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", path], timeout=45))


def pin():
    return re.search(r"^revision=([0-9a-f]{40})$", Path("build.sh").read_text(), re.M)[1]


def camera_release(release, head, current, now):
    tag = release["tag_name"]
    if not TAG.fullmatch(tag) or not SHA.fullmatch(head) or release["prerelease"] or release["draft"]:
        raise ValueError("Check the Petlibro release format and status")
    if head == current:
        return "current"
    published = dt.datetime.fromisoformat(release["published_at"].replace("Z", "+00:00"))
    return "ready" if now - published >= WEEK else "waiting"


def decoder_tags(tags):
    versions = {tuple(map(int, tag[1:].split("."))): tag for tag in tags
                if re.fullmatch(r"n[0-9]+\.[0-9]+(?:\.[0-9]+)?", tag)}
    # Watch the prototype line even when newer major releases exist.
    return versions[max(v for v in versions if v[:2] == (7, 0))], versions[max(versions)]


def report():
    notes, alerts = [], []
    candidate = ""
    for repo in (CAMERA, CORE, DECODER, *REFERENCES):
        try:
            for advisory in api(f"repos/{repo}/security-advisories?per_page=100"):
                if not advisory["withdrawn_at"]:
                    code = advisory["ghsa_id"]
                    if not re.fullmatch(r"GHSA-[a-z0-9-]+", code):
                        raise ValueError("Unexpected advisory ID")
                    alerts.append(f"Security review for {repo} [{code}](https://github.com/{repo}/security/advisories/{code})")
        except (ValueError, KeyError, subprocess.SubprocessError):
            alerts.append(f"Could not check advisories for {repo}")

    for repo in (CAMERA, CORE, DECODER, *REFERENCES):
        try:
            url = f"https://github.com/{repo}"
            if repo in REFERENCES:
                head = api(f"repos/{repo}/commits/HEAD")["sha"]
                if not SHA.fullmatch(head):
                    raise ValueError("Invalid commit")
                changed = head != REFERENCES[repo]
                line = f"[{repo} at {head[:10]}]({url}/commit/{head})"
            elif repo == DECODER:
                tags = decoder_tags(t["name"] for t in api(f"repos/{repo}/tags?per_page=100"))
                changed = tags != DECODER_TAGS
                line = f"[FFmpeg tags {', '.join(tags)}]({url}/tags)"
            else:
                release = api(f"repos/{repo}/releases/latest")
                tag = release["tag_name"]
                if not re.fullmatch(r"v[0-9A-Za-z.-]+", tag):
                    raise ValueError("Invalid tag")
                line = f"[{repo} {tag}]({url}/releases/tag/{tag})"
                if repo == CAMERA:
                    head = api(f"repos/{repo}/commits/{tag}")["sha"]
                    state = camera_release(release, head, pin(), dt.datetime.now(dt.timezone.utc))
                    line += f" ({state}, {head[:10]})"
                    changed = state != "current"
                    if state == "ready":
                        candidate = head
                else:
                    changed = tag != CORE_RELEASE
            (alerts if changed else notes).append(line)
        except (ValueError, KeyError, subprocess.SubprocessError):
            alerts.append(f"Could not check releases or commits for {repo}")
    return alerts, notes, candidate


if __name__ == "__main__":
    alerts, notes, candidate = report()
    summary = "## Upstream review\n\n" + "\n".join(
        [f"- Review {item}" for item in alerts] + [f"- Checked {item}" for item in notes])
    print(summary)
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
            print(summary, file=out)
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print(f"candidate={candidate}", file=out)
            print(f"review={int(bool(alerts))}", file=out)
    elif alerts:
        raise SystemExit(1)
