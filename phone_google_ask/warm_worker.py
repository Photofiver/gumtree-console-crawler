"""Reuse a booted Android emulator for new Google AI issues; renew by scheduled Actions runs.

The worker keeps the emulator running for the configured window. The SAME Android Activity and WebView stay open across questions on this runner.
GitHub-hosted runners cannot transfer a live WebView across separate jobs.
Only accept requests opened by the repository owner; never print issue bodies.
"""
import argparse
import base64
import hashlib
import http.client
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import review

REPO = os.environ["GITHUB_REPOSITORY"]
TOKEN = os.environ.get("GITHUB_TOKEN")
OWNER = REPO.split("/", 1)[0]
ROOT = "https://api.github.com/repos/" + REPO
APP_FILES = "/sdcard/Android/data/com.photofiver.phonebrowser/files/"
INSTRUMENT = [
    "adb", "shell", "am", "instrument", "-w", "-r",
    "-e", "class", "com.photofiver.phonebrowser.GoogleAskTest",
    "com.photofiver.phonebrowser.test/androidx.test.runner.AndroidJUnitRunner",
]


_queue_etag = None
_queue_delay = 1.0
_queue_connection = None


def poll_queue(path, headers):
    """Reuse TLS for conditional, read-only GitHub polls. Never retry writes."""
    global _queue_connection, _queue_delay, _queue_etag
    for attempt in range(2):
        if _queue_connection is None:
            _queue_connection = http.client.HTTPSConnection("api.github.com", timeout=6)
        try:
            _queue_connection.request("GET", "/repos/" + REPO + path, headers=headers)
            res = _queue_connection.getresponse()
            raw = res.read()
            break
        except (OSError, http.client.HTTPException) as exc:
            _queue_connection.close()
            _queue_connection = None
            if attempt:
                raise OSError("queue connection unavailable") from exc
    if res.status not in (200, 304):
        raise HTTPError(ROOT + path, res.status, res.reason, res.headers, None)
    if res.status == 304 and "X-RateLimit-Remaining" not in res.headers:
        return []
    remaining = int(res.headers.get("X-RateLimit-Remaining", "0"))
    if res.status == 200:
        _queue_etag = res.headers.get("ETag")
    # Use a short interval only if conditional polling is supported.
    # Keep headroom for posting results and recovery.
    if remaining < 150 and res.headers.get("X-RateLimit-Reset"):
        seconds = max(0, int(res.headers["X-RateLimit-Reset"]) - time.time())
        _queue_delay = max(6, min(90, seconds / max(1, remaining - 30)))
    elif not _queue_etag:
        _queue_delay = 1 if remaining > 800 else 6
    elif remaining > 200:
        _queue_delay = 0.4
    else:
        _queue_delay = 6
    return [] if res.status == 304 else json.loads(raw)



def api(method, path, payload=None, *, conditional=False):
    global _queue_etag, _queue_delay
    body = json.dumps(payload).encode() if payload is not None else None
    req = Request(
        ROOT + path,
        data=body,
        method=method,
        headers={
            **({"If-None-Match": _queue_etag} if conditional and _queue_etag else {}),
            "Authorization": "Bearer " + TOKEN,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "google-ai-warm-worker",
            **({"Content-Type": "application/json"} if body is not None else {}),
        },
    )
    if conditional:
        if method != "GET":
            raise ValueError("Queue polling must be read only")
        return poll_queue(path, dict(req.header_items()))
    with urlopen(req, timeout=20) as resp:
        data = resp.read()
        return json.loads(data) if data else None


# During active conversations, also read the latest issue nodes directly.
# Use the ordinary list as the source of truth for audits and catch-up.
_recent_after = 0.0
_recent_calls = []
_RECENT = """query Recent($owner:String!, $repo:String!) {
  rateLimit { remaining }
  repository(owner:$owner, name:$repo) {
    issues(first:3, states:[OPEN], orderBy:{field:CREATED_AT,direction:DESC}) {
      nodes { number title body createdAt author { login } comments { totalCount } }
    }
  }
}"""


