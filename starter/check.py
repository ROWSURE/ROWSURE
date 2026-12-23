"""Python 3.11+. No packages, data downloads, model calls or untrusted inputs."""
from dataclasses import replace as change
from collections import Counter
from itertools import product
from math import ceil, log
from policy import Evidence, Slot, decide

a = Slot("p1/t1/r2/c1","12000","12000","INR","semester",supported=True)
b = change(a,address="p1/t1/r2/c2")
A,B = a.address,b.address
one = Evidence((a,),((A,),),"12000",(A,),"specific",True,True,False,False,False)
both = change(one,slots=(a,b),worlds=((A,),(B,)),primary_addresses=(A,B),mode="common")
absent = change(one,slots=(),worlds=(),primary=None,primary_addresses=(),dual_absence=True)
tests = [
 ("single",one,"ACCEPT"),
 ("common",both,"ACCEPT"),
 ("wrong source",change(one,primary_addresses=(B,)),"REVIEW"),
 ("specific role unresolved",change(both,mode="specific"),"REVIEW"),
 ("distinct",change(both,slots=(a,change(b,patram="15000",witness="15000"))),"REVIEW"),
 ("different period",change(both,slots=(a,change(b,period="year"))),"REVIEW"),
 ("missing witness",change(one,slots=(change(a,witness=None),)),"REVIEW"),
 ("same digested number different unit",change(one,slots=(change(a,unit="USD"),)),"REVIEW"),
 ("duplicate",change(both,slots=(a,a)),"REVIEW"),
 ("no address",change(one,worlds=((),)),"REVIEW"),
 ("open",change(both,complete=False),"REVIEW"),
 ("conflict",change(one,hard_conflict=True),"REVIEW"),
 ("unclear note",change(one,clear_scope=False),"REVIEW"),
 ("real absence fixture",absent,"ABSTAIN"),
 ("fault precedes absence",change(absent,fault=True),"REVIEW"),
 ("false absence evidence",change(one,dual_absence=True),"REVIEW"),
 ("unknown branch",change(both,worlds=((A,),(B,),())),"REVIEW"),
 ("missing slot",change(both,slots=(a,)),"REVIEW"),
 ("overflow",change(one,worlds=((A,),)*33),"REVIEW"),
 ("model refusal",change(one,primary=None),"REVIEW"),
 ("grouping outside toy grammar",change(one,primary="12,000"),"REVIEW"),
 ("no release on missing primary source",change(both,primary_addresses=(A,)),"REVIEW"),
 ("address check missing",change(one,slots=(change(a,supported=False),)),"REVIEW")
]

def run():
    for name,e,expected in tests:
        out=decide(e)
        assert out.status==expected and (out.value is not None)==(expected=="ACCEPT"),name
    print("Mechanics only. Handwritten assertions passed:",len(tests))
    # Factorial check of six independent fixture switches. This mix is not a prevalence model.
    counts=Counter()
    for shared,other,complete,scope,ok,match in product((False,True),repeat=6):
        value="13000" if other else "12000"
        right=change(b,patram=value,witness=value if match else None,supported=ok)
        e=change(both,mode="common" if shared else "specific",slots=(a,right),
                 complete=complete,clear_scope=scope)
        y=decide(e)
        assert (y.status=="ACCEPT")==bool(shared and not other and complete and scope and ok and match)
        assert decide(e,allow_common=False).status=="REVIEW"
        counts[y.status]+=1
    print("Two-address truth table:",dict(counts))
    # A single-row gate and this gate both fail if both paths see the SAME wrong digit.
    wrong=change(one,primary="17000",slots=(change(a,patram="17000",witness="17000"),))
    assert decide(wrong).value=="17000"
    # Both upstream paths silently omit a different third value. 'complete' is now a lie.
    assert decide(change(one,mode="common")).status=="REVIEW"
    omitted=both
    assert decide(omitted).status=="ACCEPT"
    print("Known unsafe fixtures reproduced: shared digit error and undetected missing rival")
    for r in (.05,.02,.01):
        n=ceil(log(.05)/log(1-r))
        print(f"Zero events, fixed independent accepted sample, target {r:.0%}: {n}")
    print("35 independent accepts, zero errors, upper 95%:",format(1-.05**(1/35),".2%"))

if __name__=="__main__":
    run()
