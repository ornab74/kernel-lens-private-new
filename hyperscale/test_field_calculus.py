import itertools
import random
import shutil
import unittest
from fractions import Fraction as Q

if __package__:
    from .field_binary import verify
    from .field_calculus import ExecutionField, Layer, Perturbation
    from .field_response import FeedbackError, LinearField
else:
    from field_binary import verify
    from field_calculus import ExecutionField, Layer, Perturbation
    from field_response import FeedbackError, LinearField


def field_with(*names):
    field = ExecutionField()
    for name in names:
        field.add_node(name, Layer.DATA, name)
    return field


class FieldCalculusTests(unittest.TestCase):
    def test_length_check_propagates_to_memory_and_observable_effect(self):
        field = ExecutionField()
        field.add_node("len", Layer.PROTOCOL, "packet length predicate")
        field.add_node("ptr", Layer.DATA, "payload pointer")
        field.add_node("read", Layer.MEMORY, "payload read")
        field.add_node("fault", Layer.OBSERVABLE, "fault outcome")
        field.connect("len", "ptr", "data-dependency", gain=0.9, certainty=0.95)
        field.connect("ptr", "read", "address-flow", gain=0.8, certainty=0.9)
        field.connect("read", "fault", "fault-effect", gain=1.0, certainty=0.8)
        impacts = field.propagate(Perturbation("len", "guard tightened"))
        ids = {impact.node_id for impact in impacts}
        self.assertEqual(ids, {"len", "ptr", "read", "fault"})
        self.assertLess(next(i for i in impacts if i.node_id == "fault").confidence, 1.0)

    def test_cycle_is_bounded(self):
        field = ExecutionField()
        field.add_node("a", Layer.CONTROL, "a")
        field.add_node("b", Layer.DATA, "b")
        field.connect("a", "b", "flow", gain=1.0)
        field.connect("b", "a", "loop", gain=1.0)
        impacts = field.propagate(Perturbation("a", "branch change"), max_depth=3)
        self.assertEqual({i.node_id for i in impacts}, {"a", "b"})

    def test_path_tradeoffs_independent_of_edge_order(self):
        seed = Perturbation("s", "step", explanation="replay")
        reference = None
        for order in itertools.permutations("abcd"):
            f = field_with("s", "t", *order)
            for node in order:
                f.connect("s", node, "copy")
            for node, gain, certainty in [("a", 8, 0.5), ("b", 3, 0.9),
                                          ("c", 2, 0.6), ("d", 8, 0.5)]:
                f.connect(node, "t", "adjust", gain, certainty)
            impacts = f.frontier(seed)
            if reference is None:
                reference = impacts
            self.assertEqual(impacts, reference)
            tradeoffs = [i for i in impacts if i.node_id == "t"]
            self.assertEqual([(i.magnitude, i.confidence) for i in tradeoffs],
                             [(8, 0.5), (3, 0.9)])
            best = next(i for i in f.propagate(seed) if i.node_id == "t")
            self.assertEqual(best.path, ("s", "a", "t"))
            self.assertEqual(best.relations, ("copy", "adjust"))
            self.assertIn("replay", best.explanation)

    def test_depth_preserves_shorter_continuation(self):
        f = field_with("a", "b", "c", "d")
        f.connect("a", "c", "direct")
        f.connect("a", "b", "detour", gain=2)
        f.connect("b", "c", "return")
        f.connect("c", "d", "finish", sign=-1)
        results = {p.node_id: p for p in f.propagate(Perturbation("a", "step"), 2)}
        self.assertEqual(results["c"].magnitude, 2)
        self.assertEqual(results["d"].magnitude, 1)
        self.assertEqual(results["d"].sign, -1)

    def test_frontier_matches_exhaustive_walks(self):
        rng = random.Random(47)
        for _ in range(25):
            f = field_with(*"abcd")
            for u in f.nodes:
                for v in rng.sample(list(f.nodes), 3):
                    f.connect(u, v, "step", rng.choice([0.5, 1, 2]), rng.choice([0.5, 1]))
            paths = [("a", 1, 1)]
            seen = set(paths)
            for _ in range(5):
                paths = [(e.target, m*e.gain, c*e.certainty) for u, m, c in paths
                         for e in f.nodes[u].edges if m*e.gain >= 0.25]
                seen.update(paths)
            expected = {(u, m, c) for u, m, c in seen if not any(
                v == u and a >= m and b >= c and (a > m or b > c)
                for v, a, b in seen
            )}
            result = f.frontier(Perturbation("a", "trial"), max_depth=5, cutoff=0.25)
            self.assertEqual({(p.node_id, p.magnitude, p.confidence) for p in result}, expected)

    def test_scaling_and_prefix_cutoff(self):
        f = field_with("a", "b", "c")
        f.connect("a", "b", "scale", 0.25, 0.5)
        f.connect("b", "c", "boost", 100)
        seed = Perturbation("a", "step", 1, 0.8)
        self.assertEqual(seed.scaled(0.25, 0.5).confidence, 0.4)
        self.assertEqual(len(f.propagate(seed, cutoff=0.5)), 1)
        self.assertEqual(len(f.propagate(seed, max_depth=0)), 1)
        self.assertEqual(f.propagate(seed, cutoff=2), [])
        self.assertEqual(f.linear().solve({"a": 1})["c"], 25)

    def test_invalid_inputs(self):
        f = field_with("a", "b")
        for bad in [float("nan"), float("inf"), -1, True]:
            with self.assertRaises(ValueError):
                f.connect("a", "b", "scale", gain=bad)
            with self.assertRaises(ValueError):
                Perturbation("a", "step", confidence=bad)
            with self.assertRaises(ValueError):
                f.frontier(Perturbation("a", "step"), cutoff=bad)
        with self.assertRaises(ValueError):
            f.connect("a", "b", "scale", certainty=1.01)
        with self.assertRaises(ValueError):
            f.connect("a", "b", "scale", sign=0)
        with self.assertRaises(ValueError):
            f.propagate(Perturbation("a", "step"), max_depth=-1)
        with self.assertRaises(KeyError):
            f.linear().solve({"missing": 0})
        with self.assertRaises(ValueError):
            f.linear().solve({"a": float("nan")})


class ResponseTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("cc"), "the C fixture requires cc")
    def test_two_compiled_filters(self):
        result = verify()
        self.assertEqual(result["paired_inputs"], 10_000)
        self.assertLess(result["max_raw_error"], 1e-12)
        self.assertLess(result["max_clipped_error"], 1e-12)
        self.assertEqual(result["mismatches_if_clipping_omitted"], 4913)

    def test_many_simultaneous_inputs(self):
        n = 10_000
        seeds = {f"job_{i}": i for i in range(n)}
        model = LinearField([*seeds, "mean"], ((v, "mean", Q(1, n)) for v in seeds))
        self.assertEqual(model.solve(seeds)["mean"], Q(n - 1, 2))
        adjoint = model.adjoint({"mean": 1})
        self.assertEqual({adjoint[v] for v in seeds}, {Q(1, n)})

    def test_signed_superposition_and_snapshot(self):
        f = field_with("s", "a", "b", "t", "outside")
        f.connect("s", "a", "copy")
        f.connect("s", "b", "copy")
        f.connect("a", "t", "add", 3, certainty=0.1)
        f.connect("b", "t", "subtract", 3, sign=-1)
        model = f.linear()
        f.connect("s", "t", "direct")
        self.assertEqual(model.solve({"s": 7})["t"], 0)
        self.assertEqual(model.solve({"s": 7, "b": -2})["t"], 6)
        self.assertEqual(model.adjoint({"t": 1})["outside"], 0)
        self.assertEqual(f.linear().solve({"s": 7})["t"], 7)

    def test_feedback_with_local_amplification(self):
        f = field_with("a", "b", "c")
        f.connect("a", "b", "gain", 4)
        f.connect("b", "a", "feedback", Q(1, 8), sign=-1)
        f.connect("b", "c", "readout", 0.1)
        model = f.linear()
        self.assertEqual(model.solve({"a": 1}), {"a": Q(2, 3), "b": Q(8, 3), "c": Q(4, 15)})
        self.assertEqual(model.adjoint({"c": 1})["a"], Q(4, 15))

    def test_feedback_requires_a_certificate(self):
        f = field_with("a", "b", "c")
        # Two individually decaying loops together have unit return gain.
        for v in ("b", "c"):
            f.connect("a", v, "broadcast")
            f.connect(v, "a", "return", 0.5)
        with self.assertRaises(FeedbackError):
            f.linear()
        self.assertTrue(f.frontier(Perturbation("a", "step"), 3))
        # This signed matrix squares to zero. Its absolute envelope is unstable.
        with self.assertRaises(FeedbackError):
            LinearField("ab", [(u, v, 1 if u == "a" else -1) for u in "ab" for v in "ab"])

    def test_parallel_terms_combined_before_convergence_check(self):
        model = LinearField(["a"], [("a", "a", 2), ("a", "a", -1.5)])
        self.assertEqual(model.solve({"a": 1}), {"a": 2})

    def test_near_unit_feedback_is_decided_exactly(self):
        gap = Q(1, 10**24)
        model = LinearField(["x"], [("x", "x", 1 - gap)])
        self.assertEqual(model.solve({"x": gap})["x"], 1)
        for gain in (1, 1 + gap):
            with self.assertRaises(FeedbackError):
                LinearField(["x"], [("x", "x", gain)])

    def test_correlated_factors_and_measurement_cost(self):
        model = LinearField("abt", [("a", "t", 2), ("b", "t", -1)])
        directions = {"common": {"a": 1, "b": 2}, "left": {"a": 2}, "right": {"b": 1}}
        result = model.observe({"a": 3, "b": 1}, {"t": 1}, factors=directions)
        self.assertEqual(result.value, 5)
        self.assertEqual(result.contributions, {"a": 6, "b": -1})
        self.assertEqual(result.effects, {"common": 0, "left": 4, "right": -1})
        self.assertEqual(result.rank(), [("left", 4), ("right", 1)])
        self.assertEqual(result.rank({"common": 1, "left": 8, "right": 1})[0], ("right", 1))
        with self.assertRaises(ValueError):
            result.rank({"left": 1})
        with self.assertRaises(ValueError):
            result.rank({"common": 0, "left": 1, "right": 1})
        corners = [model.solve({"a": 3 + x + 2*y, "b": 1 + 2*x + z})["t"]
                   for x, y, z in itertools.product((-1, 1), repeat=3)]
        self.assertEqual(result.interval, (min(corners), max(corners)))

    def test_finite_change_including_feedback(self):
        old = LinearField("xy", [("x", "y", 2)])
        new = LinearField("xy", [("x", "y", 3), ("y", "x", Q(1, 6))])
        change = old.compare(new, {"x": 2}, {"x": 3}, {"y": 1})
        self.assertEqual(change.delta, {"x": 4, "y": 14})
        self.assertEqual(change.first_order_output, Q(16, 3))
        self.assertEqual(change.output_delta, 14)
        self.assertEqual(change.by_source, {"x": 6})
        self.assertEqual(change.by_link, {("x", "y"): 4, ("y", "x"): 4})
        with self.assertRaises(ValueError):
            old.compare(LinearField("xz", []), {}, {}, {})

    def test_equations_and_duality_on_random_signed_systems(self):
        rng = random.Random(21)
        nodes = "abcdef"
        for _ in range(40):
            # The absolute column sums stay below 1 by construction.
            links = [(u, v, Q(rng.randrange(-2, 3), 16))
                     for u in nodes for v in nodes if rng.random() < 0.45]
            model = LinearField(nodes, links)
            b, w = [{u: rng.randrange(-7, 8) for u in nodes} for _ in range(2)]
            x, y = model.solve(b), model.adjoint(w)
            for v in nodes:
                self.assertEqual(x[v], b[v] + sum(a*x[i] for i, j, a in links if j == v))
                self.assertEqual(y[v], w[v] + sum(a*y[j] for i, j, a in links if i == v))
            self.assertEqual(sum(x[v]*w[v] for v in nodes), sum(y[v]*b[v] for v in nodes))
            other = LinearField(nodes, links[::2])
            change = model.compare(other, b, w, w)
            end = other.solve(w)
            self.assertEqual(change.delta, {v: end[v] - x[v] for v in nodes})
            self.assertEqual(change.output_delta, sum(change.by_source.values())
                             + sum(change.by_link.values()))


if __name__ == "__main__":
    unittest.main()
