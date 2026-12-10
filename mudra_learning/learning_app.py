from flask import Flask, render_template, Response, jsonify, request
import cv2
import mediapipe as mp
import pickle
import pandas as pd
import numpy as np
import json
import re
from collections import deque, Counter

# ==========================================
# CONFIGURATION
# ==========================================
SINGLE_MODEL_FILE = "segmented_hand_pose_model.pkl"
DOUBLE_MODEL_FILE = "double_hand_model.pkl"
REF_FILE = "mudra_references.json"  # Required for guidance

# TUNING
STABILITY_FRAMES = 8
CONFIDENCE_THRESHOLD = 0.5
DETECTION_CONFIDENCE = 0.3
TRACKING_CONFIDENCE = 0.5
FEEDBACK_BUFFER_SIZE = 12

app = Flask(__name__)

# GLOBAL STATE
state = {
    "prediction": "Show Hand",
    "confidence": 0.0,
    "hand_count": 0,
    "target_mudra": None,
    "feedback": "Align your hand..."
}

# --- LOAD RESOURCES ---
models = {}
try:
    with open(SINGLE_MODEL_FILE, 'rb') as f:
        models['single'] = pickle.load(f)
    print("✅ Single Model Loaded")
except FileNotFoundError:
    print(f"⚠️ {SINGLE_MODEL_FILE} missing")

try:
    with open(DOUBLE_MODEL_FILE, 'rb') as f:
        models['double'] = pickle.load(f)
    print("✅ Double Model Loaded")
except FileNotFoundError:
    print(f"⚠️ {DOUBLE_MODEL_FILE} missing")

mudra_refs = {}
try:
    with open(REF_FILE, 'r') as f:
        mudra_refs = json.load(f)
    print(f"✅ Loaded references for {len(mudra_refs)} mudras")
except FileNotFoundError:
    print("⚠️ mudra_references.json missing. Guidance will not work.")

try:
    mp_hands = mp.solutions.hands
    mp_drawing = mp.solutions.drawing_utils
except AttributeError:
    class MockHands:
        class Hands:
            def __init__(self, *args, **kwargs): pass
            def __enter__(self): return self
            def __exit__(self, exc_type, exc_val, exc_tb): pass
            def process(self, image):
                class MockResult:
                    multi_hand_landmarks = None
                return MockResult()
        HAND_CONNECTIONS = frozenset()
    class MockDrawingUtils:
        def draw_landmarks(self, *args, **kwargs): pass
    mp_hands = MockHands()
    mp_drawing = MockDrawingUtils()
history_deque = deque(maxlen=STABILITY_FRAMES)
feedback_deque = deque(maxlen=FEEDBACK_BUFFER_SIZE)


# --- HELPER FUNCTIONS ---
def get_clean_name(raw_name):
    return re.split(r'[\(_]', raw_name)[0].strip()


def calc_angle(a, b, c):
    a = np.array([a.x, a.y])
    b = np.array([b.x, b.y])
    c = np.array([c.x, c.y])
    radians = np.arctan2(c[1] - b[1], c[0] - b[0]) - np.arctan2(a[1] - b[1], a[0] - b[0])
    angle = np.abs(radians * 180.0 / np.pi)
    if angle > 180.0:
        angle = 360 - angle
    return angle


def extract_angles(lm):
    angles = []
    # 0,1: Thumb
    angles.append(calc_angle(lm[1], lm[2], lm[3])); angles.append(calc_angle(lm[2], lm[3], lm[4]))
    # 2,3: Index
    angles.append(calc_angle(lm[0], lm[5], lm[6])); angles.append(calc_angle(lm[5], lm[6], lm[7]))
    # 4,5: Middle
    angles.append(calc_angle(lm[0], lm[9], lm[10])); angles.append(calc_angle(lm[9], lm[10], lm[11]))
    # 6,7: Ring
    angles.append(calc_angle(lm[0], lm[13], lm[14])); angles.append(calc_angle(lm[13], lm[14], lm[15]))
    # 8,9: Pinky
    angles.append(calc_angle(lm[0], lm[17], lm[18])); angles.append(calc_angle(lm[17], lm[18], lm[19]))
    # 10-13: Spreads
    angles.append(calc_angle(lm[4], lm[0], lm[8]))
    angles.append(calc_angle(lm[8], lm[0], lm[12]))
    angles.append(calc_angle(lm[12], lm[0], lm[16]))
    angles.append(calc_angle(lm[16], lm[0], lm[20]))
    return angles


