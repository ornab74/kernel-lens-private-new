#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Properties of the masked source learner, compiler graph and panel union."""
from collections import Counter
from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from deps import settings,verify
from pathbook import learn,predict,unique
from provenance import write_gz,load_gz
from reach import columns,PANELS
from surface import read,save,tag
from learn import ledger


class SourceLearningTests(unittest.TestCase):
    @staticmethod
    def row(name,path,size=40,module="",binding="g"):
        return [name,path,100,size,binding,module]

    def test_drop_ambiguous_names_per_module(self):
        r=self.row
        f,y=unique([r("a","init/x.c"),r("a","init/y.c"),r("a","fs/z.c",module="fs/test.ko"),
                    r("b",""),r("c","fs/a.c")])
        self.assertNotIn(("","a"),f)
        self.assertIn(("","b"),f)
        self.assertNotIn(("","b"),y)
        self.assertEqual(y[("fs/test.ko","a")],"fs/z.c")
        self.assertEqual(len(y),2)

    def test_disagreement_and_domain_priority(self):
        old={("arm64","A",20,"g","one.c"):3,("arm64","A",20,"g","two.c"):2}
        self.assertEqual(predict(old,"arm64","A",20,"g"),(None,"conflict",5))
        old["x86_64","X",40,"l","three.c"]=1
        self.assertEqual(predict(old,"x86_64","Y",20,"g"),("three.c","other_config",1))
        self.assertEqual(predict(None,"x86_64","X",40,"l"),(None,"new",0))

    def test_labels_hidden_then_learned(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            rows=[]
            for i,(file,size) in enumerate([("a.c",12),("b.c",24),("b.c",24)]):
                key="build"+str(i)
                data=dict(symbols=[self.row("f",file,size)])
                idx=tag(data)
                info=dict(config="cfg",image="image"+key,changed=[file],functions=1,index_hash=idx)
                save(root/"builds"/key/"build.json",info)
                write_gz(root/"builds"/key/"index.json.gz",data)
                rows.append(dict(build=key,hash=key,previous=rows[-1]["hash"] if rows else None,
                                 update=dict(index=idx,image=info["image"])))
            scores=learn(rows,root,quiet=True)
            self.assertEqual(scores[0]["scores"]["all"]["abstained"],1)
            self.assertEqual(scores[1]["scores"]["edited"]["errors"],1)
            self.assertEqual(scores[2]["scores"]["all"]["correct"],1)
            prior=scores[1]["predictions"]
            # Replacing only a hidden path changes the label but not that build's forecast.
            with TemporaryDirectory() as other:
                alt=Path(other)
                import shutil
                shutil.copytree(root/"builds",alt/"builds")
                delta=dict(symbols=[self.row("f","c.c",24)])
                rows[1]["update"]["index"]=tag(delta)
                write_gz(alt/"builds/build1/index.json.gz",delta)
                self.assertEqual(learn(rows[:2],alt,quiet=True)[1]["predictions"],prior)

    def test_update_log_reconstructs_labels(self):
        labels={}
        for item in ledger(ROOT):
            key=item["build"]
            delta=load_gz(ROOT/"models/locations"/(key+".json.gz"))
            self.assertEqual(delta["ledger"],item["hash"])
            self.assertEqual(delta["parent"],item["previous"])
            for i in delta["removed"]:
                labels.pop(tuple(i))
            for mod,name,size,binding,path in delta["changed"]:
                labels[mod,name]=(size,binding,path)
            table=load_gz(ROOT/"builds"/key/"index.json.gz")
            x,y=unique(table["symbols"])
            current={i:(*x[i],p) for i,p in y.items()}
            self.assertEqual(labels,current)
            z=read(ROOT/"analysis/locations"/(key+".json"))
            s=z["scores"]["all"]
            self.assertEqual(s["resolved"]+z["no_target"]+z["duplicate_records"],z["rows"])
            self.assertEqual(s["guessed"]+s["abstained"],s["resolved"])
            self.assertEqual(s["guessed"],s["correct"]+len(z["wrong_paths"]))
            del table,x,y,current

    def test_dependency_and_config(self):
        m,g=verify(ROOT,"stack")
        consumers=g["readers"][g["paths"]["include/linux/mm.h"]]
        self.assertIn("mm/filemap.o",[g["objects"][i] for i in consumers])
        self.assertIn("mm/filemap.c",[g["sources"][i] for i in consumers])
        self.assertNotIn("arch/m68k/kernel/setup.c",g["paths"])
        self.assertGreater(m["edges"],m["units"])
        with TemporaryDirectory() as tmp:
            f=Path(tmp)/".config"
            f.write_text('CONFIG_A=y\nCONFIG_D=m\n# CONFIG_F is not set\nCONFIG_Q="a=b"\n')
            self.assertEqual(settings(f),dict(CONFIG_A="y",CONFIG_D="m",CONFIG_F="n",CONFIG_Q='"a=b"'))

    def test_relative_primary_source_and_mismatched_record(self):
        from index import built_sources
        from deps import collect
        with TemporaryDirectory() as tmp:
            src=Path(tmp)/"src"
            obj=Path(tmp)/"out"
            (src/"arch/port/hyp").mkdir(parents=True)
            (src/"lib").mkdir()
            (src/"lib/shared.c").touch()
            (src/"lib/unrelated.c").touch()
            obj.mkdir()
            (obj/"shared.o").touch()
            declaration=f"source_shared.o := {src}/arch/port/hyp/../../../lib/"
            command=obj/".shared.o.cmd"
            command.write_text(declaration+"shared.c\n")
            compiled=built_sources(src,obj)
            self.assertEqual(compiled,{"shared.o":"lib/shared.c"})
            graph,_=collect(src,obj,compiled,{"lib/shared.c"})
            self.assertEqual(graph["sources"],["lib/shared.c"])
            self.assertEqual(list(graph["paths"]),["lib/shared.c"])
            command.write_text(declaration+"unrelated.c\n")
            with self.assertRaisesRegex(ValueError,"compiler input mismatch"):
                collect(src,obj,compiled,{"lib/shared.c"})

    def test_union_identities_and_order(self):
        # Same hits on several panels must never be added as if independent.
        m=columns(Counter({0:7,1:5,3:2,16:2,31:3,10:4}))
        self.assertEqual(m["measurable"],23)
        self.assertEqual(m["union"],16)
        self.assertEqual(m["new_main"],10)
        self.assertEqual(m["new_devices"],4)
        self.assertEqual(m["new_applications"],2)
        self.assertGreater(sum(m[k] for k in PANELS),m["union"])
        self.assertEqual(sum(m["new_"+k] for k in PANELS),m["union"])


class FirstSeenTests(unittest.TestCase):
    def fixture(self):
        from neighbors import propose
        attrs={("",n):(8,"g") for n in ("left","new","right")}
        anchors={("",n):{("x86_64","config",8,"g","file.c"):1} for n in ("left","right")}
        return propose,attrs,anchors

    def test_known_neighbors_only(self):
        propose,attrs,history=self.fixture()
        estimates=propose(attrs,[[0,1,2]],history,{},"x86_64","config")
        self.assertEqual(estimates,{1:["file.c","neighbors",0,2,"file.c",None]})
        self.assertEqual(propose(attrs,[[0,1],[2]],history,{},"x86_64","config")[1][0],None)
        self.assertEqual(propose(attrs,[[0,1,-4]],history,{},"x86_64","config")[1][0],None)
        self.assertEqual(propose(attrs,[[0,1,-1,-1,2]],history,{},"x86_64","config",1)[1][0],None)
        # An unlabelled function cannot endorse its unlabelled neighbor.
        bigger={**attrs,("","unseen"):(8,"g")}
        both=propose(bigger,[[0,1,3,2]],history,{},"x86_64","config",1)
        self.assertTrue(all(row[0] is None for row in both.values()))

    def test_clone_conflict_and_order(self):
        from neighbors import stem
        propose,attrs,history=self.fixture()
        self.assertEqual(stem("counter.part.0.constprop.1.cold"),"counter")
        self.assertEqual(stem("counter_driver"),"counter_driver")
        names={("","new"):{"different.h"}}
        self.assertEqual(propose(attrs,[[0,1,2]],history,names,"x86_64","config")[1][:2],[None,"conflict"])
        self.assertEqual(propose(attrs,[[0,1,2]],history,{("","new"):{"file.c"}},"x86_64","config")[1][:2],["file.c","both"])
        with self.assertRaises(ValueError):
            propose(attrs,[[0,1,2,2]],history,{},"x86_64","config")
        with self.assertRaises(ValueError):
            propose(attrs,[[0,1]],history,{},"x86_64","config")

    def test_module_boundaries(self):
        propose,attrs,history=self.fixture()
        attrs[("another.ko","z")]=(8,"g")
        with self.assertRaises(ValueError):
            propose(attrs,[[0,1,2,3]],history,{},"x86_64","config")

    def test_filter_learns_only_after_prediction(self):
        from reliability import Filter,local_path
        self.assertFalse(local_path("arch/x86/mm/pat.c","arm64"))
        self.assertFalse(local_path("@build/generated.c","x86_64"))
        self.assertTrue(local_path("fs/seq_file.c","arm64"))
        self.assertTrue(local_path("arch/riscv/mm/init.c","riscv64"))
        self.assertFalse(local_path("arch/riscv/mm/init.c","arm64"))
        self.assertFalse(local_path("arch/arm64/mm/init.c","riscv64"))
        self.assertFalse(local_path("arch/x86/mm/init.c","riscv64"))
        f=Filter(read(ROOT/"config/location-policy.json"))
        entry={"build":"sample","hash":"123"}
        labels=[("",str(i)) for i in range(60)]
        truth={n:"file.c" for n in labels}
        choices={i:["file.c","family"] for i in range(60)}
        a=f.evaluate(entry,"x86_64",labels,choices,truth)
        self.assertEqual(a["offered"],0)
        b=f.evaluate(entry,"x86_64",labels,choices,{k:"other.c" for k in labels})
        self.assertEqual(b["offered"],60)
        self.assertEqual(b["errors"],60)
        c=f.evaluate(entry,"x86_64",labels,choices,truth)
        self.assertEqual(c["offered"],0)
        self.assertIn("recent error",c["prior"]["family"]["reasons"])
        self.assertEqual(c["prior"]["neighbors"]["total"],0)

    def test_replay_reconciles_scores(self):
        for path in (ROOT/"analysis/reliability").glob("*.json"):
            r=read(path)
            orig=read(ROOT/"analysis/neighbors"/path.name)["scores"]["combined"]
            self.assertEqual(r["errors"]+r["wrong_withheld"],orig["errors"])
            self.assertEqual(r["correct"]+r["correct_withheld"],orig["correct"])
            self.assertEqual(r["tested"],r["correct"]+r["errors"]+r["abstained"])


class ControlTests(unittest.TestCase):
    def test_factorial_sign_and_order(self):
        from components import interaction
        from numpy.testing import assert_allclose
        # Four independent counts per group. In group one the separate
        # savings sum to 30 and actual savings are 25, or +5 points of cost.
        cells=dict(base=[100,200],source=[90,180],compiler=[80,160],change=[75,136])
        assert_allclose(interaction(cells),[5.0,-2.0])
        with self.assertRaises(ValueError):
            interaction(dict(cells,source=[90]))
        with self.assertRaises(ValueError):
            interaction(dict(cells,base=[0,200]))

    def test_reject_shifted_measurement_boundaries(self):
        from run import check_interval
        from boundaries import inspect
        check_interval("noop",dict(kernel=772000,user=264101,virtual_ns=2072200))
        with self.assertRaises(ValueError):
            check_interval("noop",dict(kernel=10000,user=950000,virtual_ns=2040000))
        with self.assertRaises(ValueError):
            check_interval("kbuild",dict(kernel=2100000,user=210000,virtual_ns=24000000000))
        with self.assertRaises(ValueError):
            check_interval("kbuild",dict(kernel=200000000,user=1600000000,virtual_ns=2400000))
        original=ROOT/"rejected/marker-intervals-01/p02-base/trial.json"
        if original.is_file():
            with self.assertRaisesRegex(ValueError,"expected control"):
                inspect(original)
            inspect(original.parent.parent/"p02-locality/trial.json")

    @unittest.skipUnless((ROOT/"rejected/formatter-g05-marker-01").is_dir(),"original failed attempt outside this lab")
    def test_formatter_rejection_requires_the_same_forecast_and_new_guests(self):
        from boundaries import formatter_exclusion
        from shutil import copytree
        group=ROOT/"rejected/formatter-g05-marker-01"
        outcome=formatter_exclusion(ROOT,group,{})
        self.assertEqual((outcome["group"],outcome["excluded"],outcome["scheduled"]),(5,4,5))
        self.assertEqual(outcome["reasons"],[["group-05-base","marker interval does not contain the expected control"]])
        with self.assertRaisesRegex(ValueError,"replacement group incomplete"):
            formatter_exclusion(ROOT,group,{},strict=True)
        with self.assertRaisesRegex(ValueError,"reused"):
            formatter_exclusion(ROOT,group,{"elsewhere":read(group/"group-05-pairwrite/trial.json")})
        with TemporaryDirectory() as tmp:
            copy=Path(tmp)/group.name
            copytree(group,copy)
            original=copy/"group-05-base/counters.csv"
            original.write_bytes(original.read_bytes().replace(b"918969323",b"220000"))
            with self.assertRaisesRegex(ValueError,"different excluded"):
                formatter_exclusion(ROOT,copy,{})

    def test_shared_kernel_module_panels_have_separate_errors(self):
        from residuals import examine, review
        docs=[dict(build=k,update=dict(role="module")) for k in ("zpages","joint")]
        self.assertTrue(all(examine(d) is None for d in docs))
        self.assertEqual(review(docs),([],[]))
        with self.assertRaises(FileNotFoundError):
            examine(dict(build="missing-prediction",update=dict(role="single")))

    def test_band_reserves_probes_and_holdout(self):
        from residuals import calibrate
        centers={str(i):0 for i in range(25)}
        y={str(i):float(i) for i in range(25)}
        a=calibrate(centers,y)
        self.assertEqual((a["rank"],a["radius_pp"]),(24,23))
        with self.assertRaises(ValueError):
            calibrate(centers,dict(y,missing=1))
        with self.assertRaises(ValueError):
            calibrate(centers,{str(0):1})
        with self.assertRaises(ValueError):
            calibrate(centers,{**y,"2":float("nan")})
        from run import cases
        outside={c["id"] for c in cases() if c["split"]=="holdout"}
        for path in (ROOT/"analysis/residuals").glob("*.json"):
            doc=read(path)
            self.assertEqual(set(doc["cases"]),outside)
            self.assertTrue(set(doc["calibrated_on"]).isdisjoint(set(doc["probes"])|outside))
            self.assertEqual(len(doc["calibrated_on"])+len(doc["probes"]),25)
            self.assertEqual(len(doc["misses"])+doc["inside"],10)

    def test_only_generated_offset_changes_are_explained(self):
        from refresh import partition
        boot="arch/x86/boot/header.o"
        a={"voffset.h":"same","zoffset.h":"old"}
        b={"voffset.h":"same","zoffset.h":"new"}
        before={boot:"a","init/main.o":"m"}
        after={boot:"b","init/main.o":"m"}
        prior,evidence=partition(before,after,a,b)
        self.assertEqual(prior,{"init/main.o":"m"})
        self.assertEqual(evidence["changed"][boot]["changed_inputs"],["zoffset.h"])
        with self.assertRaises(ValueError):
            partition(before,after,a,a)
        with self.assertRaises(ValueError):
            partition(before,{**after,"init/main.o":"another"},a,b)
        with self.assertRaises(ValueError):
            partition(before,{boot:"a"},a,b)

    def test_entry_configuration(self):
        config=settings(ROOT/"config/plain.config")
        self.assertEqual(config["CONFIG_FUNCTION_TRACER"],"n")
        self.assertEqual(config.get("CONFIG_FUNCTION_PROFILER","n"),"n")
        self.assertEqual(config["CONFIG_TRACING"],"y")
        self.assertEqual(config["CONFIG_KUNIT"],"y")
        for name in ["plainbase","plainopt"]:
            flags=ROOT/f"results/{name}/entry-flags.json"
            if flags.is_file():
                record=read(flags)
                self.assertEqual(record["image"],read(ROOT/f"builds/{name}/build.json")["image"])
                self.assertIn("-pg",record["absent"])
                self.assertIn("init/main.o",record["commands"])

    def test_archive_round_trip_in_temporary_directory(self):
        from bundle import debug_pack,digest,inventory
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            root=p/"lab"
            images=p/"images"
            images.mkdir()
            keys=["reference","example"]
            for i,name in enumerate(keys):
                path=images/name
                path.write_bytes(bytes(range(256))*2000+bytes(i))
                save(root/"builds"/name/"build.json",dict(elf=digest(path)))
            out=p/"sample.tar.zst"
            self.assertEqual(debug_pack(root,images,out,keys),digest(out))
            self.assertEqual(len(inventory(root)),2)
            with self.assertRaises(ValueError):
                debug_pack(root,images,out,keys)
            (root/"unverified.raw").write_bytes(b"")
            with self.assertRaises(ValueError):
                inventory(root)


class CoverageLocationTests(unittest.TestCase):
    def test_two_spellings_preserve_all_counts(self):
        import reach
        def fragment(path,name,count):
            return dict(file=path,functions=[dict(name=name,execution_count=count)],
                        lines=[dict(function_name=name,count=count,line_number=9,block_ids=[count+3])])
        doc=dict(files=[fragment("/src/kernel/../trace/x.h","second",0),
                        fragment("/src/trace/x.h","first",7),
                        fragment("/outside/other.h","skip",6)])
        merged=reach.by_source(doc,Path("/src"))
        self.assertEqual(list(merged),["trace/x.h"])
        h=merged["trace/x.h"]
        order={"trace/x.h":dict(lines=["first","second"],functions=["second","first"])}
        reach.reorder(merged,order)
        self.assertEqual([r["count"] for r in h["lines"]],[7,0])
        self.assertEqual([r["block_ids"] for r in h["lines"]],[[10],[3]])
        self.assertEqual([r["execution_count"] for r in h["functions"]],[0,7])
        self.assertEqual(reach.order_of(h),order["trace/x.h"])
        with self.assertRaisesRegex(ValueError,"different alias identities"):
            reach.reorder(merged,{"trace/x.h":dict(lines=["first"],functions=["second","first"])})
        with self.assertRaisesRegex(ValueError,"missing header"):
            reach.reorder(merged,{"trace/y.h":order["trace/x.h"]})
        h["lines"].append(h["lines"][0])
        with self.assertRaisesRegex(ValueError,"unique"):
            reach.order_of(h)


class ReplayInputsTests(unittest.TestCase):
    def test_retraining_preserves_compiler_mask(self):
        from reproduce import effective_inline,inline_evidence
        flags=["--param=inline-unit-growth=35"]
        plan=dict(policy={"flags":flags},units={"a.o":{"source":"a.c"},"b.o":{"source":"b.c"}})
        entry=lambda o:dict(object=o,status="applied",options=flags)
        record=dict(plan=tag(plan),accepted=1,units=[entry("a.o")],masked=["b.o","c.o"])
        self.assertEqual(list(effective_inline(plan,record,["b.c","c.c"])["units"]),["a.o"])
        self.assertEqual(len(plan["units"]),2)
        for invalid in (dict(record,masked=[]),dict(record,accepted=2),
                        dict(record,units=[entry("b.o")]),dict(record,plan="other")):
            with self.assertRaises(ValueError):
                effective_inline(plan,invalid,["b.c","c.c"])
        with self.assertRaisesRegex(ValueError,"mask"):
            effective_inline(plan,record,["a.c"])
        with TemporaryDirectory() as folder:
            tmp=Path(folder)
            save(tmp/"results/variant/inline.json",record)
            with self.assertRaisesRegex(ValueError,"a.o"):
                inline_evidence(tmp,"variant",tmp)
            save(tmp/"inline/a.o.json",entry("a.o"))
            self.assertEqual(inline_evidence(tmp,"variant",tmp),1)
            save(tmp/"inline/b.o.json",entry("b.o"))
            with self.assertRaisesRegex(ValueError,"b.o"):
                inline_evidence(tmp,"variant",tmp)

    def test_primary_source_marker(self):
        import os
        import shutil
        import subprocess
        if not shutil.which("gcc"):
            self.skipTest("optional compiler check")
        with TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            control,physical=tmp/"control",tmp/"relocated"
            inputs={"local.h":b"static inline int read_port(void) { return 7; }\n",
                    "input.c":b'#include "local.h"\nconst char *file = __FILE__;\nint calls(void) { return __LINE__ + read_port(); }\n'}
            for folder in (control,physical):
                folder.mkdir()
                for name,content in inputs.items():
                    (folder/name).write_bytes(content)
            cc=["-g","-gdwarf-4","-O2","-Wp,-MMD,inputs.d","-c","-o","out.o"]
            env=dict(os.environ,LENS_PRIMARY_ONLY="1",LENS_CURRENT_SOURCE=str(physical),
                     LENS_RECORDED_SOURCE=str(control),LENS_ANNOTATED=str(tmp/"temp"),LENS_BACKEND="gcc")
            subprocess.run(["gcc",*cc,"-fmacro-prefix-map="+str(control)+"/=",str(control/"input.c")],
                           cwd=tmp,env=env,check=True)
            expected=(tmp/"out.o").read_bytes()
            control.rename(tmp/"unavailable")
            wrapper=[sys.executable,str(ROOT/"tools/replay-cc"),*cc,
                     "-fdebug-prefix-map="+str(physical)+"="+str(control),
                     "-fmacro-prefix-map="+str(physical)+"/=",str(physical/"input.c")]
            subprocess.run(wrapper,env=env,cwd=tmp,check=True)
            self.assertEqual((tmp/"out.o").read_bytes(),expected)
            dep=(tmp/"inputs.d").read_text()
            for name,content in inputs.items():
                self.assertIn(str(physical/name),dep)
                self.assertEqual((physical/name).read_bytes(),content)
            self.assertFalse(list((tmp/"temp").iterdir()))
            failed=subprocess.run(wrapper+["-fbranch-probabilities"],env=env,cwd=tmp,capture_output=True)
            self.assertNotEqual(failed.returncode,0)
            self.assertIn(b"training profile",failed.stderr)

    def test_exact_binary_and_module_sets(self):
        from reproduce import compare
        info=dict(elf="a",image="b",build_id="c",text="d",text_bytes=1,image_bytes=2)
        meta=dict(info,modules={"a.ko":{"sha256":"abc"}})
        self.assertTrue(compare(meta,info,{"a.ko":"abc"})["exact"])
        self.assertFalse(compare(meta,dict(info,elf="z"),{"a.ko":"abc"})["exact"])
        self.assertEqual(compare(meta,info,{"a.ko":"abc","b.ko":"def"})["module_differences"],["b.ko"])
        self.assertEqual(compare(meta,info,{})["module_differences"],["a.ko"])

    def test_annotated_input_bytes(self):
        from reproduce import annotated_tree
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/"src"
            target=root/"virtual"
            (source/"mm").mkdir(parents=True)
            data=b"/** normal input */\nint test(void) { return 0; }\n"
            (source/"mm/record.c").write_bytes(data)
            annotated_tree(source,target,"/old",["mm/record.c"])
            self.assertEqual((target/"mm/record.c").read_bytes(),b'#line 1 "/old/mm/record.c"\n'+data)
            self.assertEqual((source/"mm/record.c").read_bytes(),data)
            for name in ("../out.h","/tmp/test.c","bad/name.c\n","illegal.ko"):
                with self.assertRaises(ValueError):
                    annotated_tree(source,target,"/old",[name])

    def test_only_logged_debug_paths(self):
        from reproduce import debug_paths
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"build.log"
            p.write_text("make: Entering directory '/src'\nmake[1]: Entering directory '/obj'\n")
            self.assertEqual(debug_paths(p),["/src","/obj"])
            for invalid in ("../tmp","/hello=ab","/src","/one/../../two","/tmp -Wall"):
                p.write_text("make: Entering directory '/src'\nmake[1]: Entering directory '"+invalid+"'\n")
                with self.assertRaises(ValueError):
                    debug_paths(p)


class InventoryTests(unittest.TestCase):
    def test_unique_release_paths_and_splits(self):
        from footprint import union_totals,active_paths
        files={"COPYING","fs/a.c","fs/b.c","arch/arm64/kernel/c.S","mm/helper.h","tools/extra.rs"}
        mask={"fs/a.c":[7,7,1,1,0],"fs/b.c":[1,1,0,0,0],"arch/arm64/kernel/c.S":[4,4,0,0,0],
              "mm/helper.h":[7,0,7,0,0]}
        table=union_totals(files,mask,3,4,{"mm/helper.h":2,"fs/b.c":0})
        self.assertEqual(table[0]["group"],"*")
        self.assertEqual([table[0][k] for k in ("paths","code_suffix","input","compiled","both",
                          "arm_only","x86_only","measurable","line_hit","any_activity")],[6,5,4,3,1,1,1,2,1,2])
        self.assertIn("arch/arm64",[r["group"] for r in table])
        raw=dict(loc={"real":["fs/a.c",2],"noise":["fs/b.c",2]},
                 counts={"noop":{"noise":4},"n":{"noise":4,"real":1,"unmapped":2}})
        self.assertEqual(active_paths(raw),{"fs/a.c"})


class EntryControlTests(unittest.TestCase):
    def test_control_transfer_on_observed_prefix(self):
        from entryapps import transfer
        matrix=[[1,0],[0,1],[.25,.75]]
        self.assertEqual(transfer(matrix,[2,3,8],[3,6]).tolist(),[3,6,10.5])
        self.assertEqual(transfer(matrix,[2,3,8],[2,3]).tolist(),[2,3,8])
        with self.assertRaises(ValueError):
            transfer(matrix,[2,3,8],[2,3,6])
        with self.assertRaises(ValueError):
            transfer(matrix,[2,3,8],[2,float("nan")])

    def test_identical_edits(self):
        from noentry import source_control
        ref=dict(config="B",changed=[],delta={"@build/list.h":"b"})
        teacher=dict(config="A",changed=["lib/test.c"],delta={"lib/test.c":"123","@build/list.h":"a"})
        changed=dict(config="B",changed=["lib/test.c"],delta={"lib/test.c":"123"})
        self.assertEqual(source_control(changed,teacher,ref),{"@build/list.h":{"teacher":"a","reference":"b"}})
        for invalid in [dict(config="A"),dict(changed=[]),dict(delta={"lib/test.c":"234"}),
                        dict(delta={"lib/test.c":"123","lib/other.c":"456"})]:
            with self.assertRaises(ValueError):
                source_control({**changed,**invalid},teacher,ref)


class FileSelectionTests(unittest.TestCase):
    def test_diversity_and_order(self):
        from filejobs import rank
        calls={"slow":{"f":31},"cheap":{"f":2},"same":{"f":2},"empty":{},"other":{"g":2}}
        price={"slow":10,"cheap":1,"same":1,"empty":1,"other":1}
        rows,hit,allnames=rank(calls,price)
        self.assertEqual([r["id"] for r in rows],["cheap","other","slow"])
        self.assertEqual([r["new_names"] for r in rows],[1,1,0])
        self.assertEqual(hit,allnames)
        self.assertEqual(rows[-1]["exposure_pct"],100)
        self.assertAlmostEqual(rows[0]["cost_pct"],100/14)
        self.assertEqual(rank(calls,price,1)[1],{"f"})
        self.assertEqual(rank({"noop":{}},{"noop":1})[0],[])
        for bad in (0,-1,float("nan"),float("inf")):
            with self.assertRaises(ValueError):
                rank({"a":{}},{"a":bad})

    def test_heldout_not_selected(self):
        from filejobs import for_build
        raw={"loc":{"x":["a.c",42],"y":["a.c",43],"z":["b.c",2]},
             "counts":{"noop":{"x":1},"one":{"x":2},"two":{"x":1},"hidden":{"y":20}}}
        def replay():
            return for_build("fixture",["one","two"],["hidden"],{"one":1,"two":2},raw)
        first=replay()
        self.assertEqual(first["a.c"]["held_only"],1)
        self.assertEqual(first["a.c"]["held_overlap"],0)
        self.assertEqual(first["b.c"]["steps"],[])
        raw["counts"]["hidden"]={"x":2**60,"z":20}
        second=replay()
        self.assertEqual(second["a.c"]["held_overlap"],1)
        self.assertEqual(second["b.c"]["held_only"],1)
        for path in first:
            self.assertEqual(first[path]["steps"],second[path]["steps"])
            self.assertEqual(first[path]["estimated_pct"],second[path]["estimated_pct"])
            self.assertEqual(first[path]["cheap"]["jobs"],second[path]["cheap"]["jobs"])
            self.assertLessEqual(first[path]["cheap"]["estimated_pct"],first[path]["estimated_pct"])


if __name__=="__main__":
    unittest.main()
