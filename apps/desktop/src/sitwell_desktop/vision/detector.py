"""MediaPipe Pose Landmarker Lite + Face Landmarker in VIDEO running mode."""
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

POSE_CONFIDENCE = 0.6
"""min_pose_detection / presence / tracking confidence."""
FACE_CONFIDENCE = 0.6
"""min_face_detection / presence / tracking confidence."""


@dataclass
class Detection:
    points: list            # 33 normalized pose landmarks, or []
    world: Any              # 33 pose world landmarks (metres, hip-centred), or None
    mask: Any               # segmentation probability (H, W) for upper_contour, else None
    face_points: list       # 478 normalized face-mesh landmarks, or []


class LandmarkDetector:
    """Owns both models. ``detect`` timestamps must be strictly increasing (ms)."""

    def __init__(self, pose_model, face_model=None, tracking_method="landmarks"):
        from sitwell_desktop.paths import data_root, face_model_path
        os.environ.setdefault("MPLCONFIGDIR", str(data_root() / "matplotlib"))
        os.environ.setdefault("MPLBACKEND", "Agg")
        import mediapipe as mp
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision

        pose_model = Path(pose_model) if pose_model is not None else None
        face_model = Path(face_model) if face_model is not None else face_model_path()
        if pose_model is None or not pose_model.exists():
            raise RuntimeError("缺少姿态模型，请运行「安装依赖.bat」下载模型。")
        if not face_model.exists():
            raise RuntimeError("缺少人脸模型，请运行「安装依赖.bat」下载模型。")
        self._mp = mp
        self._pose = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=str(pose_model)),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=1,
            min_pose_detection_confidence=POSE_CONFIDENCE,
            min_pose_presence_confidence=POSE_CONFIDENCE,
            min_tracking_confidence=POSE_CONFIDENCE,
            output_segmentation_masks=tracking_method == "upper_contour",
        ))
        try:
            self._face = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
                base_options=python.BaseOptions(model_asset_path=str(face_model)),
                running_mode=vision.RunningMode.VIDEO, num_faces=1,
                min_face_detection_confidence=FACE_CONFIDENCE, min_face_presence_confidence=FACE_CONFIDENCE,
                min_tracking_confidence=FACE_CONFIDENCE))
        except Exception:
            self._pose.close()
            raise

    def detect(self, rgb, timestamp_ms: int) -> Detection:
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        pose = self._pose.detect_for_video(image, timestamp_ms)
        face = self._face.detect_for_video(image, timestamp_ms)
        return Detection(
            points=pose.pose_landmarks[0] if pose.pose_landmarks else [],
            world=pose.pose_world_landmarks[0] if pose.pose_world_landmarks else None,
            mask=pose.segmentation_masks[0].numpy_view() if pose.segmentation_masks else None,
            face_points=face.face_landmarks[0] if face.face_landmarks else [],
        )

    def close(self):
        self._pose.close()
        self._face.close()
