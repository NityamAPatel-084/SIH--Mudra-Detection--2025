import pickle
import json
import re
import os

# CONFIG
MODEL_FILE = "segmented_hand_pose_model.pkl"
OUTPUT_JSON = "mudra_data_synced.json"

def get_clean_name(raw_name):
    # This must match the cleaning logic in your app.py
    # Removes (1), _L, numbers, etc.
    return re.split(r'[\(_]', raw_name)[0].strip()

def main():
    if not os.path.exists(MODEL_FILE):
        print(f"Error: {MODEL_FILE} not found.")
        return

    print(f"Loading {MODEL_FILE}...")
    with open(MODEL_FILE, 'rb') as f:
        pipeline = pickle.load(f)

    # Extract the classes the model actually knows
    # The pipeline is likely: StandardScaler -> RandomForest
    # We need to access the classifier step to get classes_
    try:
        model_classes = pipeline.classes_
    except AttributeError:
        # If pipeline, access the last step (classifier)
        model_classes = pipeline.steps[-1][1].classes_

    print(f"Found {len(model_classes)} classes in model.")
    
    new_db = {}
    
    for raw_name in model_classes:
        clean_name = get_clean_name(raw_name)
        
        # Create a placeholder entry for this mudra
        # You will need to fill in the "meaning" later manually
        new_db[clean_name] = {
            "meaning": "Meaning of " + clean_name,
            "description": f"Perform the {clean_name} mudra.",
            "uses": "Viniyoga details here...",
            "raw_label": raw_name # Just for reference
        }

    # Write to file
    with open(OUTPUT_JSON, 'w') as f:
        json.dump(new_db, f, indent=4)

    print(f"\nSuccess! Generated '{OUTPUT_JSON}'")
    print("1. Rename this file to 'mudra_data.json'.")
    print("2. Open it and fill in the real meanings/descriptions.")
    print("3. Restart your app.")

if __name__ == "__main__":
    main()