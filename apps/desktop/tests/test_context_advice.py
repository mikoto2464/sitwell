import pytest
from sitwell_desktop.posture.engine import Decision
from sitwell_desktop.wellbeing import posture_advice


def decision(**metrics):
    return Decision("deviating", "", "", reasons=["change"], calibrated=True, metrics=metrics)


@pytest.mark.parametrize("metrics,word", [
    ({"head_only": 1, "condition_face_horizontal": 1, "face_horizontal": .5}, "右"),
    ({"head_only": 1, "condition_face_horizontal": 1, "face_horizontal": -.5}, "左"),
    ({"condition_head_drop": 1}, "更低"),
    ({"condition_face_vertical": 1, "face_vertical": -.5}, "更高"),
    ({"condition_face_roll_change": 1}, "侧倾"),
    ({"condition_shoulder_tilt": 1}, "肩线"),
    ({"condition_face_yaw_change": 1}, "朝向"),
    ({"condition_head_forward": 1}, "估计"),
    ({"condition_shoulder_sink": 1, "shoulder_sink": .5}, "整体"),
])
def test_suggestions_follow_observed_case(metrics, word):
    title, body, steps = posture_advice(decision(**metrics))
    assert word in title and body and 1 <= len(steps) <= 2


def test_whole_frame_distance_change_does_not_get_called_slouching():
    title, body, steps = posture_advice(decision(condition_approach_ratio=1, approach_ratio=1.25,
        face_distance_change=.25, condition_head_drop=1))
    assert "距离" in title and "同时变大" in body
    assert "重新校准" in steps[-1]


def test_unified_actions_and_recovery_remove_corrective_advice():
    sample = decision(condition_head_drop=1)
    assert "书本" in posture_advice(sample, mode="reading")[2][0]
    assert "屏幕" in posture_advice(sample, mode="screen")[2][0]
    sample.reasons = []
    assert "未达到提醒条件" in posture_advice(sample)[0]
    assert posture_advice(sample)[2] == ()
    assert posture_advice(Decision("tracking", "", ""))[2] == ()


def test_head_only_never_uses_shoulder_recommendations():
    sample = decision(head_only=1, condition_shoulder_tilt=1, condition_shoulder_sink=1)
    assert posture_advice(sample)[2] == ()
