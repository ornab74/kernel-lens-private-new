"""Independent awk programs for the ten additional reports. No native label generation."""
from hashlib import sha256
from pathlib import Path
import subprocess

from chain import prompt
from chain_cases import table
from language import require
from support import check_process
from tempfile import TemporaryDirectory
from .data import HOME, QUERIES, data
from .reader import request

TOTALS = '''{ n++; total += x; if (n==1 || x<lo) lo=x; if (n==1 || x>hi) hi=x }
END {printf "%.0f\\t%.0f\\t%d\\t%d\\n",n,total,lo,hi}'''
FREQ = '''{ bins[x]++ } END {for (i=0; i<65536; ++i) if (i in bins) print i "\\t" bins[i]}'''
SCRIPTS = {
    "broad-count": '$2>=1024{n++}END{print n+0}',
    "broad-values": '{print int(($2+63)/64)}',
    "broad-annotate": '$2>=4096{print $2*8 "\\t" $0}',
    "broad-sum": '$3>0 && $3<1024{s+=$3}END{printf "%.0f\\n",s}',
    "size-stats": '{x=$2}'+TOTALS,
    "line-stats": '$3<=0{next}{x=$3}'+TOTALS,
    "size-histogram": '{x=$2}'+FREQ,
    "size-buckets": '{x=int($2/64)}'+FREQ,
    "http-status": '{x=$1}'+FREQ,
    "http-size": '$2<=0{next}{x=$2}'+TOTALS,
}


def check():
    from .bench import plan
    rows = plan()["cases"]
    big, http = data(), table("requests")
    require(QUERIES.keys() == SCRIPTS.keys(), "missing external comparison")
    with TemporaryDirectory() as folder:
        app = Path(folder)/"report"
        for k, script in SCRIPTS.items():
            raw = http if k.startswith("http-") else big
            answer = subprocess.check_output(["awk", "-F", r"\t", script], input=raw,
                                             env={"LC_ALL": "C"}, timeout=30)
            text = prompt(*QUERIES[k])
            image = subprocess.check_output([HOME/"proof-table"], input=text+b"\n", timeout=4)
            require(request(image) == text and sha256(image).hexdigest() == rows[k]["image"]
                    and sha256(answer).hexdigest() == rows[k]["output"], "external check "+k)
            app.write_bytes(image)
            app.chmod(0o700)
            check_process([app], raw, (0, answer), k)
    print("Matched awk on all", len(SCRIPTS), "new reports")


if __name__ == "__main__":
    check()
