"""Supplementary synthetic F1 persisted parent-history experiment, exact91ddfa3."""

from sqlalchemy.orm import Session

from aram_backend.domain.workspace_plan import Change
from aram_backend.services.note_engine import evaluate_workspace_note
from aram_backend.services.workspace_editing import apply_change
from aram_backend.services.workspace_identity import reconstruct
from test_workspace_editing import _graph_year
from test_workspace_identity import identity_engine as identity_engine


def test_persisted_root_child_move_history_and_actual_value(identity_engine):
    engine = identity_engine
    year, eight, original = _graph_year(engine)
    ids = original["document"]["identities"]
    source = original["document"]["source"]["notes"]
    number_uuid = {n["number"]: ids[n["identity"]] for n in source}
    target = ids[f"legacy-note:{eight}"]
    saved = [original]
    for key, parent, position in (
        ("root-to-child", number_uuid["7"], 0),
        ("child-other-root", number_uuid["9"], 0),
        ("child-to-root", None, 7),
    ):
        before = saved[-1]
        saved.append(
            apply_change(
                engine,
                year,
                before["revision"],
                before["digest"],
                "synthetic-history-actor",
                key,
                Change("move", target, parent=parent, position=position),
            )
        )
    with Session(engine) as session:
        for i, receipt in enumerate(saved):
            assert reconstruct(session, year, receipt["revision"]) == receipt
            assert (
                evaluate_workspace_note(session, year, receipt["revision"], number_uuid["10"])[
                    "rows"
                ][0]["value"]
                == "9007199254740998"
            )
            if i:
                expected = (number_uuid["7"], number_uuid["9"], None)[i - 1]
                node = next(
                    n for n in receipt["document"]["editor_graph"]["notes"] if n["id"] == target
                )
                assert node["parent"] == expected
                assert node["rows"]
