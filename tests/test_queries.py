"""Guards on the GraphQL query strings (structure, not a live call)."""

from __future__ import annotations

from golf_coach import queries


def test_session_measurements_covers_range_activities():
    # verify_training_progress runs SESSION_MEASUREMENTS; the range is the
    # primary venue, so range activities must resolve their strokes (or a plan
    # targeting a range-captured metric can never be graded).
    q = queries.SESSION_MEASUREMENTS
    assert "RangePracticeActivity" in q
    assert "RangeFindMyDistanceActivity" in q
    # The metrics a range bay captures and a plan may target.
    for field in ("carry", "totalSide", "curve", "spinAxis", "ballSpeed", "launchDirection"):
        assert field in q


def test_list_sessions_exposes_clubs_for_prefilter():
    # The verify path pre-filters candidate sessions by the clubs already in the
    # list response — so the list query must select them.
    assert "clubs" in queries.LIST_SESSIONS


def test_get_session_selects_trajectory_fields_everywhere():
    # The side-view flight reconstruction (visualize.py) needs these fields for
    # every activity kind a session can be — not just RangePracticeActivity.
    # 8 = 7 session kinds + CoursePlay hole shots.
    q = queries.GET_SESSION
    for field in ("maxHeight", "hangTime", "launchDirection", "landingAngle"):
        assert q.count(field) >= 8, f"{field} missing from some GET_SESSION kinds"


# Types of the `time` field on each shot type, from Trackman's schema: the range
# types return a nullable `DateTime`, the bay/sim types a non-null `DateTime!`.
# GraphQL rejects a query that selects both under one response name.
_RANGE_FRAGMENTS = ("RangePracticeActivity", "RangeFindMyDistanceActivity")


def _fragment(query: str, type_name: str) -> str:
    """The body of `... on <type_name> { ... }`, braces balanced."""
    start = query.index("{", query.index(f"... on {type_name} "))
    depth = 0
    for i in range(start, len(query)):
        depth += {"{": 1, "}": -1}.get(query[i], 0)
        if depth == 0:
            return query[start : i + 1]
    raise AssertionError(f"unbalanced fragment for {type_name}")


def test_get_session_does_not_mix_nullable_and_non_null_stroke_time():
    # Regression: Trackman answered every `session` call with "Fields `time`
    # conflict because they return conflicting types `DateTime` and `DateTime!`".
    for name in _RANGE_FRAGMENTS:
        strokes = _fragment(queries.GET_SESSION, name).split("strokes", 1)[1]
        assert "rangeTime: time" in strokes, name
    for name in ("MapMyBagSessionActivity", "ShotAnalysisSessionActivity",
                 "SimulatorSessionActivity", "VirtualRangeSessionActivity",
                 "SessionActivity"):
        strokes = _fragment(queries.GET_SESSION, name).split("strokes", 1)[1]
        assert "rangeTime" not in strokes and "time club" in strokes, name


def test_session_node_restores_stroke_time():
    node = queries.session_node({"node": {"strokes": [
        {"rangeTime": "2026-06-01T10:00:00Z", "club": "Driver"},
        {"time": "2026-06-01T10:01:00Z", "club": "Driver"},
    ]}})
    assert [s["time"] for s in node["strokes"]] == [
        "2026-06-01T10:00:00Z", "2026-06-01T10:01:00Z"]
    assert all("rangeTime" not in s for s in node["strokes"])
    assert queries.session_node({"node": None}) == {}
    assert queries.session_node({"node": {"scorecard": {}}}) == {"scorecard": {}}


def test_rounds_and_session_ask_for_the_other_players():
    for q in (queries.COURSE_ROUNDS, queries.GET_SESSION):
        others = q[q.index("otherPlayersScorecards"):]
        assert "includeCurrentPlayer: false" in others
        for field in ("name", "grossScore", "outScore", "inScore", "holeNumber", "putts"):
            assert field in others
        # A playing partner's score is part of the shared round; their contact
        # details and account ids are not ours to fetch.
        for private in ("email", "dbId", "picture", "birth", "measurement"):
            assert private not in others.split("shots {")[0]


def test_all_course_rounds_never_mentions_completed():
    # `isCompleted` is a field we read; the `completed` argument must be gone.
    assert "$completed" in queries.COURSE_ROUNDS
    assert "completed:" not in queries.ALL_COURSE_ROUNDS
    assert "$completed" not in queries.ALL_COURSE_ROUNDS
    assert "$skip: Int, $take: Int)" in queries.ALL_COURSE_ROUNDS