def recent_fast(seen):
    global _recent_after
    now = time.monotonic()
    if now < _recent_after:
        return []
    while _recent_calls and _recent_calls[0] <= now - 3600:
        _recent_calls.pop(0)
    if len(_recent_calls) >= 480:
        return []
    _recent_calls.append(now)
    _recent_after = now + 0.95
    req = Request("https://api.github.com/graphql",
                  data=json.dumps({"query": _RECENT, "variables": {
                      "owner": OWNER, "repo": REPO.split("/", 1)[1]}}).encode(),
                  headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json",
                           "User-Agent": "google-ai-warm-worker"})
    try:
        with urlopen(req, timeout=3) as response:
            answer = json.load(response)
        if answer.get("errors"):
            _recent_after = now + 3600
            print("Recent issue query unavailable; using REST", flush=True)
            return []
        data = answer["data"]
        if data["rateLimit"]["remaining"] < 250:
            _recent_after = now + 3600
        nodes = data["repository"]["issues"]["nodes"]
        return [dict(number=i["number"], title=i["title"], body=i["body"],
                     created_at=i["createdAt"], comments=i["comments"]["totalCount"],
                     user=i["author"] or {}, direct=True)
                for i in nodes if i["number"] not in seen and
                i["title"].startswith("[google-ask] [fast] ") and
                (i.get("author") or {}).get("login", "").lower() == OWNER.lower()]
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException) as exc:
        _recent_after = now + 120
        if isinstance(exc, HTTPError) and exc.code in (403, 429):
            _recent_after = now + 3600
        print("Recent issue check failed:", type(exc).__name__, flush=True)
        return []


def is_ours(issue, test_mode):
    if issue.get("user", {}).get("login", "").lower() != OWNER.lower():
        return False
    title = issue.get("title", "")
    return title.startswith("[google-warm-test]") if test_mode else title.startswith(("[google-ask]", "[consult]", "[auto-research]"))


def is_answered(issue):
    """Only an authenticated Google AI verdict for this exact issue counts.

    Transport errors and continuity-controller comments must not suppress the
    cold fallback review. A negative Google verdict is still a real review.
    """
    comments = api("GET", "/issues/" + str(issue["number"]) + "/comments?per_page=100")
    is_consult = issue.get("title", "").startswith("[consult]")
    digest = hashlib.sha256((issue.get("body") or "").encode("utf-8")).hexdigest()
    for comment in comments:
        if comment.get("user", {}).get("login") != "github-actions[bot]":
            continue
        body = comment.get("body") or ""
        if is_consult:
            if not body.startswith("Konsultant/2 "):
                continue
            try:
                receipt = json.loads(body[len("Konsultant/2 "):])
                responses = int(receipt.get("google_ai_responses_received") or 0)
            except (ValueError, TypeError, AttributeError):
                continue
            if (receipt.get("issue") == issue["number"] and
                    receipt.get("sha256") == digest and responses > 0 and
                    receipt.get("review") in ("SPRAWDZONE", "DO POPRAWY")):
                return True
            continue
        if (body.startswith(("Google AI: SPRAWDZONE", "Google AI: DO POPRAWY")) or
                (body.startswith("Google AI Mode answer") and
                 "AI RESPONSE READY: True" in body)):
            return True
    return False

def format_question(issue):
    title, body = issue["title"], issue.get("body") or ""
    if title.startswith("[google-ask] [review]"):
        with tempfile.NamedTemporaryFile() as env_file:
            previous = os.environ.get("GITHUB_ENV")
            os.environ["GITHUB_ENV"] = env_file.name
            try:
                review.prepare({"issue": {"body": body}})
                req = json.loads(Path("review-request.json").read_text())
            finally:
                if previous is None:
                    os.environ.pop("GITHUB_ENV", None)
                else:
                    os.environ["GITHUB_ENV"] = previous
        return req["query"], req
    if len(body.encode("utf-8")) > 2000:
        raise ValueError("Question must fit in 2000 UTF-8 bytes")
    return body.strip(), None


