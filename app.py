# app.py
import streamlit as st
import cv2
import mediapipe as mp
import numpy as np
import tempfile
import time
import threading
from streamlit_webrtc import webrtc_streamer, VideoTransformerBase, RTCConfiguration
from av import VideoFrame

from mediapipe.tasks import python
from mediapipe.tasks.python import vision
from mediapipe.framework.formats import landmark_pb2

# ---------------------------
# Config & Constants
# ---------------------------
MODEL_PATH = "model/gesture_recognizer.task"
DEBOUNCE_TIME = 1.0  # seconds between new gestures
WEBCAM_RES = (640, 480)

# ---------------------------
# MediaPipe setup
# ---------------------------
mp_hands = mp.solutions.hands
mp_drawing = mp.solutions.drawing_utils
mp_drawing_styles = mp.solutions.drawing_styles


def create_gesture_recognizer(running_mode=vision.RunningMode.IMAGE):
    """Create a MediaPipe Gesture Recognizer safely."""
    try:
        base_options = python.BaseOptions(model_asset_path=MODEL_PATH)
        options = vision.GestureRecognizerOptions(
            base_options=base_options,
            running_mode=running_mode,
            num_hands=2
        )
        recognizer = vision.GestureRecognizer.create_from_options(options)
        return recognizer
    except Exception as e:
        st.error(f"❌ Failed to load model: {e}")
        return None


# ---------------------------
# Session state
# ---------------------------
if "current_word" not in st.session_state:
    st.session_state.current_word = ""
if "last_gesture" not in st.session_state:
    st.session_state.last_gesture = None
if "last_gesture_time" not in st.session_state:
    st.session_state.last_gesture_time = 0.0

gesture_lock = threading.Lock()


