#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Round-trip source versions and shared build memberships through the JS runtime."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from catalog import web_masks


def fixture(n):
    keys=["rev"+str(i) for i in range(n)]
    by_name={k:dict(id=k,bit=1<<i,title=k,order=i) for i,k in enumerate(keys)}
    every=(1<<n)-1
    even=sum(1<<i for i in range(0,n,2))
    stripe=sum(1<<i for i in range(0,n,3))
    files={"lib/item.c":{"odd":every^even,"even":even},
           "lib/once.c":{k:1<<i for i,k in enumerate(keys)}}
    tree=dict(keys=keys,graphs=every,profiles=even,x86=even,arm=every^even,rv=0,
              files={"lib/item.c":[every,every,even,even,stripe]})
    return dict(ids=keys,default=keys[-1],jobs=[],builds=by_name,inventory=list(files),
                available=["item"],traceable={"item":even},files=files,tree=tree,
                symbols=[["item","lib/item.c",1,8,"g","",even],
                         ["item","lib/item.c",2,9,"g","",every^even],
                         *[[k,"lib/once.c",i+1,2,"g","",1<<i] for i,k in enumerate(keys)]])


class RevisionMembership(unittest.TestCase):
    def test_small_edition_unchanged(self):
        data=fixture(31)
        before=json.dumps(data)
        self.assertEqual(json.dumps(web_masks(data)),before)

    def test_bit_outside_ledger(self):
        for invalid in (1<<100,-1,"31",None,True):
            data=fixture(100)
            data["tree"]["profiles"]=invalid
            with self.assertRaises(ValueError):
                web_masks(data)

    @unittest.skipUnless(shutil.which("node"),"needs Node.js")
    def test_exact_after_browser_number_limits(self):
        js="""
const assert=require('node:assert/strict');
const datasets=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const lens=require('./app/engine.js');
for(const data of datasets){
  const a=lens(data);
  const history=a.footprint('lib/item.c');
  assert.equal(history.rows.length,data.ids.length);
  for(const [i,key] of data.ids.entries()){
    a.select(key);
    assert.equal(a.b.id,key);
    assert.equal(a.symbols.length,2);
    assert.equal(a.symbols[0][2],(i%2)+1);
    assert.equal(a.symbols[1][0],key);
    assert.equal(a.sourceId('lib/once.c'),key);
    assert.equal(a.sourceId('lib/item.c'),i%2?'odd':'even');
    assert.equal(a.sourceId('lib/once.c','missing'),null);
    assert.equal(a.includesBuild(data.traceable.item,a.b.bit),!(i%2));
    assert.equal(a.includesBuild(data.tree.arm,a.b.bit),!!(i%2));
    const r=history.rows[i];
    assert.equal(r.build,key);
    assert(!r.value.includes('input graph unavailable'));
    assert.equal(r.value.includes('no function recording'),!!(i%2));
    assert.equal(r.value.includes('traced'),!(i%2));
    assert.equal(r.value.includes('edited'),!(i%3));
    assert(r.value.includes('compiled'));
  }
}
"""
        data=[web_masks(fixture(n)) for n in (30,31,32,33,53,54,64,65,100,130)]
        subprocess.run(["node","-e",js],input=json.dumps(data),cwd=ROOT,text=True,check=True)

if __name__=="__main__":
    unittest.main()