def start_persistent_webview():
    """Launch the Google AI Mode WebView ONCE for this entire warm worker.

    The same Activity and WebView remain alive for successive questions.
    Never start a new Android instrumentation instance per question.
    """
    activity = "com.photofiver.phonebrowser/.GoogleAiWarmActivity"
    try:
        result = subprocess.run(
            ["adb", "shell", "am", "start", "-n", activity],
            capture_output=True, text=True, timeout=18, check=True,
        )
        if "Error" in result.stdout or "Exception" in result.stdout:
            raise RuntimeError("Android Activity launch failed")
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Failed to start persistent Google AI browser: " + str(exc)[:200])
    ready_path = APP_FILES + "google-ai-warm-ready.json"
    deadline = time.monotonic() + 35
    while time.monotonic() < deadline:
        probe = subprocess.run(
            ["adb", "shell", "cat", ready_path],
            capture_output=True, text=True, timeout=7,
        )
        if probe.returncode == 0:
            try:
                report = json.loads(probe.stdout)
                if report.get("status") == "ready" and (
                        str(report.get("url") or "").startswith("https://www.google.com/")):
                    print("PERSISTENT_GOOGLE_AI_WEBVIEW_READY", flush=True)
                    return
            except (ValueError, TypeError):
                pass
        time.sleep(0.5)
    raise RuntimeError("Persistent Google AI Mode page did not finish prewarming")


def ensure_android():
    """Bound recovery of a lost ADB connection or a crashed WebView."""
    def adb(*args):
        return subprocess.run(["adb", *args], capture_output=True, text=True,
                              timeout=4, check=True).stdout.strip()
    package = "com.photofiver.phonebrowser"
    for attempt in range(2):
        try:
            # The timestamp comes from the UI thread, not the runner clock.
            status = adb("shell", "date +%s; cat " + APP_FILES + "ui-heartbeat")
            now, tick = map(int, status.split())
            if 0 <= now - tick <= 20:
                return
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
        if attempt == 0:
            print("No fresh UI heartbeat; checking Android connection", flush=True)
            try:
                adb("reconnect", "offline")
            except (OSError, subprocess.SubprocessError):
                pass
            time.sleep(1)
    try:
        adb("shell", "am", "force-stop", package)
        adb("shell", "rm", "-f", *[APP_FILES + f for f in (
            "google-ai-warm-ready.json", "google-ai-warm-command.json",
            "google-ai-warm-result.json", "ui-heartbeat")])
        start_persistent_webview()
    except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
        # Break out of the poll loop, so the watchdog can replace a dead VM.
        raise SystemExit("Android recovery failed: " + type(exc).__name__) from exc


def ask_persistent_webview(question):
    """Send one question to the SAME running WebView over adb files.

    No new WebView, app launch, browser process, Android test or 18s sleep.
    An id and exact question are checked to prevent stale replies.
    """
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question missing")
    if len(question.encode("utf-8")) > 2000:
        raise ValueError("Question exceeds Google AI transport size")
    import secrets
    request_id = secrets.token_hex(12)
    command_path = APP_FILES + "google-ai-warm-command.json"
    command_staging = APP_FILES + "google-ai-warm-command.incoming"
    answer_path = APP_FILES + "google-ai-warm-result.json"
    request = json.dumps({"id": request_id, "question": question}, ensure_ascii=False)
    started = time.monotonic()
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", encoding="utf-8") as temp:
        temp.write(request)
        temp.flush()
        subprocess.run(["adb", "push", temp.name, command_staging],
                       capture_output=True, check=True, timeout=12)
        subprocess.run(["adb", "shell", "mv", command_staging, command_path],
                       capture_output=True, check=True, timeout=8)

    deadline = time.monotonic() + 53
    while time.monotonic() < deadline:
        probe = subprocess.run(
            ["adb", "shell", "cat", answer_path],
            capture_output=True, text=True, timeout=8,
        )
        if probe.returncode == 0:
            try:
                report = json.loads(probe.stdout)
            except (ValueError, TypeError):
                report = {}
            if report.get("id") == request_id:
                if report.get("question") != question:
                    raise RuntimeError("Persistent WebView reply question mismatch")
                page = report.get("page") or {}
                if not str(report.get("loadUrl") or "").startswith(
                        "https://www.google.com/search?"):
                    raise RuntimeError("Persistent WebView did not use Google AI Mode")
                if not report.get("aiResponseReady") or not page.get("text"):
                    raise RuntimeError("Google AI Mode did not finish: " +
                                       str(report.get("error") or "empty response"))
                elapsed = round(time.monotonic() - started, 2)
                print("PERSISTENT_GOOGLE_AI_ANSWER_READY host_seconds=",
                      elapsed, "webview_ms=", report.get("elapsedMs"),
                      flush=True)
                return report
        time.sleep(0.10)
    raise RuntimeError("Persistent Google AI WebView did not return an answer within 53s")


