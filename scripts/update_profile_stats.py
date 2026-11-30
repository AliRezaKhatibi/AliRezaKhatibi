#!/usr/bin/env python3
"""Refresh only the public activity summary and external card cache version.

No private metrics or synthetic rank. Keep previous values if required API calls fail.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import os
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from update_readme import OWNER, README, API_BASE, list_public_repositories, get_json, replace_section

def public_search(kind):
    params=urlencode({"q":f"author:{OWNER} is:{kind} is:public","per_page":1})
    payload=get_json(f"{API_BASE}/search/issues?{params}")
    if payload.get("incomplete_results") or not isinstance(payload.get("total_count"),int):
        raise ValueError("Incomplete GitHub public search")
    return payload["total_count"]

def public_contributions(now):
    token=os.environ.get("GITHUB_TOKEN")
    if not token:
        return None
    query="""query($login:String!,$from:DateTime!,$to:DateTime!){
      user(login:$login){contributionsCollection(from:$from,to:$to){
        totalCommitContributions totalRepositoriesWithContributedCommits
      }}
    }"""
    payload=json.dumps({"query":query,"variables":{"login":OWNER,"from":(now-timedelta(days=365)).isoformat(),"to":now.isoformat()}}).encode()
    request=Request(f"{API_BASE}/graphql",data=payload,headers={"Authorization":f"Bearer {token}","Content-Type":"application/json","User-Agent":"profile-stats-refresh/1.0"})
    try:
        with urlopen(request,timeout=25) as response:
            data=json.load(response)
        if data.get("errors"): return None
        result=data["data"]["user"]["contributionsCollection"]
        if not all(isinstance(result.get(k),int) for k in ("totalCommitContributions","totalRepositoriesWithContributedCommits")): return None
        return result
    except (HTTPError,URLError,KeyError,ValueError,TypeError):
        return None

def main():
    now=datetime.now(timezone.utc).replace(microsecond=0)
    repos=list_public_repositories()
    if not repos: raise ValueError("Empty public repository list")
    stars=sum(int(r["stargazers_count"]) for r in repos if not r.get("fork"))
    prs=public_search("pr")
    issues=public_search("issue")
    contributions=public_contributions(now)
    date=now.strftime("%Y-%m-%d")
    lines=[f'<p align="center"><b>Verified public activity · {date} (UTC)</b><br/>',
        f'<b>{stars:,}</b> stars on owned non-fork public repositories · <b>{prs:,}</b> public pull requests · <b>{issues:,}</b> public issues · <b>{len(repos):,}</b> public repositories (including forks)']
    if contributions is not None:
        lines.append(f'<br/><b>{contributions["totalCommitContributions"]:,}</b> commit contributions · <b>{contributions["totalRepositoriesWithContributedCommits"]:,}</b> repositories with commit contributions (last 365 days; public profile scope)')
    lines[-1]+="</p>"
    old=README.read_text(encoding="utf-8")
    new=replace_section(old,"VERIFIED_STATS","\n".join(lines))
    # Change cache key at most once per UTC day; rank remains the provider's value.
    new=re.sub(r'(https://github-readme-stats\.vercel\.app/api\?username='+re.escape(OWNER)+r'[^"]*?&v=)\d{8}',lambda m:m.group(1)+now.strftime("%Y%m%d"),new,count=1)
    if new!=old: README.write_text(new,encoding="utf-8")
    print("Verified public stats:",stars,prs,issues,len(repos),"contributions available:",contributions is not None)
if __name__=="__main__": main()
