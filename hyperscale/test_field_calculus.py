import unittest

from field_calculus import ExecutionField, Layer, Perturbation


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


if __name__ == "__main__":
    unittest.main()
