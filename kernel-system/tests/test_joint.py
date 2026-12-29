#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Known answers and rejection tests for the kernel by module experiment."""
import copy
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from boundaries import TrialBuilds
import joint_build as build
from joint_study import BASE,KERNEL,DRIVER,JOINT,SYSTEMS,JOBS,SCORED,N
import joint_study as joint
from surface import digest,save,tag
import zramguest
import wide_replay


def table():
    out={}
    for k in SYSTEMS:
        optimized=k in (KERNEL,JOINT)
        edited=k in (DRIVER,JOINT)
        changes={}
        if edited:
            changes[build.SOURCE]="edited"
        if optimized:
            changes["fs/seq_file.c"]="report"
        x=str(optimized)
        modules={build.MODULE:dict(sha256=str(edited)),"other.ko":dict(sha256="unchanged")}
        out[k]=dict(config="same",release_sha="same",compiler="gcc",objects=8,
               image=x,elf=x,build_id=x,text=x,text_bytes=20,image_bytes=9,
               changed=sorted(changes),delta={"@build/x.c":x,**changes},
               index_hash=k,modules=modules)
    return out


def trials(phase,keys,amounts):
    def group(n):
        return {k:dict(build=k,mode="measure",plan="p",trial=phase+str(n)+k,
                    checks={"tree":"same"},accounting={j:dict(delta_sectors=12) for j in JOBS},
                    cases={j:dict(kernel=amounts[k],user=500) for j in ("noop",*JOBS)})
                for k in keys}
    return [group(n) for n in range(1,N+1)]


