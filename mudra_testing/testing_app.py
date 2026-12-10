from flask import Flask, render_template, Response, jsonify, request
import cv2
import mediapipe as mp
import pickle
import pandas as pd
import numpy as np
import re
import time
from collections import deque, Counter
import firebase_admin
from firebase_admin import credentials, firestore

# ==========================================
# CONFIGURATION
# ==========================================
SINGLE_MODEL_FILE = "segmented_hand_pose_model.pkl"
DOUBLE_MODEL_FILE = "double_hand_model.pkl"
FIREBASE_KEY = "serviceAccountKey.json"

STABILITY_FRAMES = 8        
CONFIDENCE_THRESHOLD = 0.5  
DETECTION_CONFIDENCE = 0.3  
TRACKING_CONFIDENCE = 0.5   

app = Flask(__name__)

# --- FIREBASE SETUP ---
db = None
try:
    cred = credentials.Certificate(FIREBASE_KEY)
    firebase_admin.initialize_app(cred)
    db = firestore.client()
    print("✅ Firebase Connected")
except Exception as e:
    print(f"⚠️ Firebase Error: {e}")

# GLOBAL TEST STATE
test_state = {
    "is_active": False,
    "mudra_sequence": [],
    "current_index": 0,
    "current_target": None,
    "completed": False,
    "start_time": 0,
    "test_id": None,
    "user_id": None, # Stores the User ID
    "scores": [] 
}

# --- LOAD MODELS ---
models = {}
try:
    with open(SINGLE_MODEL_FILE, 'rb') as f: models['single'] = pickle.load(f)
except: pass
try:
    with open(DOUBLE_MODEL_FILE, 'rb') as f: models['double'] = pickle.load(f)
except: pass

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

# --- MATH HELPER FUNCTIONS ---
def get_clean_name(raw_name): return re.split(r'[\(_]', raw_name)[0].strip()

def calc_angle(a, b, c):
    a = np.array([a.x, a.y]); b = np.array([b.x, b.y]); c = np.array([c.x, c.y])
    radians = np.arctan2(c[1]-b[1], c[0]-b[0]) - np.arctan2(a[1]-b[1], a[0]-b[0])
    angle = np.abs(radians*180.0/np.pi)
    if angle > 180.0: angle = 360 - angle
    return angle

def extract_angles(lm):
    angles = []
    # Thumb
    angles.append(calc_angle(lm[1], lm[2], lm[3])); angles.append(calc_angle(lm[2], lm[3], lm[4]))
    # Index
    angles.append(calc_angle(lm[0], lm[5], lm[6])); angles.append(calc_angle(lm[5], lm[6], lm[7]))
    # Middle
    angles.append(calc_angle(lm[0], lm[9], lm[10])); angles.append(calc_angle(lm[9], lm[10], lm[11]))
    # Ring
    angles.append(calc_angle(lm[0], lm[13], lm[14])); angles.append(calc_angle(lm[13], lm[14], lm[15]))
    # Pinky
    angles.append(calc_angle(lm[0], lm[17], lm[18])); angles.append(calc_angle(lm[17], lm[18], lm[19]))
    # Spreads
    angles.append(calc_angle(lm[4], lm[0], lm[8]))
    angles.append(calc_angle(lm[8], lm[0], lm[12]))
    angles.append(calc_angle(lm[12], lm[0], lm[16]))
    angles.append(calc_angle(lm[16], lm[0], lm[20]))
    return angles

def predict_frame(results):
    if not results.multi_hand_landmarks: return None, 0
    try:
        num_hands = len(results.multi_hand_landmarks)
        if num_hands == 1 and 'single' in models:
            angles = extract_angles(results.multi_hand_landmarks[0].landmark)
            df = pd.DataFrame([angles], columns=[f'angle_{i}' for i in range(14)])
            return models['single'].predict(df)[0], models['single'].predict_proba(df).max()
        elif num_hands == 2 and 'double' in models:
            h1 = extract_angles(results.multi_hand_landmarks[0].landmark)
            h2 = extract_angles(results.multi_hand_landmarks[1].landmark)
            cols = [f'A_angle_{i}' for i in range(14)] + [f'B_angle_{i}' for i in range(14)]
            df1 = pd.DataFrame([h1 + h2], columns=cols)
            p1 = models['double'].predict_proba(df1).max()
            df2 = pd.DataFrame([h2 + h1], columns=cols)
            p2 = models['double'].predict_proba(df2).max()
            if p1 > p2: return models['double'].predict(df1)[0], p1
            else: return models['double'].predict(df2)[0], p2
    except: return None, 0
    return None, 0

