"""Scan Git objects without printing matched credentials or blob contents."""
import re
import os
import subprocess

PATTERNS=[re.compile(rb'\b[0-9]{6,}:[A-Za-z0-9_-]{30,}\b'),
          re.compile(rb'\bgh[pousr]_[A-Za-z0-9]{20,}\b'),
          re.compile(rb'\bgithub_pat_[A-Za-z0-9_]{40,}\b'),
          re.compile(rb'(?i)(?:ODDS_API_KEY|TELEGRAM_BOT_TOKEN)\s*[=:]\s*[\x22\x27]?[A-Za-z0-9_-]{24,}')]


def main():
    objects=subprocess.check_output(['git','rev-list','--objects','--all']).splitlines()
    scanned=set();found=0
    for entry in objects:
        oid=entry.split(b' ',1)[0]
        if oid in scanned:continue
        scanned.add(oid)
        if subprocess.check_output(['git','cat-file','-t',oid]).strip()!=b'blob':continue
        size=int(subprocess.check_output(['git','cat-file','-s',oid]))
        if size>10*1024*1024:continue
        content=subprocess.check_output(['git','cat-file','blob',oid])
        known=[os.environ[k].encode() for k in ['ODDS_API_KEY','TELEGRAM_BOT_TOKEN'] if len(os.environ.get(k,''))>8]
        if any(p.search(content) for p in PATTERNS) or any(value in content for value in known):found+=1
    if found:raise SystemExit(f'Secret scan failed: {found} blobs require review; values omitted.')
    print(f'Secret patterns checked across {len(scanned)} Git objects; no matches.')


if __name__=='__main__':main()
