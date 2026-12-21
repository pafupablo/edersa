"""Helpers for persistent multi-row selections across changing filters."""


def selection_action(current_ids, visible_ids, action):
    current, visible = set(current_ids), set(visible_ids)
    if action == "all_visible":
        return current | visible
    if action == "none":
        return set()
    if action == "invert_visible":
        return (current - visible) | (visible - current)
    raise ValueError(f"Acción de selección desconocida: {action}")


def merge_visible_selection(current_ids, visible_ids, checked_ids):
    """Replace only the visible portion, preserving selections hidden by filters."""
    current, visible, checked = set(current_ids), set(visible_ids), set(checked_ids)
    return (current - visible) | (checked & visible)


def selection_counts(selected_ids, visible_ids):
    selected, visible = set(selected_ids), set(visible_ids)
    return len(selected), len(selected & visible), len(selected - visible)
