import unittest

from selection_state import merge_visible_selection, selection_action, selection_counts


class PersistentSelectionTests(unittest.TestCase):
    def test_selects_all_visible_without_losing_hidden(self):
        self.assertEqual(selection_action({"oculto"}, {"a", "b"}, "all_visible"), {"oculto", "a", "b"})

    def test_none_clears_the_complete_selection(self):
        self.assertEqual(selection_action({"a", "oculto"}, {"a"}, "none"), set())

    def test_inverts_only_visible_rows(self):
        self.assertEqual(selection_action({"a", "oculto"}, {"a", "b"}, "invert_visible"), {"b", "oculto"})

    def test_checkbox_edits_preserve_hidden_selection(self):
        self.assertEqual(merge_visible_selection({"a", "oculto"}, {"a", "b"}, {"b"}), {"b", "oculto"})

    def test_reports_total_visible_and_hidden_counts(self):
        self.assertEqual(selection_counts({"a", "b", "oculto"}, {"a", "b", "c"}), (3, 2, 1))


if __name__ == "__main__":
    unittest.main()