# ---------------------------
# ASYNC Live Stream Transformer
# ---------------------------
class LiveGestureTransformer(VideoTransformerBase):
    def __init__(self, lock: threading.Lock):
        self.lock = lock
        self.result_lock = threading.Lock()
        self.latest_result = None
        self.last_gesture = None
        self.last_gesture_time = 0.0

        base_options = python.BaseOptions(model_asset_path=MODEL_PATH)
        options = vision.GestureRecognizerOptions(
            base_options=base_options,
            running_mode=vision.RunningMode.LIVE_STREAM,
            result_callback=self._on_result,
            num_hands=2
        )
        self.recognizer = vision.GestureRecognizer.create_from_options(options)

    def _on_result(self, result: vision.GestureRecognizerResult, output_image: mp.Image, timestamp_ms: int):
        # save latest recognition result safely
        with self.result_lock:
            self.latest_result = result

    def recv(self, frame: VideoFrame) -> VideoFrame:
        img = frame.to_ndarray(format="bgr24")
        img = cv2.resize(img, WEBCAM_RES)
        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=img_rgb)

        # Send frame asynchronously
        timestamp_ms = int(time.time() * 1000)
        try:
            self.recognizer.recognize_async(mp_image, timestamp_ms)
        except Exception as e:
            print(f"[Recognizer Error] {e}")

        # Use the latest result for drawing
        with self.result_lock:
            result = self.latest_result

        if result and result.gestures:
            for i, gesture_list in enumerate(result.gestures):
                if not gesture_list:
                    continue

                top_gesture = gesture_list[0]
                gesture_name = top_gesture.category_name
                score = top_gesture.score

                try:
                    landmarks = result.hand_landmarks[i]
                    hand_landmarks_proto = landmark_pb2.NormalizedLandmarkList()
                    for lm in landmarks:
                        hand_landmarks_proto.landmark.add(
                            x=lm.x, y=lm.y, z=lm.z)
                    mp_drawing.draw_landmarks(
                        img,
                        hand_landmarks_proto,
                        mp_hands.HAND_CONNECTIONS,
                        mp_drawing_styles.get_default_hand_landmarks_style(),
                        mp_drawing_styles.get_default_hand_connections_style()
                    )
                    x = int(landmarks[0].x * img.shape[1])
                    y = int(landmarks[0].y * img.shape[0])
                except Exception:
                    x, y = 10, 30

                cv2.putText(img, f"{gesture_name} ({score:.2f})", (x, y - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

                # Debounce + update text
                now = time.time()
                with self.lock:
                    if gesture_name and gesture_name not in ["None", ""]:
                        if (gesture_name != self.last_gesture) or (now - self.last_gesture_time > DEBOUNCE_TIME):
                            st.session_state.current_word += gesture_name + " "
                            self.last_gesture = gesture_name
                            self.last_gesture_time = now

        return VideoFrame.from_ndarray(img, format="bgr24")


# ---------------------------
# Uploaded video processor
# ---------------------------
def process_uploaded_video(uploaded_file, placeholder, lock: threading.Lock):
    recognizer = create_gesture_recognizer()
    if not recognizer:
        return

    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as t:
        t.write(uploaded_file.read())
        video_path = t.name

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        st.error("Error: Could not open uploaded video.")
        return

    with lock:
        st.session_state.current_word = ""
        st.session_state.last_gesture = None
        st.session_state.last_gesture_time = 0.0

    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break

        frame = cv2.resize(frame, WEBCAM_RES)
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)

        try:
            recognition_result = recognizer.recognize(mp_image)
        except Exception as e:
            st.error(f"Recognition error: {e}")
            break

        if recognition_result.gestures:
            for i, gesture_list in enumerate(recognition_result.gestures):
                if not gesture_list:
                    continue
                top_gesture = gesture_list[0]
                gesture_name = top_gesture.category_name
                score = top_gesture.score

                try:
                    landmarks = recognition_result.hand_landmarks[i]
                    hand_landmarks_proto = landmark_pb2.NormalizedLandmarkList()
                    for lm in landmarks:
                        hand_landmarks_proto.landmark.add(
                            x=lm.x, y=lm.y, z=lm.z)
                    mp_drawing.draw_landmarks(
                        frame,
                        hand_landmarks_proto,
                        mp_hands.HAND_CONNECTIONS,
                        mp_drawing_styles.get_default_hand_landmarks_style(),
                        mp_drawing_styles.get_default_hand_connections_style()
                    )
                    x = int(landmarks[0].x * frame.shape[1])
                    y = int(landmarks[0].y * frame.shape[0])
                except Exception:
                    x, y = 10, 30

                cv2.putText(frame, f"{gesture_name} ({score:.2f})", (x, y - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

                now = time.time()
                with lock:
                    if gesture_name and gesture_name not in ["None", ""]:
                        if (gesture_name != st.session_state.last_gesture) or (now - st.session_state.last_gesture_time > DEBOUNCE_TIME):
                            st.session_state.current_word += gesture_name + " "
                            st.session_state.last_gesture = gesture_name
                            st.session_state.last_gesture_time = now

        placeholder.image(cv2.cvtColor(
            frame, cv2.COLOR_BGR2RGB), channels="RGB")

    cap.release()


# ---------------------------
# Streamlit UI
# ---------------------------
st.set_page_config(page_title="Sign Language Recognition", layout="wide")
st.title("🖐️ Sign Language Recognition System")

# Sidebar
st.sidebar.header("📜 Recognized Text & Controls")
st.sidebar.markdown(
    "Recognizes hand gestures with **MediaPipe** using a pre-trained model.")

st.sidebar.markdown(
    "Available gestures: `None`, `Closed_Fist`, `Open_Palm`, `Pointing_Up`, `Thumb_Up`, `Thumb_Down`, `Victory`, `ILoveYou`"
)

with gesture_lock:
    word_to_display = st.session_state.current_word

text_area = st.sidebar.text_area(
    "Recognized Text", value=word_to_display, height=140, key="word_display")

if st.sidebar.button("Clear Text"):
    with gesture_lock:
        st.session_state.current_word = ""
        st.session_state.last_gesture = None
        st.session_state.last_gesture_time = 0.0
    st.experimental_rerun()

st.sidebar.markdown("---")
st.sidebar.info(
    "If webcam freezes, ensure your browser allows camera access and no other app is using it.")

# ---------------------------
# Main Layout
# ---------------------------
col1, col2 = st.columns([1, 1])

with col1:
    st.header("🎥 Live Webcam Feed")
    st.write(
        "Click **Start** to turn on webcam. Gestures update live on the left sidebar.")

    rtc_config = RTCConfiguration(
        {"iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]})

    webrtc_streamer(
        key="sign_lang_live",
        video_transformer_factory=lambda: LiveGestureTransformer(
            lock=gesture_lock),
        rtc_configuration=rtc_config,
        media_stream_constraints={"video": True, "audio": False},
        async_processing=True,
    )

with col2:
    st.header("📂 Upload a Video")
    uploaded_file = st.file_uploader(
        "Select a video file", type=["mp4", "avi", "mov"])
    video_placeholder = st.empty()

    if uploaded_file is not None:
        video_placeholder.video(uploaded_file)
        if st.button("Process Uploaded Video"):
            with st.spinner("Processing video..."):
                process_uploaded_video(
                    uploaded_file, video_placeholder, lock=gesture_lock)
            st.success("✅ Video processed successfully!")

# Footer
st.markdown("---")
st.markdown(
    "💡 **Tips:**\n"
    "- Ensure `model/gesture_recognizer.task` exists and is correct.\n"
    "- Use clear lighting and background.\n"
    "- Keep your hand centered in the camera view.\n"
)
