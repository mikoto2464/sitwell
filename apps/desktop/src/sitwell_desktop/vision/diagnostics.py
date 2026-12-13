"""Offline packaging diagnostic. No camera access and no uploaded data."""
import hashlib
import json
import os
import platform
import time
from pathlib import Path

from sitwell_desktop.paths import data_root, face_model_path, model_path


def verify_model(output: str, fixture: str | None = None, face_fixture: str | None = None) -> int:
    report = {"test": "Offline model load and blank frame; no webcam or user data", "passed": False}
    try:
        os.environ.setdefault("MPLCONFIGDIR", str(data_root() / "matplotlib"))
        os.environ.setdefault("MPLBACKEND", "Agg")
        import cv2
        import mediapipe as mp
        import numpy as np
        from mediapipe.tasks.python import BaseOptions, vision
        tick = time.perf_counter()
        options = vision.PoseLandmarkerOptions(base_options=BaseOptions(model_asset_path=str(model_path())),
                                               output_segmentation_masks=True)
        with vision.PoseLandmarker.create_from_options(options) as model:
            result = model.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.zeros((480, 640, 3), dtype=np.uint8)))
            first_frame_seconds = time.perf_counter() - tick
            if fixture:
                report["upper_shoulders"] = verify_shoulder_fixture(model, fixture)
        report.update({
            "passed": len(result.pose_landmarks) == 0,
            "blank_frame_poses": len(result.pose_landmarks),
            "startup_and_first_frame_seconds": round(first_frame_seconds, 3),
            "model_sha256": hashlib.sha256(model_path().read_bytes()).hexdigest(),
            "segmentation_enabled": True,
            "versions": {"python": platform.python_version(), "mediapipe": mp.__version__, "opencv": cv2.__version__},
        })
        if fixture:
            report["passed"] = report["passed"] and report["upper_shoulders"]["passed"]
        with vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(face_model_path())))) as face_model:
            blank = face_model.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.zeros((480, 640, 3), dtype=np.uint8)))
            report["blank_frame_faces"] = len(blank.face_landmarks)
            report["face_model_sha256"] = hashlib.sha256(face_model_path().read_bytes()).hexdigest()
            report["passed"] = report["passed"] and not blank.face_landmarks
            if face_fixture:
                from sitwell_desktop.vision.observations import extract_observation
                image = head_fixture_image(face_model, face_fixture)
                face = face_model.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(image, cv2.COLOR_BGR2RGB)))
                head, _, _ = extract_observation([], None, None, 640, 480, face_points=face.face_landmarks[0] if face.face_landmarks else [])
                report["face_only_without_pose"] = bool(head and head.head_visible and not head.shoulders_visible)
                report["passed"] = report["passed"] and report["face_only_without_pose"]
                from sitwell_desktop.vision.tracking import ObservationTracker
                tracker = ObservationTracker()
                live, _, original, _ = tracker.observe([], None, None, 640, 480,
                    face.face_landmarks[0] if face.face_landmarks else [], 0)
                retained, _, overlay, held = tracker.observe([], None, None, 640, 480, [], .5)
                expired, _, _, _ = tracker.observe([], None, None, 640, 480, [], 1.001)
                report["position_retention"] = bool(live and retained and held and overlay[0].held
                    and (overlay[0].x, overlay[0].y) == (original[0].x, original[0].y) and expired is None)
                report["passed"] = report["passed"] and report["position_retention"]
    except Exception as exc:
        report["error"] = str(exc)
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if report["passed"] else 1


def verify_shoulder_fixture(model, fixture):
    """Specific regression crops of the public MediaPipe pose.jpg fixture."""
    import cv2
    import mediapipe as mp

    from sitwell_desktop.posture.features import extract_features, extract_shoulder_features
    from sitwell_desktop.vision.observations import extract_observation
    from sitwell_desktop.vision.upper_shoulders import overlay_points, upper_shoulder_points
    image = cv2.imread(fixture)
    if image is None:
        raise ValueError("Fixture image cannot be read")
    image = cv2.flip(pose_fixture_frame(image), 1)
    checks = []
    for bottom in (480, 200, 210, 190):
        crop = image[:bottom].copy()
        result = model.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)))
        points = result.pose_landmarks[0] if result.pose_landmarks else []
        mask = result.segmentation_masks[0].numpy_view() if result.segmentation_masks else None
        joint, _ = extract_shoulder_features(points, 640, bottom)
        default_features, _, _ = extract_observation(points, result.pose_world_landmarks[0] if result.pose_world_landmarks else None,
                                                    None, 640, bottom)
        anchors, reason = upper_shoulder_points(points, mask, 640, bottom)
        features, reason = extract_features(overlay_points(points, anchors), 640, bottom) if anchors else (None, reason)
        checks.append({"crop_height": bottom, "joint_features_available": joint is not None,
                       "default_landmarks_available": default_features is not None,
                       "upper_features_available": features is not None, "reason": reason})
    return {"scope": "Public MediaPipe pose.jpg crops, not sitting accuracy or user data", "checks": checks,
            "default_tracking": "landmarks",
            "passed": checks[0]["upper_features_available"] and checks[0]["default_landmarks_available"]
                      and all(c["upper_features_available"] and not c["joint_features_available"] for c in checks[1:3])
                      and not checks[3]["upper_features_available"]}


def pose_fixture_frame(image):
    """Crop the public MediaPipe pose.jpg to a webcam-like head+shoulders 640x480 frame."""
    import cv2
    h, w = image.shape[:2]
    return cv2.resize(image[int(h*.20):int(h*.90), int(w*.24):int(w*.75)], (640, 480))


def head_fixture_image(face_model, fixture):
    """Crop a public face fixture so no shoulder pixels remain; letterbox it."""
    import cv2
    import mediapipe as mp
    import numpy as np
    image = cv2.imread(fixture)
    if image is None:
        raise ValueError("Face fixture image cannot be read")
    result = face_model.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(image, cv2.COLOR_BGR2RGB)))
    if not result.face_landmarks:
        raise ValueError("Public face fixture not detected")
    points = result.face_landmarks[0]
    h, w = image.shape[:2]
    left, right = min(p.x for p in points)*w, max(p.x for p in points)*w
    top, bottom = min(p.y for p in points)*h, max(p.y for p in points)*h
    margin = (right-left)*.15
    crop = image[max(0, int(top-margin)):min(h, int(bottom+margin*.2)),
                 max(0, int(left-margin)):min(w, int(right+margin))]
    scale = min(640/crop.shape[1], 480/crop.shape[0])
    crop = cv2.resize(crop, (round(crop.shape[1]*scale), round(crop.shape[0]*scale)))
    canvas = np.zeros((480, 640, 3), dtype=np.uint8)
    x, y = (640-crop.shape[1])//2, (480-crop.shape[0])//2
    canvas[y:y+crop.shape[0], x:x+crop.shape[1]] = crop
    return canvas
