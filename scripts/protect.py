#!/usr/bin/env python3
"""Opt-in first branch protection, only after exact main checks pass. No bypass."""
import argparse,json,subprocess,sys
REPO='Mishkaaass/cloud-native-platform'
REQUIRED=['Source and process tests','Helm and Terraform plan contracts','Secrets and IaC security','Real Kubernetes acceptance']

def api(path):
    return json.loads(subprocess.check_output(['gh','api',path],text=True))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--apply',action='store_true');a=p.parse_args()
    if api('user')['login']!='Mishkaaass':raise SystemExit('Wrong GitHub account')
    repo=api('repos/'+REPO)
    if repo['default_branch']!='main' or repo['archived']:raise SystemExit('Unexpected repository settings')
    existing=api('repos/'+REPO+'/rulesets')
    if existing:raise SystemExit('Existing rulesets detected; no change made')
    branch=api('repos/'+REPO+'/branches/main');sha=branch['commit']['sha']
    if branch['protected']:raise SystemExit('Main already protected; no change made')
    checks=api('repos/'+REPO+'/commits/'+sha+'/check-runs?per_page=100')['check_runs']
    names=REQUIRED+([] if repo['private'] else ['Argo CD GitOps reconciliation'])
    for name in names:
        candidates=[x for x in checks if x['name']==name and x['head_sha']==sha and x['app']['id']==15368]
        if not candidates or any(x['status']!='completed' or x['conclusion']!='success' for x in candidates):raise SystemExit(f'Blocking check has not passed: {name}')
    rule={'name':'Verified main only','target':'branch','enforcement':'active','bypass_actors':[],'conditions':{'ref_name':{'include':['~DEFAULT_BRANCH'],'exclude':[]}},'rules':[{'type':'deletion'},{'type':'non_fast_forward'},{'type':'pull_request','parameters':{'required_approving_review_count':0,'dismiss_stale_reviews_on_push':True,'require_code_owner_review':False,'require_last_push_approval':False,'required_review_thread_resolution':True,'allowed_merge_methods':['squash']}},{'type':'required_status_checks','parameters':{'strict_required_status_checks_policy':True,'do_not_enforce_on_create':False,'required_status_checks':[{'context':x,'integration_id':15368} for x in REQUIRED]}}]}
    print(json.dumps(rule,indent=2))
    if not a.apply:print('Read-only. Add --apply to enable these protections.');return
    if api('repos/'+REPO+'/branches/main')['commit']['sha']!=sha or api('repos/'+REPO+'/rulesets'):raise SystemExit('Repository changed; refusing to apply')
    subprocess.run(['gh','api','--method','POST','repos/'+REPO+'/rulesets','--input','-'],input=json.dumps(rule),text=True,check=True)
    print('Review live repository rulesets before merging. GitOps main-only gate remains a release prerequisite.')

if __name__=='__main__':main()