def ask_emulator(question):
    if os.environ.get("GOOGLE_AI_PERSISTENT_WEBVIEW") == "1":
        try:
            return ask_persistent_webview(question)
        except (OSError, subprocess.SubprocessError) as exc:
            print("ADB request failed:", type(exc).__name__, flush=True)
            ensure_android()
            return ask_persistent_webview(question)
    encoded = base64.b64encode(question.encode("utf-8")).decode("ascii")
    path = APP_FILES + "google-ai-ask-result.json"
    subprocess.run(["adb", "shell", "rm", "-f", path], timeout=15, check=True)
    started = time.monotonic()
    command = INSTRUMENT[:6] + ["-e", "q_b64", encoded] + INSTRUMENT[6:]
    # Protect against the emulator hanging; retain a clear error instead of a fake answer.
    proc = subprocess.run(command, capture_output=True, text=True, timeout=125)
    elapsed = round(time.monotonic() - started, 1)
    if proc.returncode != 0 or "OK (1 test)" not in proc.stdout:
        raise RuntimeError("Android instrumentation failed after " + str(elapsed) + "s: " +
                           (proc.stderr + proc.stdout)[-550:])
    with tempfile.NamedTemporaryFile(suffix=".json") as f:
        subprocess.run(["adb", "pull", path, f.name], capture_output=True,
                       check=True, timeout=20)
        data = json.loads(Path(f.name).read_text())
    if data.get("question") != question:
        raise RuntimeError("Mismatched Google AI response question")
    page = data.get("page") or {}
    if not str(page.get("url", "")).startswith("https://www.google.com/search?") or "net::ERR_" in str(page.get("text", "")):
        raise RuntimeError("Google AI webpage did not load (Android DNS/network error)")
    print("Android answer read in", elapsed, "seconds", flush=True)
    return data


def format_result(result, req):
    if req is not None:
        return "Google AI: " + review.decide(req, result)
    page = result.get("page") or {}
    if not result.get("aiResponseReady"):
        return "Google AI: NIEPOTWIERDZONE\\n\\nGoogle AI response not ready or unavailable.".replace("\\n","\n")
    return (
        "Google AI Mode answer (unverified, may contain mistakes):\n\n"
        + "QUESTION: " + str(result.get("question", ""))
        + "\n\nPAGE: " + str(page.get("url") or result.get("loadUrl", ""))
        + "\n\nTEXT:\n" + str(page.get("text") or "NO TEXT")
        + "\n\nSOURCE LINKS: " + json.dumps(page.get("sourceLinks") or [], ensure_ascii=False)
        + "\n\nWEBVIEW_ELAPSED_MS: " + str(result.get("elapsedMs", "not_measured"))
        + "\nAI RESPONSE READY: " + str(bool(result.get("aiResponseReady")))
    )


_ATTENTION_MODEL = None


def review_consult(issue):
    """Review a [consult] packet in the already-booted emulator.

    Keep the source screening and trained Attention separate from the actual
    Google AI verdict. No GitHub-side edits or invented verified products.
    """
    global _ATTENTION_MODEL
    from consult import review_for_chatgpt
    from attention_guard import build_focus, MODEL_ID
    from explore import screen

    data = json.loads(issue.get("body") or "{}")
    if not isinstance(data, dict):
        raise ValueError("Consultation body must be a JSON object")
    attention = {"status": "unavailable", "reason": "model_not_ready"}
    try:
        from sentence_transformers import SentenceTransformer
        if _ATTENTION_MODEL is None:
            _ATTENTION_MODEL = SentenceTransformer(MODEL_ID, trust_remote_code=False)
        attention = build_focus(data, _ATTENTION_MODEL)
    except Exception as exc:
        attention = {"status": "unavailable", "reason": type(exc).__name__,
                     "error_detail": str(exc)[:200]}
    data["attention"] = attention

    exploration = None
    exploration_error = None
    if data.get("idea_target") in (100, 1000):
        try:
            exploration = screen(data, data["idea_target"])["summary"]
        except (ValueError, TypeError, KeyError) as exc:
            exploration_error = str(exc)[:350]

    result = review_for_chatgpt(data, ask_emulator)
    result["issue"] = issue["number"]
    result["sha256"] = hashlib.sha256((issue.get("body") or "").encode("utf-8")).hexdigest()
    result["attention"] = {k: v for k, v in attention.items()
                           if k in ("status", "model", "reason", "error_detail", "ranked_indices")}
    if exploration is not None:
        result["exploration"] = exploration
    if exploration_error is not None:
        result["exploration_error"] = exploration_error

    # A failed warm transport is not a completed review. Let the ordinary
    # issue workflow provide the cold fallback rather than post a fake receipt.
    if result.get("google_ai_responses_received", 0) == 0:
        print("Warm consult had no Google AI response; cold fallback retained", flush=True)
        return None
    payload = json.dumps(result, ensure_ascii=False)
    if len(payload.encode("utf-8")) > 57000:
        # Original draft and evidence remain in the issue; do not cut a reason
        # or fabricate a success to fit GitHub's comment size limit.
        result.pop("history", None)
        result.pop("draft", None)
        result.pop("checks", None)
        payload = json.dumps(result, ensure_ascii=False)
    if len(payload.encode("utf-8")) > 57000:
        result.pop("google_ai_audit", None)
        if "exploration" in result:
            result["exploration"].pop("shortlist", None)
        payload = json.dumps(result, ensure_ascii=False)
    if len(payload.encode("utf-8")) > 57000:
        raise ValueError("Consultation receipt too large; cold fallback required")
    return "Konsultant/2 " + payload


