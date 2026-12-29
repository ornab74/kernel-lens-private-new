#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Each cross-configuration signature is a separately verified contract."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import schema_probe as schema
from surface import read,compare_runtime


@unittest.skipUnless((ROOT/schema.RESULT/"comparison.json").exists(),"no wide proc records")
class Layout(unittest.TestCase):
    def test_rebuild_ordered_fields(self):
        doc=schema.evidence(ROOT)
        self.assertEqual(doc["original_rows"],203)
        self.assertEqual(doc["wide_rows"],212)
        self.assertEqual(sum(row["columns"] for row in doc["additions"]),83)
        files=schema.sources(ROOT)
        base=schema.probe("base")["fields"]
        exact,_=schema.project(base,files)
        self.assertEqual(schema.fingerprint(exact),doc["wide"])
        exact["vmstat"].reverse()
        self.assertNotEqual(schema.fingerprint(exact),doc["wide"])
        files["net/mptcp/mib.c"]=files["net/mptcp/mib.c"].replace("SNMP_MIB_ITEM(","REMOVED(",1)
        with self.assertRaises(ValueError):
            schema.project(base,files)

    def test_cross_checks(self):
        a,b=[read(ROOT/"logs"/k/"m01/trial.json") for k in schema.KEYS[:2]]
        with self.assertRaisesRegex(ValueError,"invariants"):
            compare_runtime(a,b)
        schema.cross_check(a,b)
        for change in ("image","runtime","invariants","prepare","new"):
            row=deepcopy(b)
            dest=row if change in ("image","runtime") else row["checks"]
            dest[change]="wrong"
            with self.assertRaises(ValueError):
                schema.cross_check(a,row)
        with self.assertRaises(ValueError):
            schema.cross_check(b,a)

    def test_injected_field(self):
        serial=(ROOT/schema.LOG/"broadbase/serial.txt").read_text()
        schema.parse(serial)
        for altered in (serial.replace("SCHEMA_FIELD nr_zspages\n",""),
                        serial.replace("SCHEMA_FIELD CmaFree","SCHEMA_FIELD CmaWrong"),
                        serial.replace("SCHEMA_COMPLETE","SCHEMA_ERROR")):
            with self.assertRaises(ValueError):
                schema.parse(altered)


if __name__=="__main__":
    unittest.main()
