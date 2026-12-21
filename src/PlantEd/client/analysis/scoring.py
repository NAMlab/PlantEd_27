import io

import requests


UPLOAD_URL = "https://planted.ipk-gatersleben.de/highscores/post.php"
CSV_TIMEOUT_S = 10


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
            headers={'Cache-Control': 'no-cache'},
            timeout=CSV_TIMEOUT_S,
            )
        response.raise_for_status()  # Raise an exception for HTTP errors
        print("Scores retrieved successfully!")
        return response
    except requests.RequestException as e:
        # Handle the case where the retrieval fails
        print(f"Failed to retrieve scores: {e}")
        return None


def get_csv(id):
    """The log of one high-score game, or None if it cannot be loaded. The download blocks
    the Scores screen, so it has a time limit; a failure shows no plot instead of a crash."""
    import pandas as pd  # only for the Scores screen
    try:
        response = requests.get(f"https://planted.ipk-gatersleben.de/highscores/logs/{id}.csv",
                                timeout=CSV_TIMEOUT_S)
        response.raise_for_status()
        return pd.read_csv(io.StringIO(response.text))
    except (requests.RequestException, ValueError) as e:  # pandas parse errors are ValueErrors
        print(f"Failed to load the log of score {id}: {e}")
        return None

# https://planted.ipk-gatersleben.de/highscores/logs/
# https://planted.ipk-gatersleben.de/highscores/highscores.json
# clear scores and delete all log files: https://planted.ipk-gatersleben.de/highscores/clearscores.php