class Composition(unittest.TestCase):
    def test_binary_rectangle(self):
        meta=table()
        cells=build.verify_cells(meta)
        self.assertEqual(cells[JOINT]["image"],cells[KERNEL]["image"])
        self.assertEqual(cells[JOINT]["driver"],cells[DRIVER]["driver"])
        for field in ("config","compiler","image","elf","build_id","text","release_sha","changed","delta"):
            wrong=copy.deepcopy(meta)
            wrong[JOINT][field]="changed"
            with self.assertRaises(ValueError):
                build.verify_cells(wrong)
        for p in (build.MODULE,"other.ko"):
            wrong=copy.deepcopy(meta)
            wrong[JOINT]["modules"][p]["sha256"]="different"
            with self.assertRaises(ValueError):
                build.verify_cells(wrong)

    def test_index_binds_source_and_symbol_and_module(self):
        def artifact(c,d):
            return dict(compiled={"x.o":"x.c"},sources={"x.c":c,build.SOURCE:d},
                        symbols=[[c,"x.c",4,12,"t",""],[d,build.SOURCE,5,22,"t",build.MODULE]])
        joined=artifact("a","b")
        a=artifact("a","before")
        b=artifact("before","b")
        self.assertEqual(build.verify_index(joined,a,b),{"kernel":1,"modules":1})
        for field in ("sources","compiled","symbols"):
            broken=copy.deepcopy(joined)
            broken[field]=[] if field=="symbols" else {}
            with self.assertRaises(ValueError):
                build.verify_index(broken,a,b)

    def test_module_identity_selects_trial_with_shared_boot(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            rows=[]
            for k in (BASE,DRIVER):
                where=root/"builds"/k
                mods={}
                for n,p in zramguest.PATHS.items():
                    local=where/"modules"/p
                    local.parent.mkdir(parents=True,exist_ok=True)
                    local.write_text(k if n=="zram" else n)
                    mods[p]=dict(sha256=digest(local))
                save(where/"build.json",dict(image="boot",modules=mods))
                rows.append(dict(build=k,update=dict(image="boot",role="module" if k==DRIVER else "baseline")))
            machine=TrialBuilds(root,rows)
            event=dict(image="boot",suite="zram-ext4",build=DRIVER,
                       modules={n:mods[p]["sha256"] for n,p in zramguest.PATHS.items()})
            self.assertEqual(machine.labels(event),[DRIVER])
            self.assertEqual(machine.labels(dict(image="boot")),[BASE])
            for broken in ({"image":"elsewhere"},{"build":BASE},{"modules":{}},{"suite":"other"}):
                with self.assertRaises(ValueError):
                    machine.labels({**event,**broken})

    def test_replay_requires_every_module_and_diagnostic_fields(self):
        ref=table()[KERNEL]
        expected=wide_replay.expected(ref)
        self.assertEqual(expected["count"],2)
        mods={p:v["sha256"] for p,v in ref["modules"].items()}
        for bad in ({},{**mods,"extra":"?"},{**mods,"other.ko":"x"}):
            with self.assertRaises(ValueError):
                wide_replay.require_exact(ref,ref,bad)
        with self.assertRaises(ValueError):
            wide_replay.require_exact(ref,dict(ref,build_id="wrong"),mods)
        with self.assertRaises(ValueError):
            wide_replay.manifest(ROOT,[],JOINT,BASE)

    def test_replay_uses_accepted_flags_and_counts(self):
        f=dict(object="a",status="applied",arcs=8,functions=7,input="h",flags=["gcc"],missing=2)
        x=dict(object="a",status="applied",options=["-O2"])
        proof=wide_replay.decisions([f],[x])
        self.assertEqual(wide_replay.decisions([dict(f,reason="different path")],[x]),proof)
        for col in ("arcs","flags","missing","status","input"):
            self.assertNotEqual(wide_replay.decisions([{**f,col:None}],[x]),proof)
        with self.assertRaises(ValueError):
            wide_replay.decisions([f,f],[x])


class Prediction(unittest.TestCase):
    def setUp(self):
        self.measure={BASE:1000,KERNEL:900,DRIVER:980,JOINT:880}
        self.before=trials("pilot",(BASE,KERNEL),self.measure)
        self.groups=trials("test",SYSTEMS,self.measure)
        self.images={"original":dict(pages=1,entered=0,saved_steps=0),
                     "dense":dict(pages=1,entered=1,saved_steps=0),
                     "same":dict(pages=1,entered=1,saved_steps=1)}
        self.fields={k:dict(pages=4,entered=2,saved_steps=3) for k in SCORED}
        self.fit=dict(coefficients=[5,0,0],order=list(self.images),labels=[5,5,5])
        self.old=dict(cases={k:dict(kernel=dict(before=[1000]*N,after=[981]*N)) for k in SCORED})
        self.lock=joint.forecast(self.before,self.fit,self.fields,self.old)
        self.lock["protocol"]="p"

    def test_additive_instructions_and_abstention(self):
        result=joint.score(self.before,self.groups,self.lock)
        self.assertEqual(result["mae_pp"],dict(model=0.,kernel_only=2.,observed_driver=.1,zero=12.))
        self.assertEqual(result["groups"]["all"]["interaction"]["kernel"]["cost_pp"],0.)
        self.assertNotIn("ze_pack",self.lock["forecasts"]["model"])
        self.assertEqual(result["groups"]["all"]["pairs"]["combined"]["total"]["change_pp"],8.)
        self.assertEqual(result["groups"]["all"]["pairs"]["combined"]["kernel"]["lower"],N)
        self.assertEqual(len(joint.csv_rows(self.groups,self.lock).splitlines()),1+len(JOBS)*4*N)

    def test_dashboard_recalculates_each_contrast_and_interaction(self):
        from joint_panel import convert
        raw=joint.describe(self.groups,list(JOBS))
        v=convert(raw)
        self.assertEqual(v["kernel"]["before"],[5000]*N)
        self.assertAlmostEqual(v["kernel"]["cost_pct"],-12.)
        self.assertEqual(v["contrasts"]["kernel"]["kernel"]["after"],[4500]*N)
        raw["interaction"]["kernel"]["runs"][2]+=0.5
        with self.assertRaises(ValueError):
            convert(raw)
        raw=joint.describe(self.groups,list(JOBS))
        raw["pairs"]["kernel"]["kernel"]["after"][0]+=1
        with self.assertRaises(ValueError):
            convert(raw)

    def test_interaction_direction_and_driver_only_updates(self):
        groups=trials("test",SYSTEMS,{**self.measure,JOINT:892})
        result=joint.score(self.before,groups,self.lock)
        self.assertEqual(result["groups"]["all"]["interaction"]["kernel"]["cost_pp"],1.2)
        updated=joint.update(self.fit,self.images,self.fields,groups,result)
        self.assertEqual(updated["labels"][-4:],[2.]*4)
        self.assertEqual(updated["parent"],tag(self.fit))
        self.assertEqual(updated["observed"],tag(result))

    def test_reject_unmatched_changed_duplicate_or_leaking_trials(self):
        with self.assertRaises(ValueError):
            joint.forecast(self.groups,self.fit,self.fields,self.old)
        for field,value in (("trial",self.before[0][BASE]["trial"]),("build",DRIVER),("checks",{}),
                            ("mode","profile"),("plan","x")):
            b=copy.deepcopy(self.groups)
            b[0][JOINT][field]=value
            with self.assertRaises(ValueError):
                joint.score(self.before,b,self.lock)
        mutated=copy.deepcopy(self.before)
        mutated[0][KERNEL]["cases"][SCORED[0]]["kernel"]+=1
        with self.assertRaises(ValueError):
            joint.score(mutated,self.groups,self.lock)

    def test_orders_rotate_and_reject_duplicate_conditions(self):
        for items in (SYSTEMS,(BASE,KERNEL)):
            orders=[joint.positions(items,n+1) for n in range(len(items))]
            for position in range(len(items)):
                self.assertEqual({order[position] for order in orders},set(items))
        with self.assertRaises(ValueError):
            joint.positions((BASE,BASE),1)


if __name__=="__main__":
    unittest.main()
