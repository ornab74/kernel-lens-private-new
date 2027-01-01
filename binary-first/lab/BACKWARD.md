# Predict a program, then solve for a compatible completion

This extension follows the frozen neural results. It uses the same
15,210 cases to diagnose the 5,433 misses. It is an engineering test on
known outcomes. Keep the original top-1, top-16 and top-64 results intact.
The candidate generator may index only functions of at most two operations
and the frozen network. The full four-operation catalogue may supply the
evaluation population and a separate active-probing demonstration.

Split a program into a prefix $p$ and a suffix $s$ with at most two
operations each. The desired pixel outputs are $y_i$.

$$
p(i)=p(j)\ \Longrightarrow\ y_i=y_j,\qquad
\{y_i\}\subseteq\{s(i)\}.
$$

Every primitive in this experiment is monotone increasing or decreasing
in the weak sense. Hence prefix fibers are contiguous. It is sufficient
to reject a prefix when it collapses two adjacent values where the target
changes. Index each suffix by an integer bit set

$$
B_{u,v}=\{s:s(u)=v\}.
$$

Start with suffixes capable of producing all requested output values.
Pick a suffix in that set. If it fails on input $i$, retain only suffixes
in $B_{p(i),y_i}$. The failed choice must leave the set. Continue until
there is a match on every input or the intersection is empty. Enumerate
the remaining prefixes in turn. The algorithm is complete within the
four-step vocabulary. An arbitrary tone curve can use a data table.

Compare the same solver with two prefix orders. One tries shorter code
and then byte order. One scores prefixes by the first two output heads
of the original neural decoder. Measure exact successes, prefixes tried
and full candidate comparisons. Charge feature extraction and inference
when comparing time. Prediction affects order only. Finding an answer
via enumeration cannot count as neural top-1 accuracy.

In a separate exercise, allow a complete finite catalogue of response
tables and access to one unknown member through point queries. On the
first 64 test cases by SHA-256, choose the next gray value minimizing
the sum of squared surviving bucket sizes. This minimizes the expected
surviving count under a uniform prior. Compare with a fixed evenly
spreading order and a left-to-right sweep. Record the number of queries
needed to isolate a function. Always recheck all 256 outputs. This
diagnostic measures information within a known library. It does not
test prediction on unknown functions.
