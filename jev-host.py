#!/usr/bin/python3
"""Native Messaging host for the Jev Edge extension."""

import json
import struct
import sys
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

API = "http://127.0.0.1:8010/v1/systemone"
MATCH_LEVELS = [
    "Unrelated item or explicit contradiction of a mandatory requirement.",
    "Weak match. Evidence supports about one quarter of the request.",
    "Partial match. Evidence supports about half of the request.",
    "Strong match with a missing or ambiguous detail.",
    "Complete match. Every explicit requirement is supported.",
]
QUALITY_LEVELS = ["Boilerplate or filler", "Little reading value", "Moderately useful",
                  "Substantive and useful", "Exceptionally informative and concrete"]


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


client = build_opener(ProxyHandler({}), LocalOnly())


def classify(items, criterion):
    if not isinstance(criterion, str) or len(criterion) > 300:
        raise ValueError("Invalid classification criterion.")
    if not isinstance(items, list) or not 1 <= len(items) <= 5:
        raise ValueError("Invalid scan batch.")
    for item in items:
        if not isinstance(item, dict) or set(item) != {"text", "role"}:
            raise ValueError("Invalid page passage.")
        if not isinstance(item["text"], str) or not 1 <= len(item["text"]) <= 2000:
            raise ValueError("Invalid page passage length.")
        if not isinstance(item["role"], str) or len(item["role"]) > 100:
            raise ValueError("Invalid page passage type.")
    scores = []
    for item in items:
        rubric = MATCH_LEVELS if criterion else QUALITY_LEVELS
        question = ("Rate the passage against the reader criterion. Distinguish missing details "
                    "from explicit contradictions." if criterion else "Rate the reading value of the passage.")
        body = {"model": "english", "state": {"passage": item["text"], "role": item["role"],
                "reader_criterion": criterion}, "questions": {"rating": {"type": "score",
                "instructions": question, "criteria": rubric}}}
        request = Request(API, json.dumps(body).encode(), {"Content-Type": "application/json"})
        with client.open(request, timeout=20) as response:
            score = json.load(response)["answers"]["rating"]["score"]
        if type(score) not in (int, float) or not 0 <= score <= 4:
            raise ValueError("Invalid Laya score.")
        scores.append(round(score) * 25)
    return {"scores": scores}


def read_message():
    header = sys.stdin.buffer.read(4)
    if len(header) != 4:
        raise ValueError("Missing scan request.")
    (size,) = struct.unpack("=I", header)
    if not 0 < size <= 65536:
        raise ValueError("Invalid scan request size.")
    return json.loads(sys.stdin.buffer.read(size))


def main():
    if sys.platform == "win32":
        import msvcrt
        import os

        for stream in (sys.stdin, sys.stdout):
            msvcrt.setmode(stream.fileno(), os.O_BINARY)
    try:
        request = read_message()
        if not isinstance(request, dict):
            raise ValueError("Invalid scan request.")
        result = classify(request.get("items"), request.get("criterion", ""))
    except HTTPError as error:
        result = {"error": f"Local Laya returned HTTP {error.code}."}
    except (URLError, TimeoutError):
        result = {"error": "Start local Laya on 127.0.0.1:8010, then click Apply to retry."}
    except (OSError, ValueError, KeyError, TypeError):
        result = {"error": "Jev could not complete this classification."}

    payload = json.dumps(result).encode()
    sys.stdout.buffer.write(struct.pack("=I", len(payload)) + payload)
    sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