# --- FEEDBACK LOGIC ---
def generate_feedback(current_angles, target_name):
    # Handle partial matches (e.g., if target is "Chin Mudra" but JSON has "Chin")
    if target_name not in mudra_refs:
        # Optional: Try to find a partial match
        return f"Reference for {target_name} not found"

    ideal = mudra_refs[target_name]

    fingers = {
        "Thumb": [0, 1],
        "Index Finger": [2, 3],
        "Middle Finger": [4, 5],
        "Ring Finger": [6, 7],
        "Pinky": [8, 9]
    }

    global_max_error = 0
    worst_finger_name = None
    final_action = ""

    for finger_name, indices in fingers.items():
        finger_total_diff = 0
        valid_joints = 0

        for i in indices:
            key = f"angle_{i}"
            if key in ideal:
                diff = current_angles[i] - ideal[key]
                finger_total_diff += diff
                valid_joints += 1

        if valid_joints == 0: continue

        avg_finger_error = finger_total_diff / valid_joints

        if abs(avg_finger_error) > 30:
            if abs(avg_finger_error) > global_max_error:
                global_max_error = abs(avg_finger_error)
                worst_finger_name = finger_name
                if avg_finger_error < 0:
                    final_action = "Straighten"
                else:
                    final_action = "Bend"

    if worst_finger_name:
        return f"{final_action} your {worst_finger_name}"
    else:
        return "Perfect! Hold position."


def generate_frames():
    global state
    cap = cv2.VideoCapture(0)

    with mp_hands.Hands(model_complexity=1, min_detection_confidence=DETECTION_CONFIDENCE,
                        min_tracking_confidence=TRACKING_CONFIDENCE, max_num_hands=2) as hands:
        while True:
            success, frame = cap.read()
            if not success: break

            frame = cv2.flip(frame, 1)
            image_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = hands.process(image_rgb)

            current_pred = None

            if results.multi_hand_landmarks:
                state["hand_count"] = len(results.multi_hand_landmarks)

                # --- GUIDANCE LOGIC ---
                live_angles = extract_angles(results.multi_hand_landmarks[0].landmark)

                if state["target_mudra"]:
                    raw_advice = generate_feedback(live_angles, state["target_mudra"])
                    feedback_deque.append(raw_advice)

                    # Smooth feedback
                    if len(feedback_deque) > 0:
                        most_common_advice = Counter(feedback_deque).most_common(1)[0][0]
                        state["feedback"] = most_common_advice
                # ----------------------

                for hand_landmarks in results.multi_hand_landmarks:
                    mp_drawing.draw_landmarks(frame, hand_landmarks, mp_hands.HAND_CONNECTIONS)

                try:
                    num_hands = len(results.multi_hand_landmarks)

                    if num_hands == 1 and 'single' in models:
                        angles = extract_angles(results.multi_hand_landmarks[0].landmark)
                        df = pd.DataFrame([angles], columns=[f'angle_{i}' for i in range(14)])
                        current_pred = models['single'].predict(df)[0]

                    elif num_hands == 2 and 'double' in models:
                        h1 = extract_angles(results.multi_hand_landmarks[0].landmark)
                        h2 = extract_angles(results.multi_hand_landmarks[1].landmark)
                        cols = [f'A_angle_{i}' for i in range(14)] + [f'B_angle_{i}' for i in range(14)]
                        df1 = pd.DataFrame([h1 + h2], columns=cols)
                        p1 = models['double'].predict_proba(df1).max()
                        df2 = pd.DataFrame([h2 + h1], columns=cols)
                        p2 = models['double'].predict_proba(df2).max()
                        current_pred = models['double'].predict(df1)[0] if p1 > p2 else models['double'].predict(df2)[0]

                    if current_pred:
                        history_deque.append(current_pred)
                        if len(history_deque) >= 2:
                            most_common = Counter(history_deque).most_common(1)[0]
                            clean_name = get_clean_name(most_common[0])
                            confidence = round((most_common[1] / len(history_deque)) * 100, 1)

                            state["prediction"] = clean_name
                            state["confidence"] = confidence
                except:
                    pass
            else:
                state["hand_count"] = 0
                state["prediction"] = "Show Hand"
                state["confidence"] = 0.0
                state["feedback"] = "Show hand to camera"
                history_deque.clear()
                # feedback_deque.clear() # Optional: Clear if you want instant reset

            ret, buffer = cv2.imencode('.jpg', frame)
            yield (b'--frame\r\n' b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
    cap.release()


# ==========================================
# ROUTES (UPDATED)
# ==========================================

@app.route('/')
def home():
    return "Receiver App Running on Port 5001. Waiting for 'Start Practice' command."

# 🔴 IMPORTANT: This route now accepts query parameters (?mudra=Pataka)
@app.route('/practice')
def practice():
    # 1. Get the mudra name
    target_mudra = request.args.get('mudra', 'Unknown Mudra')
    
    # 2. Update State
    state["target_mudra"] = target_mudra
    state["feedback"] = f"Align hand for {target_mudra}"
    feedback_deque.clear()
    
    print(f"🚀 Practice Session Started for: {target_mudra}")
    
    # 3. PASS THE MISSING 'details' VARIABLE
    return render_template('practice.html', 
                           target_name=target_mudra, 
                           details={"description": "Align your hand to match the reference."} 
                          )

@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/status')
def status():
    return jsonify(state)

if __name__ == "__main__":
    # Ensure this port matches what you put in your JavaScript (5001)
    app.run(debug=True, port=5001)