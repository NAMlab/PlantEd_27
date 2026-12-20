import requests
import json


UPLOAD_URL = "https://planted.ipk-gatersleben.de/highscores/post.php"


def upload_score(name, score, path_to_logs, icon_name) -> bool:
    """Send one game to the high-score list. Call only after the player agreed (issue #17).
    Returns True when the server accepted it."""
    try:
        with open(path_to_logs + '/model_logs.csv', 'rb') as logfile:
            response = requests.post(
                UPLOAD_URL,
                files={"logfile": logfile},
                data={"name": name, "icon_name": icon_name, "score": score},
                timeout=20,
            )
        response.raise_for_status()
        print("score uploaded successfully")
        return True
    except (OSError, requests.RequestException) as e:
        print(f"Failed to upload score: {e}")
        return False


def get_scores():
    try:
        # Attempt to retrieve scores
        response = requests.get(
            "https://planted.ipk-gatersleben.de/highscores/highscores.json",
            headers={'Cache-Control': 'no-cache'}
            )
        response.raise_for_status()  # Raise an exception for HTTP errors
        print("Scores retrieved successfully!")
        return response
    except requests.RequestException as e:
        # Handle the case where the retrieval fails
        print(f"Failed to retrieve scores: {e}")
        return None


def get_csv(id):
    import pandas as pd  # only for the Scores screen
    csv = f"https://planted.ipk-gatersleben.de/highscores/logs/{id}.csv"
    if csv is not None:
        return pd.read_csv(csv)
    else:
        return None

# https://planted.ipk-gatersleben.de/highscores/logs/
# https://planted.ipk-gatersleben.de/highscores/highscores.json
# clear scores and delete all log files: https://planted.ipk-gatersleben.de/highscores/clearscores.php