def handle(issue):
    received = time.time()
    start = time.monotonic()
    number = issue["number"]
    fast = issue["title"].startswith("[google-ask] [fast] ")
    # A fresh question with zero comments needs only the final duplicate check.
    if (not fast or issue.get("comments") != 0) and is_answered(issue):
        return False
    if issue["title"].startswith("[consult]"):
        try:
            text = review_consult(issue)
        except Exception as exc:
            print("Warm consultation error for issue #", number, ":",
                  type(exc).__name__, str(exc)[:250], flush=True)
            return False
        if text is None:
            return False
        if is_answered(issue):
            return True
        api("POST", "/issues/" + str(number) + "/comments", {"body": text})
        print("Posted warm Google AI consultation for issue #", number, flush=True)
        # GITHUB_TOKEN comments do not trigger a new Actions workflow;
        # workflow_dispatch does, so check this issue immediately.
        try:
            api("POST", "/actions/workflows/google-ai-consult-continuity.yml/dispatches", {
                "ref": os.environ.get("GITHUB_REF_NAME") or "main",
                "inputs": {"issue_number": str(number)},
            })
            print("Dispatched immediate continuity check for #", number, flush=True)
        except (HTTPError, OSError, ValueError) as exc:
            # The review was already posted; dispatch failure must not erase it.
            print("Continuity dispatch failed for #", number,
                  type(exc).__name__, str(exc)[:200], flush=True)
        return True
    try:
        question, req = format_question(issue)
        if not question:
            raise ValueError("Question body is empty")
        for attempt in range(2):
            try:
                answer = ask_emulator(question)
                text = format_result(answer, req)
                # Google AI may not follow the exact reviewer token on one load.
                # Retry once; do not expose an intermediate unconfirmed result.
                if text.startswith("Google AI: NIEPOTWIERDZONE") and attempt == 0:
                    print("Google AI review incomplete; retrying once", flush=True)
                    time.sleep(1 if os.environ.get("GOOGLE_AI_PERSISTENT_WEBVIEW") == "1" else 4)
                    continue
                break
            except RuntimeError:
                if attempt == 1:
                    raise
                print("Warm Android answer failed, retrying once", flush=True)
                time.sleep(1 if os.environ.get("GOOGLE_AI_PERSISTENT_WEBVIEW") == "1" else 5)
    except Exception as exc:
        text = "Google AI: NIEPOTWIERDZONE\n\nWarm browser error: " + type(exc).__name__ + ": " + str(exc)[:700]
    # In production a warm-session failure is provisional. The per-issue cold
    # workflow remains the final fallback and MUST own the unconfirmed verdict.
    # Posting early would make ChatGPT stop before the fallback finishes.
    if text.startswith("Google AI: NIEPOTWIERDZONE") and not issue["title"].startswith("[google-warm-test]"):
        print("Warm result unconfirmed for issue #", number,
              "; withholding provisional comment and leaving cold fallback active", flush=True)
        return False
    # Recheck to avoid duplicating a reply while the original per-issue workflow runs.
    if is_answered(issue):
        return True
    if fast and issue.get("created_at") and "AI RESPONSE READY: True" in text:
        created = datetime.fromisoformat(issue["created_at"].replace("Z", "+00:00"))
        picked = round((received - created.timestamp()) * 1000)
        work = round((time.monotonic() - start) * 1000)
        header, sep, tail = text.rpartition("\nAI RESPONSE READY:")
        if sep:
            route = "direct" if issue.get("direct") else "list"
            text = (header + f"\nQUEUE_ROUTE: {route}\nPICKUP_APPROX_MS: {picked}\nWORKER_MS: {work}" + sep + tail)
    api("POST", "/issues/" + str(number) + "/comments", {"body": text[:58000]})
    print("Posted Google AI result to issue #", number, flush=True)
    return True


