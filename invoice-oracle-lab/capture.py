"""Capture opacity fields solely from the included, ordinary invoice renderer."""
from pathlib import Path
import ctypes as ct
import hashlib
import subprocess
import tempfile
import numpy as np
from shared import ROOT, INPUT, load, digits


def digest(b):
    return hashlib.sha256(b).hexdigest()


def call(*args, payload=None):
    return subprocess.run(args, input=payload, stdout=subprocess.PIPE, check=True,
                          timeout=60).stdout


def validate_profile(meta, profile):
    if not isinstance(profile, int) or isinstance(profile, bool) or not 0 <= profile < len(meta['profiles']):
        raise ValueError("Invalid invoice profile")
    item = meta['profiles'][profile]
    if item['px'] not in (18, 20, 22, 24) or item['family'] not in meta['fonts']:
        raise ValueError("Unexpected font or size")
    return item



class Capture:
    def __init__(self):
        self.meta=load(INPUT/'archive.json')
        lib=ct.CDLL('libcairo.so.2')
        lib.cairo_version_string.restype=ct.c_char_p
        self.cairo=lib.cairo_version_string().decode()
        if self.cairo!=self.meta['cairo']:
            raise RuntimeError('Different Cairo build, use the recorded data')
        self.checked=set()
        self.folder=tempfile.TemporaryDirectory()
        self.builds={}
        self.processes=0
        self.renders=0
        self.log=[]

    def __enter__(self):
        return self

    def __exit__(self,*args):
        self.folder.cleanup()

    def verify(self, profile):
        p = validate_profile(self.meta, profile)
        family = p['family']
        if family not in self.checked:
            names, path = call("fc-match", "-f", "%{family}\n%{file}", family).decode().splitlines()
            if (family not in names.split(',') or
                    digest(Path(path).read_bytes()) != self.meta['fonts'][family]['sha256']):
                raise RuntimeError("Font substitution or mismatch for " + family)
            self.checked.add(family)
        return p


    def compile(self, width, shift):
        key = (width, shift)
        if key in self.builds:
            return self.builds[key]
        if width not in (112,128,144) or shift not in (0,1,2,3,4):
            raise ValueError('Unknown layout fixture')
        body=(ROOT/'invoice.c').read_bytes()
        if digest(body)!=self.meta['source_sha256']:
            raise RuntimeError('Invoice fixture identity changed')
        if shift:
            old=b'cairo_move_to(cr, 0, 29);'
            if body.count(old)!=1:
                raise ValueError('Origin fixture mismatch')
            body=body.replace(old, f'cairo_move_to(cr, {shift}, 29);'.encode())
        tmp=Path(self.folder.name)
        src=tmp/'invoice.c'
        src.write_bytes(body)
        program=tmp/f'fixture-{width}-{shift}'
        call('cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-DBOX='+str(width),
             str(src),'-o',str(program),'-l:libcairo.so.2')
        self.builds[key]=program
        return program

    def batch(self,h,totals,width=144,shift=0):
        p=self.verify(h)
        if not totals:
            raise ValueError('Empty batch')
        for a in totals:
            digits(a)
        exe=self.compile(width,shift)
        raw=call(str(exe),p['family'],str(p['px']),payload=('\n'.join(totals)+'\n').encode('ascii'))
        planes=np.frombuffer(raw,np.uint8).reshape(len(totals),40,200)
        if not np.all(planes.any(axis=(1,2))):
            raise RuntimeError('Unusable invoice surface')
        self.renders+=len(totals)
        self.processes+=1
        self.log.append(dict(profile=h,box=width,offset=shift,count=len(totals),
                             build=digest(exe.read_bytes()),measurements=digest(raw)))
        return planes.copy()
