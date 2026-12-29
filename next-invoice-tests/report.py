"""Make traceable schedules for the renewal policy focused on open cases."""
import argparse
from pathlib import Path
from collections import Counter
from offline import csv_rows, save_csv, save_json, OLD

def build(root):
    folder=root/'renewal'
    steps=csv_rows(folder/'original_waiting_steps.csv')
    later=csv_rows(folder/'additional_lookups.csv')
    remaining=csv_rows(root/'remaining_cases.csv')
    oldrows=csv_rows(OLD/'first_queue_cases.csv')
    initial={int(x['branch_id']) for x in oldrows if x['confirmed_profile']!=''}
    wait=len(remaining)
    record_at={}
    known_at={g:0 for g in initial}
    branch_queries=[]
    schedule=[]
    total=0
    for row in steps:
        tick,profile=int(row["step"]),int(row["profile"])
        assert profile not in record_at
        record_at[profile]=tick
        ids=list(map(int,row['branch_ids'].split()))
        assert len(ids)==16
        for g in ids:
            assert g not in known_at
            known_at[g]=tick
            branch_queries.append(dict(step=tick,phase="suite",branch_id=g))
        count=int(row['original_remainder_answered'])
        schedule.append(dict(step=tick,family=row['family'],size_px=row['px'],amounts='ABCD',
                             branch_lookups=len(ids),new_original_cases=count-total,
                             total_original_cases=count,original_still_open=wait-count,
                             earlier_cases_reconfirmed=int(row["previous_reconfirmed"]),
                             branches=row["branch_ids"]))
        total=count
    for row in later:
        tick=24+int(row["group_of_16"])
        g=int(row['branch_id'])
        assert g not in known_at
        known_at[g]=tick
        branch_queries.append(dict(step=tick,phase="inventory only",branch_id=g))
    by_step=Counter()
    audit=[]
    for item in remaining:
        g=int(item['branch_id'])
        if item["path"]=="local evidence":
            audit.append(dict(case_id=item['case_id'],branch_id=g,required=item['needs'],
                              outcome="local evidence",profile="",test_step="",inventory_step="",
                              ready_step="",layout=""))
            continue
        profile=int(item["confirmed_profile_after_lookup"])
        k=known_at[g]
        t=record_at[profile]
        at=max(k,t)
        by_step[at]+=1
        outcome="verified scope" if at<=24 else "needs extra lookup"
        audit.append(dict(case_id=item['case_id'],branch_id=g,required=item['needs'],
                          outcome=outcome,profile=profile,test_step=t,inventory_step=k,ready_step=at,
                          layout=item["audit_layout_only"]))
    assert all(by_step[r['step']]==r["new_original_cases"] for r in schedule)
    assert len(audit)==8248 and sum(by_step.values())==7748
    for t in range(25,37):
        ids=[r["branch_id"] for r in branch_queries if r["step"]==t]
        count=by_step[t]
        total+=count
        schedule.append(dict(step=t,family="Inventory only",size_px="",amounts="",
                     branch_lookups=len(ids),new_original_cases=count,total_original_cases=total,
                     original_still_open=wait-total,earlier_cases_reconfirmed=1752,
                     branches=' '.join(map(str,ids))))
    assert total==7748 and sum(r["branch_lookups"] for r in schedule)==571
    save_csv(folder/"next_test_order.csv",schedule)
    save_csv(folder/"lookup_requests.csv",branch_queries)
    save_csv(folder/"case_trace.csv",audit)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    build(p.parse_args().root)
