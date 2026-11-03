"""T02: reglas actuales y objetivos conocidos; referencias en REGLAS.md."""
import unittest

from http_fixture import IsolatedHTTPCase


class OrderRules(IsolatedHTTPCase):
    def test_R02_mixed_waits_until_last_whole_kitchen_line(self):
        first, last, mont = self.order(7, ("Almeja Chirla (Ración)", 2), ("Croquetas", 3), ("Montadito de lomo (Solo)", 4))
        self.assertEqual(self.batch(mont)["activated"], 0)
        self.pick(mont, expected=400)
        self.pick(first)
        self.assertEqual(self.line(first)["qty"], 2)
        self.assertIsNotNone(self.line(first)["picked"])
        self.assertIsNone(self.line(last)["picked"])
        self.assertEqual(self.batch(mont)["activated"], 0)
        self.pick(last)
        self.assertEqual(self.batch(mont)["activated"], 1)
        self.pick(mont)
        self.assertIsNotNone(self.batch(mont)["picked"])

    def test_R03_only_montaditos_prepares_immediately(self):
        mont, = self.order(8, ("Montadito de lomo (Solo)", 2))
        self.assertEqual(self.batch(mont)["activated"], 1)
        self.pick(mont)
        self.assertIsNotNone(self.line(mont)["picked"])

    def test_R03_explicit_pause_overrides_immediate_activation(self):
        mont, = self.order(8, ("Montadito de lomo (Solo)", 2), pause=True)
        batch = self.batch(mont)
        self.assertEqual((batch["activated"], batch["manual_pause"]), (1, 1))
        self.pick(mont, expected=400)
        self.action("pause", {"batch": batch["id"], "pause": False})
        self.pick(mont)

    def test_R04_only_montaditos_waits_for_previous_kitchen(self):
        kitchen, = self.order(8, ("Croquetas", 1))
        mont, = self.order(8, ("Montadito de lomo (Solo)", 2))
        self.assertEqual(self.batch(mont)["activated"], 0)
        self.pick(kitchen)
        self.assertEqual(self.batch(mont)["activated"], 1)

    def test_R05_two_batches_wait_for_all_orders_of_same_table(self):
        first, lomo = self.order(7, ("Almeja Chirla (Ración)", 1), ("Montadito de lomo (Solo)", 2))
        last, bacon = self.order(7, ("Croquetas", 1), ("Montadito de salchicha (Solo)", 3))
        self.pick(first)
        self.assertEqual([self.batch(o)["activated"] for o in (lomo, bacon)], [0, 0])
        self.pick(last)
        self.assertEqual([self.batch(o)["activated"] for o in (lomo, bacon)], [1, 1])

    def test_R06_other_table_does_not_block_activation(self):
        first, lomo = self.order(7, ("Almeja Chirla (Ración)", 1), ("Montadito de lomo (Solo)", 2))
        other, bacon = self.order(8, ("Croquetas", 1), ("Montadito de salchicha (Solo)", 3))
        self.pick(first)
        self.assertEqual(self.batch(lomo)["activated"], 1)
        self.assertEqual(self.batch(bacon)["activated"], 0)
        self.assertIsNone(self.line(other)["picked"])

    def test_R07_resume_before_ready_does_not_advance(self):
        kitchen, mont = self.order(7, ("Almeja Chirla (Ración)", 1), ("Montadito de lomo (Solo)", 2), pause=True)
        self.action("pause", {"batch": mont["batch"], "pause": False})
        self.assertEqual(self.batch(mont)["activated"], 0)
        self.pick(mont, expected=400)
        self.pick(kitchen)
        self.pick(mont)

    def test_R07_pause_survives_readiness_and_blocks_pick_until_resume(self):
        kitchen, mont = self.order(7, ("Almeja Chirla (Ración)", 1), ("Montadito de lomo (Solo)", 2))
        self.action("pause", {"batch": mont["batch"], "pause": True})
        self.pick(kitchen)
        batch = self.batch(mont)
        self.assertEqual((batch["activated"], batch["manual_pause"]), (1, 1))
        self.pick(mont, expected=400)
        self.action("pause", {"batch": mont["batch"], "pause": False})
        self.pick(mont)

    def test_R08_advance_clears_pause_and_new_kitchen_does_not_revert(self):
        kitchen, mont = self.order(7, ("Almeja Chirla (Ración)", 1), ("Montadito de lomo (Solo)", 2), pause=True)
        self.action("activate", {"batch": mont["batch"]})
        self.order(7, ("Croquetas", 1))
        batch = self.batch(mont)
        self.assertEqual((batch["activated"], batch["manual_pause"]), (1, 0))
        self.assertIsNone(self.line(kitchen)["picked"])
        self.pick(mont)

    def test_R09_automatic_activation_survives_undo_and_new_order(self):
        kitchen, mont = self.order(7, ("Almeja Chirla (Ración)", 1), ("Montadito de lomo (Solo)", 2))
        self.pick(kitchen)
        self.action("undo", {"id": kitchen["id"]})
        self.order(7, ("Croquetas", 1))
        self.assertIsNone(self.line(kitchen)["picked"])
        self.assertEqual(self.batch(mont)["activated"], 1)
        self.action("pause", {"batch": mont["batch"], "pause": True})
        self.pick(mont, expected=400)
        self.action("pause", {"batch": mont["batch"], "pause": False})
        self.pick(mont)

    def test_montadito_pick_and_undo_operate_on_selected_line(self):
        lomo, bacon = self.order(7, ("Montadito de lomo (Solo)", 2), ("Montadito de salchicha (Solo)", 3))
        self.pick(lomo)
        self.assertIsNone(self.line(bacon)["picked"])
        self.pick(lomo, expected=400)
        self.assertIsNone(self.line(bacon)["picked"])
        self.action("undo", {"id": lomo["id"]})
        self.assertIsNone(self.line(lomo)["picked"])
        self.assertIsNone(self.line(bacon)["picked"])
        self.assertIsNone(self.batch(lomo)["picked"])

    def test_target_R01_pick_only_selected_montadito_line_T09(self):
        lomo, bacon = self.order(7, ("Montadito de lomo (Solo)", 2), ("Montadito de salchicha (Solo)", 3))
        self.pick(lomo)
        self.assertIsNotNone(self.line(lomo)["picked"])
        self.assertIsNone(self.line(bacon)["picked"])
        self.assertIsNone(self.batch(lomo)["picked"])
        self.pick(bacon)
        self.assertIsNotNone(self.batch(lomo)["picked"])
        self.pick(lomo, expected=400)

    def test_target_R10_undo_does_not_restore_another_picked_line_T09_T19(self):
        lomo, bacon = self.order(7, ("Montadito de lomo (Solo)", 2), ("Montadito de salchicha (Solo)", 3))
        self.pick(lomo)
        self.pick(bacon)
        self.action("undo", {"id": lomo["id"]})
        self.assertIsNone(self.line(lomo)["picked"])
        self.assertIsNotNone(self.line(bacon)["picked"])

    def test_target_R11_close_only_empty_session_and_start_independent_visit(self):
        mont, = self.order(7, ('Montadito de lomo (Solo)', 2))
        session = self.line(mont)['session_id']
        self.action('close-table', {'table': 7, 'session_id': session}, expected=409)
        self.pick(mont)
        self.action('close-table', {'table': 7, 'session_id': session})
        bacon, = self.order(7, ('Montadito de salchicha (Solo)', 3))
        self.assertNotEqual(self.line(bacon)['session_id'], session)
        self.assertEqual(self.batch(bacon)['activated'], 1)
