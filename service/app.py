import re

from flask import Flask, jsonify, request
from requests import RequestException, Session, Timeout

from youtube_transcript_api import (
    AgeRestricted,
    CouldNotRetrieveTranscript,
    NoTranscriptFound,
    PoTokenRequired,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
    VideoUnplayable,
    YouTubeTranscriptApi,
)

app = Flask(__name__)


class YouTubeSession(Session):
    def request(self, method, url, **kwargs):
        # The library uses requests without a default connect or read timeout.
        kwargs.setdefault("timeout", (5, 15))
        return super().request(method, url, **kwargs)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/transcripts/<video_id>")
def get_transcript(video_id):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{11}", video_id):
        return jsonify(error="InvalidVideoId"), 400

    languages = request.args.getlist("language") or ["en"]
    if any(not language.strip() for language in languages):
        return jsonify(error="EmptyLanguage"), 400

    try:
        # Each request owns its session. The library's client is not thread-safe.
        with YouTubeSession() as session:
            transcript = YouTubeTranscriptApi(http_client=session).fetch(
                video_id, languages=languages
            )
    except (NoTranscriptFound, TranscriptsDisabled, VideoUnavailable) as error:
        return jsonify(error=type(error).__name__), 404
    except (AgeRestricted, VideoUnplayable, PoTokenRequired) as error:
        return jsonify(error=type(error).__name__), 403
    except RequestBlocked as error:
        return jsonify(error=type(error).__name__), 503
    except Timeout:
        return jsonify(error="UpstreamTimeout"), 504
    except (CouldNotRetrieveTranscript, RequestException) as error:
        return jsonify(error=type(error).__name__), 502

    return {
        "video_id": transcript.video_id,
        "language": transcript.language,
        "language_code": transcript.language_code,
        "is_generated": transcript.is_generated,
        "segments": transcript.to_raw_data(),
    }