def main():
    global _queue_etag
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime-minutes", type=int, default=315)
    parser.add_argument("--test-issue", type=int, default=0)
    args = parser.parse_args()
    deadline = time.monotonic() + args.runtime_minutes * 60
    if os.environ.get("GOOGLE_AI_PERSISTENT_WEBVIEW") == "1":
        start_persistent_webview()
    started = datetime.now(timezone.utc)
    seen = set()
    last_ping = 0
    health_at = 0
    active_until = time.monotonic() + 120
    direct_until = active_until
    print("Google AI warm Android session started, max duration", args.runtime_minutes, "minutes", flush=True)
    while time.monotonic() < deadline:
        delay = 6.0
        if os.environ.get("GOOGLE_AI_PERSISTENT_WEBVIEW") == "1" and time.monotonic() >= health_at:
            ensure_android()
            health_at = time.monotonic() + 12
        try:
            if args.test_issue:
                issue = api("GET", "/issues/" + str(args.test_issue))
                if is_ours(issue, True):
                    handle(issue)
                else:
                    print("Test issue not created by owner or wrong prefix", flush=True)
                break
            # GitHub is a transport and continuity controller only.
            # Research and revisions belong to ChatGPT; only Google AI reviews
            # a ChatGPT-authored [consult] packet in this worker.
            path = "/issues?state=open&sort=created&direction=desc&per_page="
            issues = api("GET", path + "5", conditional=True)
            if issues and (not seen or not any(i["number"] in seen for i in issues)):
                issues = api("GET", path + "50")
            if time.monotonic() < direct_until and _queue_delay < 6:
                known = seen.union(i["number"] for i in issues)
                if not any(i["number"] not in seen and is_ours(i, False) for i in issues):
                    issues = recent_fast(known) + issues
            cutoff = started - timedelta(minutes=15)
            for issue in reversed(issues):
                if (not is_ours(issue, False) or "pull_request" in issue or
                        issue["title"].startswith("[auto-research]")):
                    seen.add(issue["number"])
                    continue
                number = issue["number"]
                if number in seen:
                    continue
                created = datetime.fromisoformat(issue["created_at"].replace("Z", "+00:00"))
                if created < cutoff:
                    seen.add(number)
                    continue
                # handle() authenticates comments before and after each request.
                if time.monotonic() + 150 >= deadline:
                    break
                print("Checking issue #", number, "using warm emulator", flush=True)
                if handle(issue):
                    active_until = time.monotonic() + 180
                    if issue["title"].startswith("[google-ask] [fast] "):
                        direct_until = time.monotonic() + 50
                seen.add(number)
            delay = _queue_delay if time.monotonic() < active_until else max(1.25, _queue_delay)
            if time.monotonic() - last_ping >= 300:
                print("Warm browser watchdog heartbeat", datetime.now(timezone.utc).isoformat(), flush=True)
                last_ping = time.monotonic()
        except (HTTPError, OSError, subprocess.SubprocessError, ValueError) as exc:
            _queue_etag = None  # Re-read the queue after transient errors.
            if isinstance(exc, HTTPError) and exc.code in (403, 429):
                delay = 60.0
                retry = (exc.headers or {}).get("Retry-After", "")
                if retry.isdigit():
                    delay = max(delay, int(retry))
            print("Warm browser watchdog check error:", repr(exc)[:550], flush=True)
        # Authenticated conditional requests save quota on unchanged queues.
        time.sleep(delay)
    print("Warm session finished normally; next scheduled run starts a fresh emulator.", flush=True)


if __name__ == "__main__":
    main()
