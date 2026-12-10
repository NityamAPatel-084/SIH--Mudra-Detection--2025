import pandas as pd
import json
import os

# CONFIG
CSV_FILE = "hand_angles_single.csv" # Or "hand_angles_augmented.csv" if you have it
OUTPUT_FILE = "mudra_references.json"

def main():
    if not os.path.exists(CSV_FILE):
        print(f"Error: {CSV_FILE} not found. Please run the dataset builder first.")
        return

    print(f"Reading {CSV_FILE}...")
    df = pd.read_csv(CSV_FILE)
    
    # Check if we have angle columns
    if 'angle_0' not in df.columns:
        print("Error: CSV does not seem to contain angle data.")
        return

    # Calculate the MEAN (Average) angle for every column, grouped by Class
    # This gives us the "Perfect Geometry" for each Mudra
    print("Calculating ideal angles...")
    reference_data = df.groupby('class').mean().to_dict(orient='index')
    
    # Save to JSON
    with open(OUTPUT_FILE, 'w') as f:
        json.dump(reference_data, f, indent=4)
        
    print(f"\nSuccess! Reference data saved to {OUTPUT_FILE}")
    print("You can now use this file for Guided Learning.")

if __name__ == "__main__":
    main()