def generate_frames():
    global test_state
    cap = cv2.VideoCapture(0)
    with mp_hands.Hands(min_detection_confidence=0.5, min_tracking_confidence=0.5, max_num_hands=2) as hands:
        while True:
            success, frame = cap.read()
            if not success: break
            frame = cv2.flip(frame, 1)
            image_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = hands.process(image_rgb)
            
            if results.multi_hand_landmarks:
                for hand_landmarks in results.multi_hand_landmarks:
                    mp_drawing.draw_landmarks(frame, hand_landmarks, mp_hands.HAND_CONNECTIONS)
            
            if test_state["is_active"] and not test_state["completed"]:
                pred_raw, conf = predict_frame(results)
                if pred_raw:
                    history_deque.append(pred_raw)
                    if len(history_deque) == STABILITY_FRAMES:
                        most_common = Counter(history_deque).most_common(1)[0]
                        pred_clean = get_clean_name(most_common[0])
                        consistency = most_common[1] / STABILITY_FRAMES
                        
                        target = test_state["current_target"]
                        
                        if pred_clean == target and consistency >= CONFIDENCE_THRESHOLD:
                            # Record Score
                            current_score = round(conf * 100, 1)
                            test_state["scores"].append(current_score)
                            
                            test_state["current_index"] += 1
                            history_deque.clear()
                            
                            if test_state["current_index"] >= len(test_state["mudra_sequence"]):
                                test_state["completed"] = True
                                test_state["current_target"] = "ALL DONE"
                            else:
                                test_state["current_target"] = test_state["mudra_sequence"][test_state["current_index"]]

            ret, buffer = cv2.imencode('.jpg', frame)
            yield (b'--frame\r\n' b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
    cap.release()

# --- ROUTES ---

@app.route('/')
def menu():
    # Simple menu showing it is running
    return "Testing App Running (Port 5002). Waiting for external test requests."

# 🟢 START TEST: Accepts 'userId' from URL
@app.route('/start_test_external')
def start_test_external():
    global test_state
    
    # 1. Get query params
    mudras_str = request.args.get('mudras', '')
    course_id = request.args.get('courseId', 'Unknown_Course')
    user_id = request.args.get('userId', None) # Capture User ID
    
    # 2. Parse Mudra List
    if mudras_str:
        mudra_sequence = mudras_str.split(',')
    else:
        mudra_sequence = ["Pataka"] # Fallback

    print(f"🚀 Starting Test | User: {user_id} | Course: {course_id}")

    # 3. Initialize Test State
    test_state = {
        "is_active": True,
        "mudra_sequence": mudra_sequence,
        "current_index": 0,
        "current_target": mudra_sequence[0],
        "completed": False,
        "test_id": course_id, 
        "user_id": user_id, 
        "start_time": time.time(),
        "scores": [] 
    }
    history_deque.clear()
    
    return render_template('active_test.html')

@app.route('/status')
def status():
    return jsonify({
        "target": test_state["current_target"],
        "index": test_state["current_index"],
        "total": len(test_state["mudra_sequence"]),
        "completed": test_state["completed"]
    })

# 🟢 SUBMIT TEST: Updates User's "completed" array in Firestore
# 🟢 SUBMIT TEST: Just calculates score and renders the result page
@app.route('/submit_test')
def submit_test():
    # 1. Calculate Duration & Score
    duration = round(time.time() - test_state["start_time"], 1)
    scores = test_state["scores"]
    final_score = round(sum(scores) / len(scores), 1) if scores else 0
    
    course_id = test_state.get('test_id')
    
    # 2. Pass data to the template (HTML)
    # We do NOT update Firebase here. We let learn.js do it.
    return render_template('test_result.html', score=final_score, course_id=course_id, time=duration)

@app.route('/video_feed')
def video_feed(): return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

# 🟢 CERTIFICATE PAGE: Fetches Course Name from DB and renders certificate
@app.route('/get_certificate')
def get_certificate():
    # 1. Get Params passed from the Result Page
    course_id = request.args.get('courseId')
    score = request.args.get('score')
    
    # 2. Fetch Course Name from Firebase using courseId
    course_name = course_id # Default fallback to ID
    try:
        if db and course_id:
            doc = db.collection('Courses').document(course_id).get()
            if doc.exists:
                data = doc.to_dict()
                # Try to find 'name', 'title', or 'Title'
                course_name = data.get('name') or data.get('title') or data.get('Title') or course_id
    except Exception as e:
        print(f"Error fetching course name from DB: {e}")

    # 3. Render the Certificate Page with the fetched name
    return render_template('certificate.html', course_name=course_name, score=score)
if __name__ == "__main__":
    app.run(debug=True, port=5002)