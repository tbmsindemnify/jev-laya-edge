"""Exercise the production scoring code with an in-memory TypeSafe response."""
import io
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import jev


def respond(request, timeout):
    assert request.full_url == "https://api.typesafe.ai/v1/systemone"
    assert request.get_header("Authorization") == "Bearer fixture-only"
    body = json.loads(request.data)
    assert body["model"] == "jev-latest" and body["state"]["reader_criterion"] == "Kitchen sink"
    answers = {}
    for name, question in body["questions"].items():
        assert question["type"] == "score" and len(question["criteria"]) == 5
        text = body["state"][name]
        score = next((value for token, value in (("Garden", 0), ("Office", 2), ("Kitchen", 4))
                      if token in text), 0)
        answers[name] = {"score": score}
    return io.BytesIO(json.dumps({"answers": answers}).encode())


os.environ["TYPESAFE_API_KEY"] = "fixture-only"
jev.main(send=respond)
